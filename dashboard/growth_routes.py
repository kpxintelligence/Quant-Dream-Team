"""Authenticated paper-only capital controls. No endpoint can enable live trading."""
from typing import Literal
from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field
from quant_core.growth import GrowthBook
from quant_core.research import day_trader_plan
from quant_core.state import SafetyError, read_json


class Command(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False, extra="forbid")
    request_id: str = Field(pattern=r"^[A-Za-z0-9_.:-]{1,80}$")


class Initialize(Command):
    capital_thb: float = Field(ge=1_000_000, le=5_000_000)


class FX(Command):
    currency: Literal["USD", "USDT", "USDC", "DAI"]
    rate: float = Field(gt=0, le=10000)


class Allocation(Command):
    account_id: str = Field(pattern=r"^[A-Za-z0-9_.:-]{1,80}$")
    engine: Literal["alpha", "day_trader", "paper_test"]
    currency: Literal["THB", "USD", "USDT", "USDC", "DAI"]
    amount: float = Field(gt=0)


class Expense(Command):
    amount_thb: float = Field(gt=0)
    category: Literal["infrastructure", "data", "other"]


class Cashflow(Command):
    amount_thb: float


class Resume(Command):
    note: str = Field(min_length=10, max_length=500)


class PaperOrder(Command):
    account_id: str
    symbol: str = Field(pattern=r"^[A-Z][A-Z0-9.-]{0,11}$")
    qty: int = Field(ge=1, le=1_000_000)
    entry: float = Field(gt=0)
    stop: float = Field(gt=0)
    target: float = Field(gt=0)


class PaperMarks(Command):
    account_id: str
    prices: dict[str, float]


class ResearchImport(Command):
    account_id: str
    document: dict


def install(app, root_provider, verify_access):
    router = APIRouter(prefix="/api/growth", dependencies=[Depends(verify_access)])

    def book():
        return GrowthBook(root_provider())

    @router.get("")
    def status():
        return book().status()

    @router.post("/initialize")
    def initialize(data: Initialize):
        # Existing bots must not disappear from the new consolidated denominator.
        operations = read_json(root_provider() / "hummingbot_operations.json")
        if any(op.get("state") in {"submitted", "unknown"} for op in operations.values()):
            raise SafetyError("หยุดและตรวจสอบ Hummingbot ที่ค้างก่อนตั้งบัญชีรวม")
        return book().initialize(data.capital_thb, data.request_id)

    @router.post("/fx")
    def fx(data: FX):
        return book().set_fx(data.currency, data.rate, data.request_id)

    @router.post("/accounts")
    def accounts(data: Allocation):
        book().allocate(data.account_id, data.engine, data.currency, data.amount, data.request_id)
        return book().status()

    @router.post("/expenses")
    def expenses(data: Expense):
        return book().expense(data.amount_thb, data.category, data.request_id)

    @router.post('/accounts/{account_id}/close')
    def close_account(account_id: str, data: Command):
        return book().close_paper_desk(account_id, data.request_id)

    @router.post("/cashflow")
    def cashflow(data: Cashflow):
        return book().cashflow(data.amount_thb, data.request_id)

    @router.post("/pause")
    def pause(data: Command):
        return book().pause(data.request_id)

    @router.post("/resume")
    def resume(data: Resume):
        return book().resume(data.note, data.request_id)

    @router.post("/paper/order")
    def order(data: PaperOrder):
        return book().paper_order(**data.model_dump())

    @router.post("/paper/marks")
    def marks(data: PaperMarks):
        return book().paper_marks(**data.model_dump())

    @router.post("/paper/import")
    def research(data: ResearchImport):
        account = next((a for a in book().status()['accounts'] if a['id'] == data.account_id), None)
        if not account or account['currency'] != 'USD':
            raise SafetyError('แผนหุ้นสหรัฐต้องใช้บัญชีจำลองสกุล USD')
        return book().paper_order(data.account_id, data.request_id, **day_trader_plan(data.document))

    app.include_router(router)
