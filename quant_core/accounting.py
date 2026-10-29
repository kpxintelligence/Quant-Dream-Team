"""USD/USDT accounting; percentages always have an explicit capital denominator."""

from datetime import datetime, timezone
from .state import number


def reference_capital(config):
    value = (
        config.get("dry_run_wallet")
        if config.get("dry_run", True)
        else config.get("available_capital")
    )
    if isinstance(value, dict):
        value = value.get(config.get("stake_currency", "USDT"))
    return number(value, minimum=0.01)


def closed_summary(rows, capital=None):
    values = [number(value) for value in rows]
    positive = sum(value for value in values if value > 0)
    negative = sum(value for value in values if value < 0)
    divisor = number(capital, minimum=0.01) if capital is not None else None
    return {
        "gross_profit_usd": round(positive, 8),
        "gross_loss_usd": round(negative, 8),
        "net_pnl_usd": round(sum(values), 8),
        "gross_profit_pct": positive / divisor * 100 if divisor else None,
        "gross_loss_pct": negative / divisor * 100 if divisor else None,
        "net_pnl_pct": sum(values) / divisor * 100 if divisor else None,
        "win_count": sum(value > 0 for value in values),
        "loss_count": sum(value < 0 for value in values),
        "breakeven_count": sum(value == 0 for value in values),
        "trade_count": len(values),
        "win_rate_pct": sum(value > 0 for value in values) / len(values) * 100
        if values
        else None,
        "reference_capital_usd": divisor,
        "percentage_basis": "realized_pnl_over_reference_capital",
    }


def utc_day(value):
    if isinstance(value, str):
        value = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).date().isoformat()


def risk_numbers(realized_today, unrealized, capital):
    # Include all current open losses, including overnight losses. Positive open
    # gains cannot fund new risk before they are realized. This is a conservative
    # risk budget, not the account's change in equity since midnight.
    pct = (
        (number(realized_today) + min(0, number(unrealized)))
        / number(capital, minimum=0.01)
        * 100
    )
    return {
        "current_daily_pnl_pct": pct,
        "realized_today_usd": realized_today,
        "unrealized_usd": unrealized,
        "reference_capital_usd": capital,
        "risk_basis": "realized_today_plus_negative_open_pnl_over_reference_capital",
    }
