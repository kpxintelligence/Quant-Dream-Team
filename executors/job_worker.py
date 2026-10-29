#!/usr/bin/env python3
"""Run an immutable queued job, or reconcile existing broker orders without trading."""

import argparse
from contextlib import ExitStack
import inspect
import json

from delta_neutral_executor import VT_HOME, execute_twap_delta_neutral
from cross_exchange_arb_executor import execute_cross_exchange_arb_twap
from etf_barbell_engine import (
    Alpaca,
    TERMINAL,
    execute_alpaca_etf_rebalance,
    holdings,
    record_snapshot,
)
from quant_core.crypto import Leg
from quant_core.state import Journal, SafetyError, file_lock, number

FUNCTIONS = {
    "delta": execute_twap_delta_neutral,
    "cross": execute_cross_exchange_arb_twap,
    "etf": execute_alpaca_etf_rebalance,
}


def prepare_payload(kind, values):
    bound = inspect.signature(FUNCTIONS[kind]).bind(**values)
    bound.apply_defaults()
    return {key: value for key, value in bound.arguments.items() if key != "request_id"}


def run_job(job_id):
    job = Journal(VT_HOME).get(job_id)
    return FUNCTIONS[job["kind"]](**job["payload"], request_id=job_id)


def reconcile(job_id):
    journal = Journal(VT_HOME)
    with file_lock("job:" + job_id, VT_HOME):
        job = journal.get(job_id)
        if job["status"] in Journal.TERMINAL:
            return job["result"]
        if job["status"] == "queued":
            # No order can precede a claim. Explicit cancellation, never replay after restart.
            return journal.finish(
                job_id,
                "blocked",
                message="Unstarted job cancelled; submit a new request if still intended",
            )
        context = journal.context(job_id)
        records = journal.orders(job_id)
        if not context and records:
            raise SafetyError(
                "Missing position baseline; broker reconciliation must be performed manually"
            )
        with ExitStack() as stack:
            for resource in sorted(context.get("resources", [])):
                stack.enter_context(file_lock(resource, VT_HOME))
            if not records:
                result = journal.finish(
                    job_id,
                    "failed",
                    message="Interrupted before any order intent was recorded",
                )
                journal.release(job_id)
                return result
            if job["kind"] == "etf":
                client = Alpaca()
                if [client.resource] != context["resources"]:
                    raise SafetyError("Broker account changed since this job")
                expected = {
                    symbol: p["qty"] for symbol, p in context["positions"].items()
                }
                for record in records:
                    order = record["data"]
                    if record["status"] != "terminal":
                        raw = client.request(
                            "/v2/orders:by_client_order_id?client_order_id="
                            + record["client_id"]
                        )
                        if raw.get("status") not in TERMINAL:
                            return journal.finish(
                                job_id,
                                "awaiting_fills",
                                message="Broker order is still pending; account remains locked",
                            )
                        order = {
                            "id": raw["id"],
                            "status": raw["status"],
                            "filled": number(raw["filled_qty"], minimum=0),
                            "average": raw.get("filled_avg_price"),
                        }
                        journal.order(
                            job_id,
                            record["client_id"],
                            record["venue"],
                            record["symbol"],
                            record["side"],
                            record["amount"],
                            "terminal",
                            order,
                        )
                    expected[record["symbol"]] = expected.get(record["symbol"], 0) + (
                        1 if record["side"] == "buy" else -1
                    ) * number(order["filled"], minimum=0)
                account, positions = holdings(client)
                for symbol in set(expected) | positions.keys():
                    if (
                        abs(
                            expected.get(symbol, 0)
                            - positions.get(symbol, {}).get("qty", 0)
                        )
                        > 1e-6
                    ):
                        raise SafetyError(
                            "ETF holdings differ from recorded fills; account remains locked"
                        )
                record_snapshot(journal, client, account, positions)
                result = journal.finish(
                    job_id,
                    "partial",
                    message="Recorded orders and holdings reconciled; unsubmitted plan items were not replayed",
                    orders=journal.orders(job_id),
                    account_mode=client.mode,
                )
            else:
                p = job["payload"]
                first = Leg(
                    p["exchange_id"]
                    if job["kind"] == "delta"
                    else p["long_exchange_id"],
                    p["symbol_spot"] if job["kind"] == "delta" else p["symbol_perp"],
                    job["kind"] != "delta",
                    False,
                    VT_HOME,
                )
                second = Leg(
                    p.get("exchange_id", p.get("short_exchange_id")),
                    p["symbol_perp"],
                    True,
                    False,
                    VT_HOME,
                )
                if sorted({first.resource, second.resource}) != context["resources"]:
                    raise SafetyError("Broker account changed since this job")
                changes = [0.0, 0.0]
                for record in records:
                    index = (
                        0
                        if record["venue"]
                        == first.exchange_id
                        + (":swap" if first.derivative else ":spot")
                        else 1
                    )
                    leg = (first, second)[index]
                    order = record["data"]
                    if record["status"] == "rejected":
                        filled = 0
                    elif record["status"] == "terminal" and "base_filled" in order:
                        filled = number(order["base_filled"], minimum=0)
                    else:
                        raw = (
                            leg.client.fetch_order(order["id"], leg.symbol)
                            if order.get("id")
                            else leg._lookup(record["client_id"])
                        )
                        if raw is None:
                            raise SafetyError(
                                "Order cannot be found; account remains locked"
                            )
                        filled = leg.record_fill(
                            raw,
                            record["side"],
                            record["amount"],
                            journal,
                            job_id,
                            record["client_id"],
                            record["venue"],
                        )
                    changes[index] += filled * (
                        1 if record["side"] == ("buy" if index == 0 else "sell") else -1
                    )
                current = [first.position("long"), second.position("short")]
                for leg in (first, second):
                    if leg.client.fetch_open_orders(leg.symbol):
                        raise SafetyError("Pending broker orders remain")
                # A manually flattened portfolio is safe only after every recorded
                # order is terminal and both actual positions have been verified zero.
                expected = [
                    context["first_before"] + changes[0],
                    context["second_before"] + changes[1],
                ]
                if all(abs(value) <= 1e-8 for value in current) and any(
                    abs(value) > 1e-8 for value in expected
                ):
                    return journal.finish(
                        job_id,
                        "failed",
                        message="All recorded orders terminal and broker positions flat after external adjustment; no new orders sent",
                        remaining_base=0,
                        orders=journal.orders(job_id),
                    )
                if abs(changes[0] - changes[1]) > max(1e-8, abs(changes[0]) * 1e-6):
                    raise SafetyError(
                        "Unbalanced execution remains; inspect broker positions and repair manually"
                    )
                for index in (0, 1):
                    if abs(current[index] - expected[index]) > max(
                        1e-8, abs(changes[index]) * 1e-6
                    ):
                        raise SafetyError(
                            "Broker holdings differ from recorded fills; account remains locked"
                        )
                result = journal.finish(
                    job_id,
                    "partial",
                    message="Balanced fills and holdings reconciled; no new orders sent",
                    remaining_base=current[1],
                    orders=journal.orders(job_id),
                )
            journal.release(job_id)
            return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("job_id")
    parser.add_argument("--reconcile", action="store_true")
    args = parser.parse_args()
    print(
        json.dumps(
            reconcile(args.job_id) if args.reconcile else run_job(args.job_id),
            ensure_ascii=False,
        )
    )
