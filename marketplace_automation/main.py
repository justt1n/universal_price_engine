import asyncio
import logging
import signal
from typing import Dict

from clients.google_sheets_client import GoogleSheetsClient
from core.competition_analyzer import CompetitionAnalyzer
from core.log_formatter import LogFormatter
from core.orchestrator import Orchestrator
from core.pricing_engine import PricingEngine
from core.sheet_engine import SheetEngine
from interfaces.marketplace_adapter import IMarketplaceAdapter
from utils.config import settings

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


async def main():
    # 1. Create Google Sheets client
    sheets_client = GoogleSheetsClient(settings.GOOGLE_KEY_PATH)

    # 2. Create core engines
    sheet_engine = SheetEngine(sheets_client, settings)
    analyzer = CompetitionAnalyzer()
    log_formatter = LogFormatter()
    pricing_engine = PricingEngine(analyzer, log_formatter)

    # 3. Adapter registry — empty for now, adapters added in later phases
    adapter_registry: Dict[str, IMarketplaceAdapter] = {}

    # 4. Create orchestrator
    orchestrator = Orchestrator(
        sheet_engine=sheet_engine,
        pricing_engine=pricing_engine,
        adapter_registry=adapter_registry,
        workers=settings.WORKERS,
        sleep_time=settings.SLEEP_TIME
    )

    # 5. Signal handlers for graceful shutdown
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(sig, orchestrator.stop)

    # 6. Run
    logger.info("Starting marketplace automation framework...")
    try:
        await orchestrator.run_forever()
    finally:
        for adapter in adapter_registry.values():
            await adapter.close()
        logger.info("Shutdown complete.")


if __name__ == "__main__":
    asyncio.run(main())

