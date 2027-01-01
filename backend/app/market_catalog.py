from dataclasses import dataclass


@dataclass(frozen=True)
class Instrument:
    symbol: str
    name: str
    market: str
    asset_class: str
    provider: str | None
    data_status: str


SUPPORTED_CRYPTO = (
    ("BTCUSDT", "Bitcoin"),
    ("ETHUSDT", "Ethereum"),
    ("SOLUSDT", "Solana"),
    ("BNBUSDT", "BNB"),
    ("XRPUSDT", "XRP"),
    ("DOGEUSDT", "Dogecoin"),
    ("ADAUSDT", "Cardano"),
    ("AVAXUSDT", "Avalanche"),
    ("LINKUSDT", "Chainlink"),
    ("DOTUSDT", "Polkadot"),
    ("LTCUSDT", "Litecoin"),
    ("BCHUSDT", "Bitcoin Cash"),
    ("TRXUSDT", "TRON"),
)

WATCHLIST = (
    ("EURUSD", "EUR / USD", "Forex"),
    ("XAUUSD", "Gold spot", "Commodities"),
    ("AAPL", "Apple", "Equities"),
    ("NVDA", "NVIDIA", "Equities"),
    ("SPX", "S&P 500", "Indices"),
    ("US10Y", "US Treasury 10Y yield", "Rates"),
)


def catalog() -> list[Instrument]:
    crypto = [
        Instrument(symbol, name, "Spot", "Crypto", "Binance Spot", "available")
        for symbol, name in SUPPORTED_CRYPTO
    ]
    other = [
        Instrument(symbol, name, asset_class, asset_class, None, "provider_required")
        for symbol, name, asset_class in WATCHLIST
    ]
    return crypto + other
