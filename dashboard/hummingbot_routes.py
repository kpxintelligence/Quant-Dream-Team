"""Authenticated routes for the local Hummingbot integration."""
import asyncio
from contextlib import suppress
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, SecretStr
from quant_core.hummingbot import Hummingbot
from quant_core.state import SafetyError


class Connection(BaseModel):
    url: str = Field(max_length=300)
    username: str = Field(default='qdt', min_length=1, max_length=80)
    password: SecretStr = SecretStr('')


class Bot(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    request_id: str = Field(pattern=r'^[a-zA-Z0-9_-]{1,80}$')
    mode: Literal['paper', 'live'] = 'paper'
    strategy: Literal['market_making', 'arbitrage'] = 'market_making'
    connector: str = 'binance'
    connector_2: str = 'kucoin'
    trading_pair: str = 'ETH-USDT'
    trading_pair_2: str = 'ETH-USDT'
    budget_quote: float = Field(default=1000, gt=0, le=1_000_000)
    loss_limit_quote: float = Field(default=20, gt=0)
    spread_pct: float = Field(default=0.5, gt=0, le=10)


class Wallet(BaseModel):
    chain: Literal['ethereum', 'solana']
    private_key: SecretStr
    set_default: bool = True


class Quote(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    connector: str = Field(min_length=1, max_length=80)
    network: str = Field(min_length=1, max_length=80)
    trading_pair: str = Field(max_length=35)
    side: Literal['BUY', 'SELL']
    amount: float = Field(gt=0, le=1_000_000)
    slippage_pct: float = Field(default=0.5, gt=0, le=1)


def install(app, root_provider, verify_access):
    router = APIRouter(prefix='/api/hummingbot', dependencies=[Depends(verify_access)])

    def invoke(fn):
        try:
            return fn(Hummingbot(root_provider()))
        except SafetyError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from None

    @router.get('/status')
    def status():
        return invoke(lambda hb: hb.status())

    @router.post('/connection')
    def connection(data: Connection):
        payload = data.model_dump(exclude={'password'})
        payload['password'] = data.password.get_secret_value()
        return invoke(lambda hb: hb.configure(payload))

    @router.get('/catalog')
    def catalog():
        return invoke(lambda hb: hb.catalog())

    @router.get('/portfolio')
    def portfolio():
        return invoke(lambda hb: hb.portfolio())

    @router.get('/trading/{kind}')
    def trading(kind: Literal['orders', 'trades']):
        return invoke(lambda hb: hb.trades(kind))

    @router.post('/bots')
    def deploy(data: Bot):
        return invoke(lambda hb: hb.deploy(data.model_dump()))

    @router.post('/bots/{name}/stop')
    def stop(name: str):
        return invoke(lambda hb: hb.stop(name))

    @router.get('/bots/{name}/history')
    def history(name: str):
        return invoke(lambda hb: hb.history(name))

    @router.post('/bots/{name}/archive')
    def archive(name: str):
        return invoke(lambda hb: hb.archive(name))

    @router.get('/connectors/{name}/fields')
    def fields(name: str):
        return invoke(lambda hb: hb.connector_fields(name))

    @router.post('/connectors/{name}')
    def credentials(name: str, data: dict[str, SecretStr]):
        return invoke(lambda hb: hb.connect_exchange(name, {k: v.get_secret_value() for k, v in data.items()}))

    @router.post('/gateway/start')
    def gateway_start():
        return invoke(lambda hb: hb.gateway_start())

    @router.get('/defi/{kind}')
    def defi(kind: Literal['networks', 'connectors', 'wallets']):
        return invoke(lambda hb: hb.defi(kind))

    @router.post('/defi/positions')
    def positions(data: dict):
        safe = {k: data[k] for k in ('connector', 'network', 'wallet_address') if k in data}
        return invoke(lambda hb: hb.defi('positions', safe))

    @router.post('/defi/wallet')
    def wallet(data: Wallet):
        payload = data.model_dump(exclude={'private_key'})
        payload['private_key'] = data.private_key.get_secret_value()
        return invoke(lambda hb: hb.add_wallet(payload))

    @router.post('/defi/quote')
    def quote(data: Quote):
        return invoke(lambda hb: hb.defi('quote', data.model_dump()))

    @router.post('/defi/execute/{token}')
    def execute(token: str):
        return invoke(lambda hb: hb.execute_quote(token, 'swap-' + token))

    app.include_router(router)

    async def guard_loop():
        while True:
            try:
                await asyncio.to_thread(Hummingbot(root_provider()).guard_tick)
            except Exception:
                # No fresh lease means every managed strategy requests stop itself.
                pass
            await asyncio.sleep(5)

    @app.on_event('startup')
    async def start_guard():
        app.state.hummingbot_guard = asyncio.create_task(guard_loop())

    @app.on_event('shutdown')
    async def stop_guard():
        task = getattr(app.state, 'hummingbot_guard', None)
        if task:
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task
