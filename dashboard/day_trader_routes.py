"""Authenticated, fixed-action access to the project's eleven Python tools."""
from typing import Literal
from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field
from quant_core.day_trader import DayTrader

Mode = Literal['fixture', 'public']


class Run(BaseModel):
    model_config = ConfigDict(extra='forbid')
    skill: Literal['scanner', 'news', 'entry', 'exit', 'timemachine', 'budget',
                   'risk', 'broker', 'alerts', 'analyst', 'pelosi']
    mode: Mode = 'fixture'
    symbol: str = Field(default='TSLA', pattern=r'^[A-Z][A-Z0-9.-]{0,11}$')
    request_id: str = Field(pattern=r'^[A-Za-z0-9_-]{8,80}$')


class Handoff(BaseModel):
    model_config = ConfigDict(extra='forbid')
    mode: Mode
    account_id: str = Field(pattern=r'^[A-Za-z0-9_.:-]{1,80}$')
    request_id: str = Field(pattern=r'^[A-Za-z0-9_.:-]{1,80}$')
    orders_sha256: str = Field(pattern=r'^[a-f0-9]{64}$')


def install(app, root_provider, verify_access):
    router = APIRouter(prefix='/api/day-trader', dependencies=[Depends(verify_access)])

    @router.get('')
    def catalog(mode: Mode = 'fixture'):
        return DayTrader(root_provider()).catalog(mode)

    @router.post('/run')
    def run(data: Run):
        return DayTrader(root_provider()).run(**data.model_dump())

    @router.get('/artifact')
    def artifact(mode: Mode, name: str):
        return DayTrader(root_provider()).artifact(mode, name)

    @router.get('/result')
    def result(mode: Mode, request_id: str):
        return DayTrader(root_provider()).result(mode, request_id)

    @router.post('/paper')
    def handoff(data: Handoff):
        return DayTrader(root_provider()).handoff(**data.model_dump())

    app.include_router(router)
