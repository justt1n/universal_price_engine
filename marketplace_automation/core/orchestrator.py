import asyncio
import logging
from datetime import datetime
from typing import Dict, Optional, Tuple

from core.pricing_engine import PricingEngine
from core.sheet_engine import SheetEngine
from interfaces.marketplace_adapter import IMarketplaceAdapter
from models.sheet_models import Payload

logger = logging.getLogger(__name__)


class Orchestrator:
    """
    Main automation loop.

    FLOW:
    1. Read all enabled payloads from sheet
    2. For each batch of WORKERS payloads:
       a. Hydrate each payload (fetch external values)
       b. Detect platform from product_id
       c. Run PricingEngine.process() with the correct adapter
       d. If result.status == 1: call adapter.update_price()
       e. Collect log data
    3. Batch-write all logs to sheet
    4. Sleep and repeat
    """

    def __init__(
        self,
        sheet_engine: SheetEngine,
        pricing_engine: PricingEngine,
        adapter_registry: Dict[str, IMarketplaceAdapter],
        workers: int = 1,
        sleep_time: int = 5
    ):
        self.sheet_engine = sheet_engine
        self.pricing_engine = pricing_engine
        self.adapter_registry = adapter_registry
        self.workers = workers
        self.sleep_time = sleep_time
        self._running = True

    def detect_platform(self, product_id: str) -> str:
        """
        Detect marketplace platform from product_id string.

        Strategy: Check if the product_id contains a known domain.
        Falls back to first registered adapter if no match and only one exists.
        """
        if not product_id:
            raise ValueError("product_id is empty")

        domain_map = {
            "driffle.com": "driffle",
            "g2a.com": "g2a",
            "gamivo.com": "gamivo",
            "kinguin.net": "kinguin",
        }
        for domain, platform in domain_map.items():
            if domain in product_id.lower():
                return platform

        # If product_id is just a number and only one adapter is registered
        if len(self.adapter_registry) == 1:
            return next(iter(self.adapter_registry))

        raise ValueError(f"Cannot detect platform from: {product_id}")

    async def run_forever(self):
        """Main infinite loop with error recovery."""
        while self._running:
            try:
                logger.info("===== NEW ROUND =====")
                await self._run_one_round()
                logger.info(f"Round finished. Sleeping {self.sleep_time}s...")
                await asyncio.sleep(self.sleep_time)
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.critical(f"Error in main loop: {e}. Retrying in 30s.", exc_info=True)
                await asyncio.sleep(30)

    async def _run_one_round(self):
        """Process all enabled payloads in batched chunks."""
        payloads = await asyncio.to_thread(self.sheet_engine.get_payloads)
        if not payloads:
            logger.info("No payloads to process.")
            return

        logger.info(f"Found {len(payloads)} payloads. Workers={self.workers}")

        sheets_lock = asyncio.Semaphore(1)  # Serialize sheet reads

        for i in range(0, len(payloads), self.workers):
            batch = payloads[i:i + self.workers]
            batch_num = (i // self.workers) + 1
            logger.info(f"--- Batch {batch_num} ({len(batch)} items) ---")

            tasks = [
                self._process_one(p, sheets_lock)
                for p in batch
            ]
            results = await asyncio.gather(*tasks, return_exceptions=True)

            # Collect successful results for logging
            updates = []
            for r in results:
                if isinstance(r, Exception):
                    logger.error(f"Task failed: {r}", exc_info=True)
                elif r is not None:
                    updates.append(r)

            # Batch-write logs
            if updates:
                await asyncio.to_thread(self.sheet_engine.batch_write_logs, updates)

    async def _process_one(
        self, payload: Payload, sheets_lock: asyncio.Semaphore
    ) -> Optional[Tuple[Payload, dict]]:
        """Process a single payload end-to-end."""
        try:
            # 1. Hydrate (serialized via lock to respect Google API rate limits)
            async with sheets_lock:
                hydrated = await asyncio.to_thread(
                    self.sheet_engine.hydrate_payload, payload
                )

            # 2. Detect platform
            platform = self.detect_platform(str(hydrated.product_id or ""))
            adapter = self.adapter_registry.get(platform)
            if not adapter:
                return (payload, {
                    'note': f"Error: No adapter for platform '{platform}'",
                    'last_update': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
                })

            # 3. Run pricing engine
            result = await self.pricing_engine.process(hydrated, adapter)

            # 4. Execute update if needed
            log_data = None
            if result.status == 1 and result.final_price and result.offer_id:
                success = await adapter.update_price(
                    offer_id=result.offer_id,
                    new_price=result.final_price.price
                )
                timestamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
                if success:
                    logger.info(
                        f"SUCCESS: {payload.product_name} -> {result.final_price.price:.3f}"
                    )
                    log_data = {'note': result.log_message, 'last_update': timestamp}
                else:
                    log_data = {
                        'note': f"{result.log_message}\n\nERROR: API update failed.",
                        'last_update': timestamp
                    }
            else:
                log_data = {
                    'note': result.log_message,
                    'last_update': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
                }

            # 5. Relax
            if payload.relax:
                try:
                    sleep_s = int(payload.relax)
                    if sleep_s > 0:
                        await asyncio.sleep(sleep_s)
                except (ValueError, TypeError):
                    pass

            return (payload, log_data) if log_data else None

        except Exception as e:
            logger.error(f"Error processing row {payload.row_index}: {e}", exc_info=True)
            return (payload, {
                'note': f"Error: {e}",
                'last_update': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
            })

    def stop(self):
        """Signal the orchestrator to stop after current round."""
        self._running = False

