# Phase 3: Interface, Infrastructure & Entry Point

> **Goal:** Define the adapter interface contract, build the base REST client with retry logic, create the auth system, implement the orchestrator, create the `main.py` entry point, and validate the full framework with an integration test using a mock adapter.  
> **Estimated Time:** Day 5-6  
> **Dependencies:** Phase 1 (models) and Phase 2 (core engines) must be complete.

---

## 3.1 Implement `interfaces/marketplace_adapter.py`

**Reference:** Grand Design §10

### Class: `IMarketplaceAdapter(ABC)`

The **ONLY CONTRACT** a new platform needs to fulfill. This is the boundary between core and adapters.

**Abstract methods:**

| Method | Signature | Returns | Description |
|--------|-----------|---------|-------------|
| `get_platform_name` | `() -> str` | Platform identifier | e.g., `"driffle"`, `"gamivo"`, `"kinguin"` |
| `resolve_identifiers` | `async (raw_product_id: str) -> PlatformIdentifiers` | Typed IDs | Parse URL/slug/number into offer_id + product_id |
| `get_my_offer` | `async (offer_id: str) -> Optional[StandardCurrentOffer]` | Your listing | Normalized offer with BASE price |
| `get_competitors` | `async (product_id: str, min_price=None, max_price=None) -> CompetitionResult` | Competitor list | Filtered, with BASE prices. `is_eligible=False` for out-of-range |
| `update_price` | `async (offer_id: str, new_price: float) -> bool` | Success flag | `new_price` is BASE price |

**Optional method:**
| Method | Signature | Description |
|--------|-----------|-------------|
| `close` | `async ()` | Cleanup: close HTTP clients, browsers, etc. Default: no-op |

### Critical Rules (Document in Docstrings):
1. ALL prices returned MUST be BASE prices (what you actually receive after commission)
2. `resolve_identifiers()` must handle URLs, numeric IDs, and slugs
3. `get_competitors()` must mark out-of-range offers as `is_eligible=False`
4. `update_price()` receives BASE price — adapter must reverse-calculate retail if needed

## 3.2 Implement `clients/base_rest_client.py`

**Reference:** Grand Design §13.1

### Class: `BaseRestAPIClient(ABC)`

Async REST client foundation shared by all REST-based adapters.

**Constructor:**
- `base_url: str` — API base URL
- `headers: Optional[Dict]` — default headers (User-Agent, Content-Type, Accept)
- Creates `httpx.AsyncClient` with:
  - `timeout=60`
  - `limits=httpx.Limits(max_connections=100, max_keepalive_connections=20)`

**Retry logic** (via `tenacity`):
- 6 attempts max
- Exponential backoff: multiplier=5, min=1s, max=30s
- Retry on: network errors, 5xx status codes, queue-limit-exceeded
- Do NOT retry on: 4xx client errors (except specific cases)

**Methods:**

| Method | Description |
|--------|-------------|
| `_request(method, endpoint, params, json_data)` | Core request method with retry decorator |
| `_prepare_payload(auth_required, **kwargs)` | **Abstract** — subclasses add auth headers/params |
| `get(endpoint, response_model, auth_required, **kwargs)` | GET request → validate response with Pydantic model |
| `post(endpoint, response_model, auth_required, **kwargs)` | POST request → validate response with Pydantic model |
| `patch(endpoint, response_model, auth_required, **kwargs)` | PATCH request → validate response with Pydantic model |
| `close()` | Close the httpx client |

### Retry Predicate: `_is_retryable_exception`
- `httpx.ConnectError`, `httpx.ReadTimeout` → retry
- `httpx.HTTPStatusError` with 5xx → retry
- `httpx.HTTPStatusError` with 4xx → DO NOT retry
- Check for queue-limit-exceeded in response body → retry

## 3.3 Implement `auth/base_auth.py`

**Reference:** Grand Design §14

### Class: `IAuthHandler(ABC)`

| Method | Signature | Description |
|--------|-----------|-------------|
| `get_auth_headers` | `async () -> Dict[str, str]` | Return auth headers (e.g., `{"Authorization": "Bearer ..."}`) |
| `close` | `async ()` | Optional cleanup. Default: no-op |

## 3.4 Implement `core/orchestrator.py`

**Reference:** Grand Design §11

### Class: `Orchestrator`

**Constructor:**
- `sheet_engine: SheetEngine`
- `pricing_engine: PricingEngine`
- `adapter_registry: Dict[str, IMarketplaceAdapter]` — platform name → adapter instance
- `workers: int = 1` — concurrency level
- `sleep_time: int = 5` — seconds between rounds
- `_running: bool = True` — shutdown flag

### Method: `detect_platform(product_id: str) -> str`

Strategy:
1. Check if `product_id` contains a known domain → return platform name
2. Domain map: `driffle.com` → `"driffle"`, `g2a.com` → `"g2a"`, `gamivo.com` → `"gamivo"`, `kinguin.net` → `"kinguin"`
3. If product_id is just a number and only one adapter registered → return that adapter
4. Otherwise → raise `ValueError`

### Method: `async run_forever()`

Infinite loop:
1. Call `_run_one_round()`
2. Sleep `sleep_time` seconds
3. On `asyncio.CancelledError` → break
4. On other exceptions → log critical, sleep 30s, retry

### Method: `async _run_one_round()`

1. Fetch payloads via `sheet_engine.get_payloads()` (in thread)
2. If no payloads → return
3. Create `asyncio.Semaphore(1)` for serializing sheet reads
4. Process in batches of `workers`:
   - Create tasks with `_process_one()`
   - `asyncio.gather(*tasks, return_exceptions=True)`
   - Collect successful results, log exceptions
   - Batch-write logs for the batch

### Method: `async _process_one(payload, sheets_lock)`

1. **Hydrate** (under semaphore lock) — `sheet_engine.hydrate_payload()`
2. **Detect platform** — `detect_platform(payload.product_id)`
3. **Get adapter** from registry
4. **Process** — `pricing_engine.process(hydrated, adapter)`
5. **Execute update** — if `result.status == 1`, call `adapter.update_price()`
6. **Build log_data** — `{'note': ..., 'last_update': timestamp}`
7. **Relax** — if `payload.relax` is set, sleep that many seconds
8. Return `(payload, log_data)` or `None`
9. On exception → return `(payload, {'note': f"Error: {e}"})`

### Method: `stop()`
- Set `_running = False`

## 3.5 Implement `main.py` — Application Entry Point

**Reference:** Grand Design §11, §18.3

The application entry point — bootstraps core components and runs the framework.  
**No adapters are registered yet.** The `adapter_registry` starts empty; adapters will be added in future phases.

### Flow:

```python
async def main():
    # 1. Load settings
    settings = Settings()
    
    # 2. Create Google Sheets client
    sheets_client = GoogleSheetsClient(settings.GOOGLE_KEY_PATH)
    
    # 3. Create core engines
    sheet_engine = SheetEngine(sheets_client, settings)
    analyzer = CompetitionAnalyzer()
    log_formatter = LogFormatter()
    pricing_engine = PricingEngine(analyzer, log_formatter)
    
    # 4. Adapter registry — empty for now, adapters added in later phases
    adapter_registry: Dict[str, IMarketplaceAdapter] = {}
    
    # 5. Create orchestrator
    orchestrator = Orchestrator(
        sheet_engine=sheet_engine,
        pricing_engine=pricing_engine,
        adapter_registry=adapter_registry,
        workers=settings.WORKERS,
        sleep_time=settings.SLEEP_TIME
    )
    
    # 6. Signal handlers for graceful shutdown
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(sig, orchestrator.stop)
    
    # 7. Run
    try:
        await orchestrator.run_forever()
    finally:
        for adapter in adapter_registry.values():
            await adapter.close()

if __name__ == "__main__":
    asyncio.run(main())
```

### Logging Setup:
- Configure `logging.basicConfig` with format: `%(asctime)s - %(name)s - %(levelname)s - %(message)s`
- Level: `INFO`

## 3.6 Write Integration Test with MockAdapter

**Reference:** Grand Design §19.2

File: `tests/test_integration.py`

### Class: `MockAdapter(IMarketplaceAdapter)`

Predictable mock implementation to validate the full core pipeline without any real marketplace:
- `get_platform_name()` → `"mock"`
- `resolve_identifiers(raw)` → `PlatformIdentifiers(offer_id="1", product_id="1", platform="mock")`
- `get_my_offer(oid)` → `StandardCurrentOffer(offer_id="1", price=10.0, status="active", offer_type="key")`
- `get_competitors(pid, **kw)` → `CompetitionResult` with one offer: `seller_name="rival", price=9.5, is_eligible=True`
- `update_price(oid, price)` → `True`

### Test Cases:

- `test_full_pipeline_mode_1` — Mode 1 with competition → status=1, final_price ≤ 9.5
- `test_full_pipeline_mode_0` — Mode 0 → target = min_price
- `test_full_pipeline_mode_2_hold` — Mode 2 when already cheaper → status=2
- `test_full_pipeline_no_min_price` — No min price configured → status=0
- `test_detect_platform_from_url` — URL detection works for known domains
- `test_detect_platform_single_adapter` — Falls back to single registered adapter
- `test_no_adapter_registered` — Returns error log when no adapter matches

---

## Verification Checklist

After completing Phase 3, verify:

- [ ] `from interfaces.marketplace_adapter import IMarketplaceAdapter` imports cleanly
- [ ] `from clients.base_rest_client import BaseRestAPIClient` imports cleanly
- [ ] `from auth.base_auth import IAuthHandler` imports cleanly
- [ ] `from core.orchestrator import Orchestrator` imports cleanly
- [ ] `python main.py` starts and runs (processes 0 payloads since no adapter matches, but no crashes)
- [ ] `pytest tests/test_integration.py` — all tests pass
- [ ] Full module dependency chain works: `main → orchestrator → pricing_engine → adapter_interface`
- [ ] No core module imports anything from `adapters/`
- [ ] Ctrl+C triggers graceful shutdown cleanly

---

## Files Created in This Phase

| File | Purpose |
|------|---------|
| `interfaces/marketplace_adapter.py` | `IMarketplaceAdapter` abstract base class |
| `clients/base_rest_client.py` | Async REST client with retry logic |
| `auth/base_auth.py` | `IAuthHandler` abstract base class |
| `core/orchestrator.py` | Main loop, batching, concurrency, platform detection |
| `main.py` | Application entry point (no adapters registered yet) |
| `tests/test_integration.py` | Integration test with MockAdapter |

