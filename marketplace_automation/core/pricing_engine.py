import logging
import random
from typing import Optional

from core.competition_analyzer import CompetitionAnalyzer
from core.log_formatter import LogFormatter
from models.processing_models import ProcessingResult, CompareTarget, AnalysisResult
from models.sheet_models import Payload
from models.standard_models import StandardCurrentOffer
from utils.math_utils import round_up_to_n_decimals

logger = logging.getLogger(__name__)


class PricingEngine:
    """
    Stateless pricing calculator.

    Receives: Payload (with hydrated values) + adapter
    Returns: ProcessingResult (with status, final_price, log_message)

    Does NOT call any APIs directly — delegates to the adapter via interface.
    """

    def __init__(self, analyzer: CompetitionAnalyzer, log_formatter: LogFormatter):
        self.analyzer = analyzer
        self.log_formatter = log_formatter

    async def process(self, payload: Payload, adapter) -> ProcessingResult:
        """
        Full processing pipeline for one payload.

        STEPS:
        1. Resolve platform IDs via adapter
        2. Fetch current offer details via adapter
        3. Determine compare mode
        4. If mode > 0: fetch competitors via adapter, run analysis
        5. Calculate final price (formula + clamp + round)
        6. Apply min price protection
        7. Apply mode-specific decision (update / hold / skip)
        8. Return ProcessingResult
        """
        # STEP 1: Resolve IDs
        try:
            ids = await adapter.resolve_identifiers(payload.product_id)
            payload.offer_id = ids.offer_id
            payload.real_product_id = ids.product_id
        except Exception as e:
            return ProcessingResult(
                status=0, payload=payload,
                log_message=f"Error resolving IDs: {e}"
            )

        # STEP 2: Get my current offer
        current_offer = await adapter.get_my_offer(ids.offer_id)
        if not current_offer:
            return ProcessingResult(
                status=0, payload=payload,
                log_message=f"Failed to fetch current offer for {payload.product_name}"
            )
        payload.current_price = current_offer.price
        payload.offer_id = current_offer.offer_id

        mode = payload.compare_mode

        # STEP 3: MODE 0 — No Compare
        if mode == 0:
            return self._handle_mode_0(payload, current_offer)

        # STEP 4: Fetch competitors
        comp_result = await adapter.get_competitors(
            product_id=ids.product_id,
            min_price=payload.fetched_min_price,
            max_price=payload.fetched_max_price
        )

        # STEP 5: Analyze competition
        analysis = None
        if comp_result.offers:
            analysis = self.analyzer.analyze(payload, comp_result.offers)
            target = self._calc_final_price(payload, analysis.competitive_price)
            competitor_name = analysis.competitor_name or "No Competition"
        else:
            target = self._calc_final_price(payload, None)
            competitor_name = "No Competition"

        # STEP 6: Min price protection
        min_price_val = payload.fetched_min_price
        if min_price_val is None:
            min_price_val = payload.get_min_price_value()

        if min_price_val is None:
            return ProcessingResult(
                status=0, payload=payload,
                log_message=self.log_formatter.format("no_min_price", payload, target, analysis)
            )

        if payload.current_price < min_price_val:
            # Rescue: force price back to min
            target = min_price_val
            payload.applied_adj = 0.0

        if target < min_price_val:
            return ProcessingResult(
                status=0, payload=payload,
                log_message=self.log_formatter.format("below_min", payload, target, analysis)
            )

        # STEP 7: Mode-specific decision
        if mode == 1:
            return self._handle_mode_1(payload, target, competitor_name, analysis, current_offer)
        elif mode == 2:
            return self._handle_mode_2(payload, target, competitor_name, analysis, current_offer)

        return ProcessingResult(
            status=0, payload=payload,
            log_message=f"Unknown mode: {mode}"
        )

    def _calc_final_price(self, payload: Payload, competitor_price: Optional[float]) -> float:
        """Apply the pricing formula: raw → adjust → clamp → round."""
        payload.applied_adj = 0.0

        # Step 1: Raw target
        price = competitor_price
        if price is None:
            price = payload.fetched_max_price
        if price is None:
            return 0.0  # Cannot determine — will be caught by min price protection

        # Step 2: Random undercut
        if payload.min_price_adjustment is not None and payload.max_price_adjustment is not None:
            min_a = min(payload.min_price_adjustment, payload.max_price_adjustment)
            max_a = max(payload.min_price_adjustment, payload.max_price_adjustment)
            adj = random.uniform(min_a, max_a)
            payload.applied_adj = adj
            price -= adj

        # Step 3: Clamp
        if payload.fetched_min_price is not None:
            price = max(price, payload.fetched_min_price)
        if payload.fetched_max_price is not None:
            price = min(price, payload.fetched_max_price)

        # Step 4: Round up
        rounding = payload.price_rounding if payload.price_rounding is not None else 2
        price = round_up_to_n_decimals(price, rounding)

        return price

    def _handle_mode_0(self, payload: Payload, current_offer: StandardCurrentOffer) -> ProcessingResult:
        """No Compare: target = min_price."""
        min_price_val = payload.fetched_min_price
        if min_price_val is None:
            min_price_val = payload.get_min_price_value()

        if min_price_val is None:
            return ProcessingResult(
                status=0, payload=payload,
                log_message="Mode 0: No min price set"
            )

        rounding = payload.price_rounding if payload.price_rounding is not None else 2
        target = round_up_to_n_decimals(min_price_val, rounding)
        payload.applied_adj = 0.0

        return ProcessingResult(
            status=1, payload=payload,
            final_price=CompareTarget(name="No Comparison", price=target),
            log_message=self.log_formatter.format("not_compare", payload, target),
            offer_id=payload.offer_id, offer_type=current_offer.offer_type
        )

    def _handle_mode_1(
        self, payload: Payload, target: float, comp_name: str,
        analysis: Optional[AnalysisResult], current_offer: StandardCurrentOffer
    ) -> ProcessingResult:
        """Always Follow: update to target regardless of direction."""
        if not self._is_significant(payload.current_price, target, payload):
            return ProcessingResult(
                status=2, payload=payload, offer_id=payload.offer_id,
                log_message=self.log_formatter.format("equal", payload, payload.current_price, analysis)
            )
        return ProcessingResult(
            status=1, payload=payload,
            final_price=CompareTarget(name=comp_name, price=target),
            log_message=self.log_formatter.format("compare", payload, target, analysis),
            offer_id=payload.offer_id, offer_type=current_offer.offer_type
        )

    def _handle_mode_2(
        self, payload: Payload, target: float, comp_name: str,
        analysis: Optional[AnalysisResult], current_offer: StandardCurrentOffer
    ) -> ProcessingResult:
        """Smart Follow: only decrease, never increase."""
        # If we're already cheaper → hold position
        if payload.current_price < target and self._is_significant(payload.current_price, target, payload):
            msg = self.log_formatter.format("equal", payload, payload.current_price, analysis)
            msg = msg.replace("matches target", "already below target (Mode 2 — Hold)")
            return ProcessingResult(
                status=2, payload=payload, offer_id=payload.offer_id,
                log_message=msg
            )
        # If noise → hold
        if not self._is_significant(payload.current_price, target, payload):
            return ProcessingResult(
                status=2, payload=payload, offer_id=payload.offer_id,
                log_message=self.log_formatter.format("equal", payload, payload.current_price, analysis)
            )
        # Undercut
        return ProcessingResult(
            status=1, payload=payload,
            final_price=CompareTarget(name=comp_name, price=target),
            log_message=self.log_formatter.format("compare", payload, target, analysis),
            offer_id=payload.offer_id, offer_type=current_offer.offer_type
        )

    @staticmethod
    def _is_significant(price1: float, price2: float, payload: Payload) -> bool:
        """True if price difference exceeds noise threshold."""
        rounding = payload.price_rounding if payload.price_rounding is not None else 2
        step = 1 / (10 ** rounding)

        noise = 0.0
        if payload.min_price_adjustment is not None and payload.max_price_adjustment is not None:
            noise = abs(payload.max_price_adjustment - payload.min_price_adjustment)

        threshold = max(noise + step * 0.5, step * 1.5)
        return abs(price1 - price2) > threshold

