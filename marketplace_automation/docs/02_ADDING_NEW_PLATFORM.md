# Adding a New Platform

## Checklist

```
□ 1. Create models/{platform}_models.py     — API response Pydantic models
□ 2. Create clients/{platform}_client.py     — Low-level API calls
□ 3. Create auth/{platform}_auth.py          — Auth handler (if needed)
□ 4. Create adapters/{platform}_adapter.py   — Implement IMarketplaceAdapter
       □ get_platform_name()
       □ resolve_identifiers()
       □ get_my_offer()                       — Must return BASE price
       □ get_competitors()                    — Must return BASE prices
       □ update_price()                       — Input is BASE price
       □ close()
□ 5. Register in main.py adapter_registry
□ 6. Add platform domain to orchestrator's detect_platform() domain_map
□ 7. Add platform-specific settings to utils/config.py and settings.env
□ 8. Test: verify core/ was NOT modified
```

## Step-by-Step Guide

### 1. API Response Models

Create `models/{platform}_models.py` with Pydantic models for each API response.

```python
from pydantic import BaseModel, ConfigDict

class MyPlatformOfferResponse(BaseModel):
    model_config = ConfigDict(extra='ignore')
    offer_id: str
    price: float
    status: str
```

### 2. API Client

Create `clients/{platform}_client.py`. For REST APIs, extend `BaseRestAPIClient`:

```python
from clients.base_rest_client import BaseRestAPIClient

class MyPlatformClient(BaseRestAPIClient):
    def __init__(self, base_url, auth_handler):
        super().__init__(base_url)
        self.auth = auth_handler

    async def _prepare_payload(self, auth_required=False, **kwargs):
        payload = dict(kwargs)
        if auth_required:
            headers = await self.auth.get_auth_headers()
            payload["_headers"] = headers
        return payload

    async def get_offer(self, offer_id):
        return await self.get(f"/offers/{offer_id}", MyPlatformOfferResponse, auth_required=True)
```

### 3. Auth Handler (if needed)

Create `auth/{platform}_auth.py` implementing `IAuthHandler`:

```python
from auth.base_auth import IAuthHandler

class MyPlatformAuth(IAuthHandler):
    async def get_auth_headers(self):
        return {"Authorization": f"Bearer {self._token}"}
```

### 4. Adapter

Create `adapters/{platform}_adapter.py` implementing all 5 methods:

```python
from interfaces.marketplace_adapter import IMarketplaceAdapter
from models.standard_models import PlatformIdentifiers, StandardCurrentOffer, CompetitionResult

class MyPlatformAdapter(IMarketplaceAdapter):
    def get_platform_name(self):
        return "myplatform"

    async def resolve_identifiers(self, raw_product_id):
        # Parse URL/ID → PlatformIdentifiers
        ...

    async def get_my_offer(self, offer_id):
        # Fetch and normalize to StandardCurrentOffer (BASE price!)
        ...

    async def get_competitors(self, product_id, min_price=None, max_price=None):
        # Fetch, filter, normalize to CompetitionResult (BASE prices!)
        ...

    async def update_price(self, offer_id, new_price):
        # new_price is BASE. Reverse-calculate retail if needed.
        ...

    async def close(self):
        await self.client.close()
```

### 5. Register in main.py

```python
# In main():
adapter_registry = {
    "myplatform": my_platform_adapter,
}
```

### 6. Add Domain Detection

In `core/orchestrator.py`, add your domain to `detect_platform()`:

```python
domain_map = {
    "myplatform.com": "myplatform",
    # ...existing domains...
}
```

### 7. Critical: BASE Price Rule

All prices in `StandardCurrentOffer` and `StandardCompetitorOffer` MUST be **BASE prices** (what the seller actually receives after marketplace commission).

If the marketplace API returns retail/display prices, your adapter must convert:
- `base_price = retail_price * (1 - commission_rate)`
- Or call a commission API if available

### 8. Verify Core Unchanged

After implementation, run:
```bash
git diff core/ interfaces/ models/standard_models.py models/sheet_models.py models/processing_models.py
```
If any of these files changed, refactor your adapter instead.

