import pytest
from typing import Optional, List

from core.competition_analyzer import CompetitionAnalyzer
from core.log_formatter import LogFormatter
from core.orchestrator import Orchestrator
from core.pricing_engine import PricingEngine
from interfaces.marketplace_adapter import IMarketplaceAdapter
from models.sheet_models import Payload
from models.standard_models import (
    PlatformIdentifiers, StandardCurrentOffer,
    StandardCompetitorOffer, CompetitionResult
)


# ── MockAdapter ──────────────────────────────────────────────

class MockAdapter(IMarketplaceAdapter):
    """Predictable mock adapter for integration tests."""

    def __init__(self, my_price=10.0, competitors=None):
        self._my_price = my_price
        self._competitors = competitors or [
            StandardCompetitorOffer(seller_name="rival", price=9.5, is_eligible=True)
        ]
        self.updated_prices = []

    def get_platform_name(self) -> str:
        return "mock"

    async def resolve_identifiers(self, raw_product_id: str) -> PlatformIdentifiers:
        return PlatformIdentifiers(offer_id="1", product_id="1", platform="mock")

    async def get_my_offer(self, offer_id: str) -> Optional[StandardCurrentOffer]:
        return StandardCurrentOffer(
            offer_id="1", price=self._my_price,
            status="active", offer_type="key"
        )

    async def get_competitors(self, product_id, min_price=None, max_price=None) -> CompetitionResult:
        return CompetitionResult(offers=self._competitors)

    async def update_price(self, offer_id: str, new_price: float) -> bool:
        self.updated_prices.append(new_price)
        return True

    async def close(self):
        pass


# ── Helpers ──────────────────────────────────────────────────

def _make_payload(
    compare="1", fetched_min=8.0, fetched_max=12.0,
    inline_min="8.0", min_adj=0.01, max_adj=0.05,
    product_id="https://mock.com/product/123",
    rounding=2,
):
    row = [""] * 28
    row[1] = "1"             # CHECK
    row[2] = "TestProduct"   # product_name
    row[6] = product_id      # product_id
    row[7] = compare         # compare mode
    if min_adj is not None:
        row[11] = str(min_adj)
    if max_adj is not None:
        row[12] = str(max_adj)
    row[13] = str(rounding)
    if inline_min is not None:
        row[27] = str(inline_min)

    p = Payload.from_row(row, row_index=5)
    p.fetched_min_price = fetched_min
    p.fetched_max_price = fetched_max
    return p


@pytest.fixture
def engine():
    return PricingEngine(CompetitionAnalyzer(), LogFormatter())


# ── Integration Tests ────────────────────────────────────────

class TestFullPipeline:
    @pytest.mark.asyncio
    async def test_mode_1_with_competition(self, engine):
        """Mode 1 with competition -> status=1, price undercuts competitor."""
        adapter = MockAdapter(my_price=10.0)
        payload = _make_payload(compare="1")
        result = await engine.process(payload, adapter)
        assert result.status == 1
        assert result.final_price is not None
        assert result.final_price.price <= 9.5
        assert result.final_price.price >= 8.0  # clamped to min

    @pytest.mark.asyncio
    async def test_mode_0_uses_min(self, engine):
        """Mode 0 -> target = min_price, competitors ignored."""
        adapter = MockAdapter(my_price=10.0)
        payload = _make_payload(compare="0", fetched_min=8.0, inline_min="8.0")
        result = await engine.process(payload, adapter)
        assert result.status == 1
        assert result.final_price.price == 8.0

    @pytest.mark.asyncio
    async def test_mode_2_hold_when_cheaper(self, engine):
        """Mode 2 when already below target -> hold."""
        # Competitor at 9.5, my price 7.0 (below target ~9.45-9.49)
        # But my price is also below min (8.0), so min protection triggers
        # Set my_price above min but below competitor
        adapter = MockAdapter(my_price=8.5)
        payload = _make_payload(compare="2")
        result = await engine.process(payload, adapter)
        assert result.status == 2  # Hold — already below target

    @pytest.mark.asyncio
    async def test_no_min_price_skips(self, engine):
        """No min price configured -> status=0."""
        adapter = MockAdapter(my_price=10.0)
        payload = _make_payload(
            compare="1", fetched_min=None, fetched_max=12.0, inline_min=None
        )
        result = await engine.process(payload, adapter)
        assert result.status == 0

    @pytest.mark.asyncio
    async def test_update_price_called(self, engine):
        """When status=1, adapter.update_price should be callable."""
        adapter = MockAdapter(my_price=10.0)
        payload = _make_payload(compare="1")
        result = await engine.process(payload, adapter)
        assert result.status == 1
        # Simulate what orchestrator does
        success = await adapter.update_price(result.offer_id, result.final_price.price)
        assert success is True
        assert len(adapter.updated_prices) == 1


class TestDetectPlatform:
    def test_detect_from_url(self):
        orch = Orchestrator(
            sheet_engine=None, pricing_engine=None,
            adapter_registry={"mock": MockAdapter()}
        )
        assert orch.detect_platform("https://driffle.com/product/123") == "driffle"
        assert orch.detect_platform("https://gamivo.com/product/slug") == "gamivo"
        assert orch.detect_platform("https://g2a.com/product-i123") == "g2a"
        assert orch.detect_platform("https://kinguin.net/product/456") == "kinguin"

    def test_detect_single_adapter_fallback(self):
        orch = Orchestrator(
            sheet_engine=None, pricing_engine=None,
            adapter_registry={"mock": MockAdapter()}
        )
        # Plain number with single adapter -> falls back
        assert orch.detect_platform("12345") == "mock"

    def test_detect_no_match_raises(self):
        orch = Orchestrator(
            sheet_engine=None, pricing_engine=None,
            adapter_registry={"a": MockAdapter(), "b": MockAdapter()}
        )
        with pytest.raises(ValueError):
            orch.detect_platform("12345")

    def test_detect_empty_raises(self):
        orch = Orchestrator(
            sheet_engine=None, pricing_engine=None,
            adapter_registry={"mock": MockAdapter()}
        )
        with pytest.raises(ValueError):
            orch.detect_platform("")

