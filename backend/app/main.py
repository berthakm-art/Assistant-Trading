import os

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from .backtest import run_sma_cross
from .indicators import analyze
from .providers import ProviderError, fetch_candles, fetch_market_list
from .risk import calculate_position

app = FastAPI(title="Northstar Market API", version="0.1.0")
origins = os.getenv("ALLOWED_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip() for origin in origins if origin.strip()],
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)


class RiskRequest(BaseModel):
    capital: float = Field(gt=0, le=1_000_000_000)
    risk_percent: float = Field(gt=0, le=100)
    entry: float = Field(gt=0)
    stop: float = Field(gt=0)
    target: float = Field(gt=0)
    side: str
    contract_multiplier: float = Field(default=1, gt=0, le=1_000_000)
    quote_to_account: float = Field(default=1, gt=0, le=1_000_000)
    fee_percent: float = Field(default=0, ge=0, le=10)
    leverage: float | None = Field(default=None, ge=1, le=200)


class Candle(BaseModel):
    time: int = Field(ge=0)
    open: float = Field(gt=0)
    high: float = Field(gt=0)
    low: float = Field(gt=0)
    close: float = Field(gt=0)
    volume: float = Field(ge=0)


class BacktestRequest(BaseModel):
    candles: list[Candle] = Field(min_length=52, max_length=5000)
    fast: int = Field(default=20, ge=2, le=200)
    slow: int = Field(default=50, ge=3, le=500)
    fee_percent: float = Field(default=0.1, ge=0, le=10)
    slippage_percent: float = Field(default=0.05, ge=0, le=10)


@app.get("/api/health")
async def health() -> dict:
    return {"status": "ok", "trading_enabled": False}


@app.get("/api/markets")
async def markets() -> list[dict]:
    try:
        return await fetch_market_list()
    except ProviderError as error:
        raise HTTPException(status_code=502, detail=str(error)) from error


@app.get("/api/candles")
async def candles(
    symbol: str = Query(min_length=3, max_length=20, pattern=r"^[A-Z0-9]+$"),
    interval: str = "1d",
    limit: int = Query(default=300, ge=20, le=1000),
) -> list[dict]:
    try:
        return await fetch_candles(symbol, interval, limit)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    except ProviderError as error:
        raise HTTPException(status_code=502, detail=str(error)) from error


@app.get("/api/analysis")
async def analysis(
    symbol: str = Query(min_length=3, max_length=20, pattern=r"^[A-Z0-9]+$"),
    interval: str = "1d",
) -> dict:
    try:
        data = await fetch_candles(symbol, interval)
        return {"symbol": symbol, "interval": interval, "candles": data, "analysis": analyze(data)}
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    except ProviderError as error:
        raise HTTPException(status_code=502, detail=str(error)) from error


@app.post("/api/risk/calculate")
async def risk(request: RiskRequest) -> dict:
    try:
        return calculate_position(**request.model_dump())
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@app.post("/api/backtest/sma-cross")
async def backtest(request: BacktestRequest) -> dict:
    try:
        return run_sma_cross(
            [candle.model_dump() for candle in request.candles],
            request.fast,
            request.slow,
            request.fee_percent,
            request.slippage_percent,
        )
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
