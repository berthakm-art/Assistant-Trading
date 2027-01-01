import asyncio
from datetime import datetime, timezone
import logging
import os

from ..market_catalog import Instrument, MarketCategory, ProviderDiagnostic, ProviderStatus
from .base import MarketDataProvider, ProviderError
from .binance import BinanceSpotProvider
from .twelve_data import TwelveDataProvider

logger = logging.getLogger(__name__)


class UnconfiguredBondProvider:
    provider_id = "bond_data"
    name = "Bond data source"
    categories = frozenset({MarketCategory.BONDS.value})

    async def diagnose(self) -> ProviderDiagnostic:
        return ProviderDiagnostic(
            self.provider_id,
            self.name,
            tuple(self.categories),
            ProviderStatus.DISCONNECTED.value,
            datetime.now(timezone.utc).isoformat(),
            "Aucune source obligataire configurée; aucune donnée n'est simulée.",
        )

    async def search_instruments(self, query: str, category: str | None, limit: int) -> list[Instrument]:
        return []

    async def fetch_candles(self, instrument: Instrument, interval: str, limit: int) -> tuple[list[dict], dict]:
        raise ProviderError(self.provider_id, "Aucun fournisseur obligataire n'est configuré.")


class ProviderRegistry:
    def __init__(self, providers: list[MarketDataProvider]):
        self.providers = providers

    async def search_markets(
        self, query: str = "", category: str | None = None, limit: int = 100
    ) -> list[Instrument]:
        if category and category not in {item.value for item in MarketCategory}:
            raise ValueError("Catégorie de marché non prise en charge.")
        if not 1 <= limit <= 500:
            raise ValueError("limit must be between 1 and 500")
        providers = [
            provider for provider in self.providers
            if category is None or category in provider.categories
        ]
        results = await asyncio.gather(
            *(provider.search_instruments(query, category, limit) for provider in providers),
            return_exceptions=True,
        )
        instruments: list[Instrument] = []
        for provider, result in zip(providers, results):
            if isinstance(result, Exception):
                if isinstance(result, ProviderError):
                    logger.warning("Market discovery failed for %s (%s)", provider.provider_id, result.status.value)
                else:
                    logger.exception("Unexpected market discovery failure for %s", provider.provider_id)
                continue
            instruments.extend(result)
        deduplicated = {
            (item.asset_class, item.symbol.casefold(), item.provider_id): item
            for item in instruments
        }
        return sorted(
            deduplicated.values(),
            key=lambda item: (item.asset_class, -(item.volume or 0), item.symbol),
        )[:limit]

    async def diagnostics(self) -> list[ProviderDiagnostic]:
        unique: dict[str, MarketDataProvider] = {}
        for provider in self.providers:
            unique.setdefault(provider.provider_id, provider)
        checks = await asyncio.gather(
            *(provider.diagnose() for provider in unique.values()),
            return_exceptions=True,
        )
        diagnostics = []
        for provider, result in zip(unique.values(), checks):
            if isinstance(result, Exception):
                logger.warning("Provider health check failed for %s", provider.provider_id)
                diagnostics.append(
                    ProviderDiagnostic(
                        provider.provider_id,
                        provider.name,
                        tuple(sorted(provider.categories)),
                        ProviderStatus.ERROR.value,
                        datetime.now(timezone.utc).isoformat(),
                        "Échec du diagnostic; consulter les journaux backend.",
                    )
                )
            else:
                diagnostics.append(result)
        return diagnostics

    async def fetch_candles(
        self,
        symbol: str,
        interval: str,
        limit: int = 300,
        provider_id: str | None = None,
        category: str | None = None,
    ) -> tuple[list[dict], dict, Instrument]:
        if not provider_id:
            raise ValueError("Choisissez explicitement un fournisseur avant de charger une série.")
        providers = [
            provider for provider in self.providers
            if provider.provider_id == provider_id
            and (category is None or category in provider.categories)
        ]
        if not providers:
            raise ValueError("Aucun fournisseur correspondant n'est configuré.")

        normalized = _normalize_symbol(symbol)
        for provider in providers:
            try:
                matches = await provider.search_instruments(symbol, category, 20)
            except ProviderError as error:
                raise error
            match = next(
                (
                    item for item in matches
                    if _normalize_symbol(item.symbol) == normalized
                    and (category is None or item.asset_class == category)
                ),
                None,
            )
            if match is None:
                continue
            candles, quality = await provider.fetch_candles(match, interval, limit)
            return candles, quality, match
        raise ValueError("Instrument non trouvé dans le catalogue actif des fournisseurs.")

    async def close(self) -> None:
        clients = {
            id(getattr(provider, "client", None)): getattr(provider, "client", None)
            for provider in self.providers
        }
        await asyncio.gather(
            *(client.close() for client in clients.values() if client is not None),
            return_exceptions=True,
        )


def _normalize_symbol(symbol: str) -> str:
    return symbol.replace("/", "").replace("-", "").strip().casefold()


def create_registry() -> ProviderRegistry:
    key = os.getenv("TWELVE_DATA_API_KEY", "").strip()
    providers: list[MarketDataProvider] = [
        BinanceSpotProvider(),
        TwelveDataProvider(api_key=key),
        UnconfiguredBondProvider(),
    ]
    return ProviderRegistry(providers)
