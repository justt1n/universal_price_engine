from abc import ABC, abstractmethod
from typing import Optional

from models.standard_models import (
    PlatformIdentifiers, StandardCurrentOffer, CompetitionResult
)


class IMarketplaceAdapter(ABC):
    """
    Contract for any marketplace platform integration.

    Implement these 4+1 methods and the entire framework works for your platform.

    CRITICAL RULES:
    1. ALL prices returned MUST be BASE prices (what you actually receive
       after marketplace commission). If the marketplace shows retail prices,
       YOUR adapter must handle commission deduction internally.
    2. resolve_identifiers() must handle the raw product_id string from the sheet
       (which may be a URL, a numeric ID, or a slug) and resolve it into the
       platform-specific IDs needed for subsequent API calls.
    3. get_competitors() receives min/max BASE price bounds. The adapter should
       mark offers outside this range as is_eligible=False in the returned
       StandardCompetitorOffer objects.
    4. update_price() receives the BASE price to set. If the marketplace API
       needs a retail/selling price, the adapter must reverse-calculate it.
    """

    @abstractmethod
    def get_platform_name(self) -> str:
        """Return platform identifier string, e.g. 'driffle', 'g2a', 'gamivo'"""
        ...

    @abstractmethod
    async def resolve_identifiers(self, raw_product_id: str) -> PlatformIdentifiers:
        """
        Parse/resolve the raw product identifier from the sheet into typed IDs.

        Examples:
        - URL "https://example.com/.../700583" -> offer_id="700583",
          then call API to get product_id
        - Plain numeric ID "700583" -> use directly
        """
        ...

    @abstractmethod
    async def get_my_offer(self, offer_id: str) -> Optional[StandardCurrentOffer]:
        """
        Fetch YOUR current listing details and normalize to StandardCurrentOffer.
        Returns None if the offer doesn't exist or the API call fails.
        """
        ...

    @abstractmethod
    async def get_competitors(
        self,
        product_id: str,
        min_price: Optional[float] = None,
        max_price: Optional[float] = None
    ) -> CompetitionResult:
        """
        Fetch competitor offers and normalize to CompetitionResult.

        Must filter out:
        - Your own offers (belongsToYou)
        - Out-of-stock offers
        - Offers that can't be purchased

        Must set is_eligible=False for offers outside [min_price, max_price] range.
        Must convert retail prices to BASE prices (commission deduction).
        """
        ...

    @abstractmethod
    async def update_price(self, offer_id: str, new_price: float) -> bool:
        """
        Update your listing's price. new_price is BASE price.
        Returns True on success, False on failure.
        """
        ...

    async def close(self):
        """Optional cleanup. Override to close HTTP clients, browsers, etc."""
        pass

