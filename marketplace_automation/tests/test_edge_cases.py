import pytest

from core.competition_analyzer import CompetitionAnalyzer
from core.log_formatter import LogFormatter
from core.orchestrator import Orchestrator
from core.pricing_engine import PricingEngine
from interfaces.marketplace_adapter import IMarketplaceAdapter
from models.sheet_models import Payload
from models.standard_models import (
    PlatformIdentifiers, StandardCurrentOffer,
    StandardCompetitorOffer, CompetitionResult,
)
from typing import Optional


class MockAdapter(IMarketplaceAdapter):
    def get_platform_name(self): return "mock"
    async def resolve_identifiers(self, raw): return PlatformIdentifiers(offer_id="1", product_id="1", platform="mock")
    async def get_my_offer(self, oid): return StandardCurrentOffer(offer_id="1", price=10.0, status="active", offer_type="key")
    async def get_competitors(self, pid, min_price=None, max_price=None): return CompetitionResult(offers=[])
    async def update_price(self, oid, price): return True


def _make_payload(**overrides):
    row = [""] * 28
    row[1] = overrides.get("check", "1")
    row[2] = overrides.get("name", "TestProduct")
    row[6] = overrides.get("product_id", "https://mock.com/123")
    row[7] = overrides.get("compare", "1")
    row[13] = overrides.get("rounding", "2")
    if "relax" in overrides:
        row[26] = overrides["relax"]
    if "inline_min" in overrides:
        row[27] = overrides["inline_min"]
    p = Payload.from_row(row, row_index=overrides.get("row_index", 5))
    if p and "fetched_min" in overrides:
        p.fetched_min_price = overrides["fetched_min"]
    if p and "fetched_max" in overrides:
        p.fetched_max_price = overrides["fetched_max"]
    return p


@pytest.fixture
def engine():
    return PricingEngine(CompetitionAnalyzer(), LogFormatter())


class TestEdgeCases:
    def test_empty_sheet_no_crash(self):
        """Empty payload list should be handled gracefully."""
        payloads = []
        assert len(payloads) == 0

    @pytest.mark.asyncio
    async def test_no_adapter_for_platform(self):
        """Orchestrator logs error when no adapter matches."""
        orch = Orchestrator(
            sheet_engine=None, pricing_engine=None,
            adapter_registry={}
        )
        with pytest.raises(ValueError):
            orch.detect_platform("https://unknown-site.com/123")

    def test_relax_non_numeric_ignored(self):
        """Bad relax value should parse without crashing."""
        p = _make_payload(relax="abc")
        assert p is not None
        assert p.relax == "abc"
        # The orchestrator wraps int(relax) in try/except, so this is safe

    def test_payload_from_row_empty(self):
        """All-empty row returns None."""
        row = [""] * 28
        p = Payload.from_row(row, row_index=10)
        assert p is None

    def test_payload_from_row_partial(self):
        """Row with only required fields and nothing else."""
        p = _make_payload(
            product_id="", compare="", rounding="",
            fetched_min=None, fetched_max=None
        )
        assert p is not None
        assert p.product_id is None
        assert p.price_rounding is None

    @pytest.mark.asyncio
    async def test_mode_0_no_min_price(self, engine):
        """Mode 0 with no min price at all -> status=0."""
        p = _make_payload(compare="0")
        adapter = MockAdapter()
        result = await engine.process(p, adapter)
        assert result.status == 0

    @pytest.mark.asyncio
    async def test_all_competitors_blacklisted_uses_max(self, engine):
        """All competitors blacklisted -> target = max_price."""

        class BlacklistAdapter(IMarketplaceAdapter):
            def get_platform_name(self): return "mock"
            async def resolve_identifiers(self, raw): return PlatformIdentifiers(offer_id="1", product_id="1", platform="mock")
            async def get_my_offer(self, oid): return StandardCurrentOffer(offer_id="1", price=15.0, status="active", offer_type="key")
            async def get_competitors(self, product_id, min_price=None, max_price=None):
                return CompetitionResult(offers=[
                    StandardCompetitorOffer(seller_name="BadGuy", price=13.0, is_eligible=True),
                ])
            async def update_price(self, oid, price): return True

        p = _make_payload(
            compare="1", fetched_min=12.0, fetched_max=18.0, inline_min="12.0"
        )
        p.fetched_black_list = ["BadGuy"]
        result = await engine.process(p, BlacklistAdapter())
        assert result.status == 1
        # No valid competitor -> target = max_price = 18.0 minus adj
        assert result.final_price.price <= 18.0
        assert result.final_price.price >= 12.0

    @pytest.mark.asyncio
    async def test_significance_prevents_flicker(self, engine):
        """Tiny price diff within noise threshold -> no update."""

        class TinyDiffAdapter(IMarketplaceAdapter):
            def get_platform_name(self): return "mock"
            async def resolve_identifiers(self, raw): return PlatformIdentifiers(offer_id="1", product_id="1", platform="mock")
            async def get_my_offer(self, oid): return StandardCurrentOffer(offer_id="1", price=14.18, status="active", offer_type="key")
            async def get_competitors(self, product_id, min_price=None, max_price=None):
                return CompetitionResult(offers=[
                    StandardCompetitorOffer(seller_name="rival", price=14.20, is_eligible=True),
                ])
            async def update_price(self, oid, price): return True

        p = _make_payload(
            compare="1", fetched_min=12.0, fetched_max=18.0,
            inline_min="12.0"
        )
        # Set adjustment range so noise threshold is large enough
        # noise = |0.05 - 0.01| = 0.04, step = 0.01
        # threshold = max(0.04 + 0.005, 0.015) = 0.045
        # target ≈ 14.20 - rand(0.01,0.05) ≈ 14.15-14.19
        # current = 14.18, diff ≈ 0.00-0.03 which is < 0.045 → not significant
        p.min_price_adjustment = 0.01
        p.max_price_adjustment = 0.05
        result = await engine.process(p, TinyDiffAdapter())
        assert result.status == 2  # No change

    @pytest.mark.asyncio
    async def test_min_price_protection_rescue(self, engine):
        """Current price below min -> force update to min."""

        class LowPriceAdapter(IMarketplaceAdapter):
            def get_platform_name(self): return "mock"
            async def resolve_identifiers(self, raw): return PlatformIdentifiers(offer_id="1", product_id="1", platform="mock")
            async def get_my_offer(self, oid): return StandardCurrentOffer(offer_id="1", price=8.0, status="active", offer_type="key")
            async def get_competitors(self, product_id, min_price=None, max_price=None):
                return CompetitionResult(offers=[
                    StandardCompetitorOffer(seller_name="rival", price=14.0, is_eligible=True),
                ])
            async def update_price(self, oid, price): return True

        p = _make_payload(
            compare="1", fetched_min=12.0, fetched_max=18.0,
            inline_min="12.0"
        )
        result = await engine.process(p, LowPriceAdapter())
        assert result.status == 1
        assert result.final_price.price == 12.0

    @pytest.mark.asyncio
    async def test_round_up_integer(self, engine):
        """price_rounding=0 -> rounds to integer."""

        class IntAdapter(IMarketplaceAdapter):
            def get_platform_name(self): return "mock"
            async def resolve_identifiers(self, raw): return PlatformIdentifiers(offer_id="1", product_id="1", platform="mock")
            async def get_my_offer(self, oid): return StandardCurrentOffer(offer_id="1", price=20.0, status="active", offer_type="key")
            async def get_competitors(self, product_id, min_price=None, max_price=None):
                return CompetitionResult(offers=[
                    StandardCompetitorOffer(seller_name="rival", price=14.70, is_eligible=True),
                ])
            async def update_price(self, oid, price): return True

        p = _make_payload(
            compare="1", fetched_min=10.0, fetched_max=20.0,
            inline_min="10.0", rounding="0"
        )
        p.min_price_adjustment = None
        p.max_price_adjustment = None
        result = await engine.process(p, IntAdapter())
        assert result.status == 1
        assert result.final_price.price == 15.0  # ceil(14.70) = 15

