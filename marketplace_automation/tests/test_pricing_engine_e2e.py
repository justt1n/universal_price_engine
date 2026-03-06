import pytest
from core.competition_analyzer import CompetitionAnalyzer
from core.log_formatter import LogFormatter
from core.pricing_engine import PricingEngine
from models.standard_models import StandardCompetitorOffer
from tests.conftest import ConfigurableMockAdapter, make_payload


@pytest.fixture
def engine():
    return PricingEngine(CompetitionAnalyzer(), LogFormatter())


class TestPricingEngineE2E:
    @pytest.mark.asyncio
    async def test_mode1_undercut_competitor(self, engine):
        adapter = ConfigurableMockAdapter(
            my_price=15.00,
            competitors=[StandardCompetitorOffer(seller_name="AlphaKeys", price=14.20, is_eligible=True)]
        )
        p = make_payload(min_adj=0.01, max_adj=0.05, fetched_min=12.50, fetched_max=18.00, inline_min_price="12.50")
        result = await engine.process(p, adapter)
        assert result.status == 1
        assert 12.50 <= result.final_price.price <= 14.19
        assert result.log_message is not None

    @pytest.mark.asyncio
    async def test_mode1_no_competitors_use_max(self, engine):
        adapter = ConfigurableMockAdapter(my_price=15.00, competitors=[])
        p = make_payload(min_adj=0.01, max_adj=0.05, fetched_min=12.50, fetched_max=18.00, inline_min_price="12.50")
        result = await engine.process(p, adapter)
        # No competitor → target = max - adj
        assert result.status == 1
        assert result.final_price.price <= 18.00
        assert result.final_price.price >= 12.50

    @pytest.mark.asyncio
    async def test_mode1_competitor_below_min(self, engine):
        adapter = ConfigurableMockAdapter(
            my_price=15.00,
            competitors=[StandardCompetitorOffer(seller_name="LowSeller", price=10.00, is_eligible=False, note="Base < Min")]
        )
        p = make_payload(min_adj=0.01, max_adj=0.05, fetched_min=12.50, fetched_max=18.00, inline_min_price="12.50")
        result = await engine.process(p, adapter)
        # Only ineligible competitor → target = max
        assert result.status == 1
        assert result.final_price.price >= 12.50

    @pytest.mark.asyncio
    async def test_mode1_price_already_matches(self, engine):
        adapter = ConfigurableMockAdapter(
            my_price=14.18,
            competitors=[StandardCompetitorOffer(seller_name="AlphaKeys", price=14.20, is_eligible=True)]
        )
        p = make_payload(min_adj=0.01, max_adj=0.05, fetched_min=12.50, fetched_max=18.00, inline_min_price="12.50")
        result = await engine.process(p, adapter)
        assert result.status == 2  # Within noise threshold

    @pytest.mark.asyncio
    async def test_mode0_inline_min(self, engine):
        adapter = ConfigurableMockAdapter(my_price=15.00)
        p = make_payload(compare_mode="0", fetched_min=8.50, inline_min_price="8.50")
        result = await engine.process(p, adapter)
        assert result.status == 1
        assert result.final_price.price == 8.50

    @pytest.mark.asyncio
    async def test_mode0_no_min_price(self, engine):
        adapter = ConfigurableMockAdapter(my_price=15.00)
        p = make_payload(compare_mode="0")
        result = await engine.process(p, adapter)
        assert result.status == 0
        assert "No min price" in result.log_message

    @pytest.mark.asyncio
    async def test_mode2_already_cheaper(self, engine):
        adapter = ConfigurableMockAdapter(
            my_price=13.00,
            competitors=[StandardCompetitorOffer(seller_name="AlphaKeys", price=14.20, is_eligible=True)]
        )
        p = make_payload(compare_mode="2", min_adj=0.01, max_adj=0.05, fetched_min=12.50, fetched_max=18.00, inline_min_price="12.50")
        result = await engine.process(p, adapter)
        assert result.status == 2  # Hold

    @pytest.mark.asyncio
    async def test_mode2_needs_decrease(self, engine):
        adapter = ConfigurableMockAdapter(
            my_price=16.00,
            competitors=[StandardCompetitorOffer(seller_name="AlphaKeys", price=14.20, is_eligible=True)]
        )
        p = make_payload(compare_mode="2", min_adj=0.01, max_adj=0.05, fetched_min=12.50, fetched_max=18.00, inline_min_price="12.50")
        result = await engine.process(p, adapter)
        assert result.status == 1
        assert result.final_price.price < 16.00

    @pytest.mark.asyncio
    async def test_mode2_within_noise(self, engine):
        adapter = ConfigurableMockAdapter(
            my_price=14.17,
            competitors=[StandardCompetitorOffer(seller_name="AlphaKeys", price=14.20, is_eligible=True)]
        )
        p = make_payload(compare_mode="2", min_adj=0.01, max_adj=0.05, fetched_min=12.50, fetched_max=18.00, inline_min_price="12.50")
        result = await engine.process(p, adapter)
        assert result.status == 2  # Noise threshold → hold

    @pytest.mark.asyncio
    async def test_min_price_protection_rescue(self, engine):
        adapter = ConfigurableMockAdapter(
            my_price=10.00,
            competitors=[StandardCompetitorOffer(seller_name="AlphaKeys", price=14.20, is_eligible=True)]
        )
        p = make_payload(min_adj=0.01, max_adj=0.05, fetched_min=12.50, fetched_max=18.00, inline_min_price="12.50")
        result = await engine.process(p, adapter)
        assert result.status == 1
        assert result.final_price.price == 12.50

    @pytest.mark.asyncio
    async def test_clamp_to_min_floor(self, engine):
        adapter = ConfigurableMockAdapter(
            my_price=15.00,
            competitors=[StandardCompetitorOffer(seller_name="AlphaKeys", price=12.80, is_eligible=True)]
        )
        p = make_payload(min_adj=0.50, max_adj=0.50, fetched_min=12.50, fetched_max=18.00, inline_min_price="12.50")
        result = await engine.process(p, adapter)
        assert result.status == 1
        assert result.final_price.price == 12.50  # 12.80-0.50=12.30 → clamped to 12.50

    @pytest.mark.asyncio
    async def test_clamp_to_max_ceiling(self, engine):
        adapter = ConfigurableMockAdapter(my_price=15.00, competitors=[])
        p = make_payload(min_adj=0.0, max_adj=0.0, fetched_min=12.50, fetched_max=18.00, inline_min_price="12.50")
        result = await engine.process(p, adapter)
        assert result.final_price.price == 18.00

    @pytest.mark.asyncio
    async def test_round_up_behavior(self, engine):
        adapter = ConfigurableMockAdapter(
            my_price=15.00,
            competitors=[StandardCompetitorOffer(seller_name="AlphaKeys", price=14.236, is_eligible=True)]
        )
        p = make_payload(fetched_min=12.50, fetched_max=18.00, inline_min_price="12.50")
        result = await engine.process(p, adapter)
        assert result.status == 1
        assert result.final_price.price == 14.24  # ceil, not round

    @pytest.mark.asyncio
    async def test_zero_rounding(self, engine):
        adapter = ConfigurableMockAdapter(
            my_price=20.00,
            competitors=[StandardCompetitorOffer(seller_name="AlphaKeys", price=14.70, is_eligible=True)]
        )
        p = make_payload(rounding=0, fetched_min=10.00, fetched_max=20.00, inline_min_price="10.00")
        result = await engine.process(p, adapter)
        assert result.status == 1
        assert result.final_price.price == 15.0  # ceil(14.70) = 15

    @pytest.mark.asyncio
    async def test_no_adjustment_range(self, engine):
        adapter = ConfigurableMockAdapter(
            my_price=15.00,
            competitors=[StandardCompetitorOffer(seller_name="AlphaKeys", price=14.20, is_eligible=True)]
        )
        p = make_payload(fetched_min=12.50, fetched_max=18.00, inline_min_price="12.50")
        result = await engine.process(p, adapter)
        assert result.status == 1
        assert result.final_price.price == 14.20

    @pytest.mark.asyncio
    async def test_resolve_fails(self, engine):
        adapter = ConfigurableMockAdapter(resolve_fails=True)
        p = make_payload(fetched_min=12.50, fetched_max=18.00, inline_min_price="12.50")
        result = await engine.process(p, adapter)
        assert result.status == 0
        assert "Error resolving IDs" in result.log_message

    @pytest.mark.asyncio
    async def test_offer_not_found(self, engine):
        adapter = ConfigurableMockAdapter(offer_fails=True)
        p = make_payload(fetched_min=12.50, fetched_max=18.00, inline_min_price="12.50")
        result = await engine.process(p, adapter)
        assert result.status == 0
        assert "Failed to fetch current offer" in result.log_message

    @pytest.mark.asyncio
    async def test_update_api_fails(self, engine):
        adapter = ConfigurableMockAdapter(
            my_price=15.00,
            competitors=[StandardCompetitorOffer(seller_name="AlphaKeys", price=14.20, is_eligible=True)],
            update_succeeds=False,
        )
        p = make_payload(min_adj=0.01, max_adj=0.05, fetched_min=12.50, fetched_max=18.00, inline_min_price="12.50")
        result = await engine.process(p, adapter)
        assert result.status == 1  # Engine says update needed
        # Actual update call returns False — orchestrator handles logging that
        success = await adapter.update_price(result.offer_id, result.final_price.price)
        assert success is False

