# Phase 4: Hardening & Documentation

> **Goal:** Production-readiness — comprehensive error handling, graceful shutdown, security audit, edge case testing, logging improvements, and full documentation.  
> **Estimated Time:** Day 7-8  
> **Dependencies:** Phases 1-3 must be complete. Core framework and `main.py` working with MockAdapter.

---

## 4.1 Graceful Shutdown

**Reference:** Grand Design §18.3

### Verify Signal Handling in `main.py`

Ensure the following is properly implemented:

```python
loop = asyncio.get_running_loop()
for sig in (signal.SIGTERM, signal.SIGINT):
    loop.add_signal_handler(sig, orchestrator.stop)
```

### Test Scenarios:

| Signal | Expected Behavior |
|--------|-------------------|
| `Ctrl+C` (SIGINT) | Set `_running = False`, finish current round, cleanup adapters, exit cleanly |
| `SIGTERM` | Same as SIGINT |
| `kill -9` | Ungraceful — no cleanup (acceptable) |

### Cleanup Order:
1. Orchestrator stops accepting new rounds
2. Current batch completes (all `_process_one` tasks finish)
3. Final batch of logs is written to sheet
4. All adapters' `close()` methods are called
5. Process exits with code 0

### Verify:
- [ ] No "orphaned" tasks after shutdown
- [ ] No data loss — last batch of logs is always written
- [ ] HTTP clients are properly closed (no connection leaks)

## 4.2 Comprehensive Error Handling Audit

**Reference:** Grand Design §18.2

### Error Handling Matrix — Verify Each Level:

#### Row Level (per-product errors)
- [ ] Network timeout in `resolve_identifiers()` → caught, logged to sheet note, other rows unaffected
- [ ] Invalid product URL → caught, logged, row skipped
- [ ] API returns unexpected format → Pydantic validation error caught, logged
- [ ] `update_price()` failure → logged to sheet note with "API update failed"

#### Batch Level
- [ ] `asyncio.gather` with `return_exceptions=True` — one task failure doesn't crash others
- [ ] Exception results are logged, successful results still written to sheet

#### Round Level
- [ ] Any exception in `_run_one_round()` → caught, logged as CRITICAL, sleep 30s, retry
- [ ] Google Sheets API rate limit (HttpError 429) → handled gracefully

#### Application Level
- [ ] `KeyboardInterrupt` → graceful shutdown
- [ ] `asyncio.CancelledError` → break from loop cleanly

#### API Client Level
- [ ] Network errors → retry via tenacity (6 attempts, exponential backoff)
- [ ] 5xx server errors → retry
- [ ] 4xx client errors → NO retry, fail immediately
- [ ] Token expiry → auto-refresh via auth handler

#### Sheet Client Level
- [ ] Google API `HttpError` → log and return empty data / skip write
- [ ] Invalid cell reference → log warning, skip that field
- [ ] Sheet not found → log error, return empty payloads

### Add Missing Error Handling:

Review each file and ensure try/except blocks are properly placed:

```
core/orchestrator.py     → _process_one, _run_one_round, run_forever
core/pricing_engine.py   → process (each step)
core/sheet_engine.py     → get_payloads, hydrate_payload, batch_write_logs
clients/base_rest_client.py → all request methods
```

## 4.3 Logging Audit

### Verify Logging Levels:

| Level | Usage |
|-------|-------|
| `DEBUG` | Detailed API request/response data (disabled in production) |
| `INFO` | Round start/end, batch progress, successful updates, payload counts |
| `WARNING` | Skipped rows, fallback behavior, non-critical issues |
| `ERROR` | Row-level failures, API errors, task exceptions |
| `CRITICAL` | Round-level failures, application startup errors |

### Add structured logging where missing:
- [ ] Log the total number of payloads at round start
- [ ] Log batch number and size
- [ ] Log adapter name when processing each row
- [ ] Log price changes: `{product_name}: {current} → {new} (adj={adj})`
- [ ] Log skipped rows with reason
- [ ] Log round duration

### Optional: Add timing

```python
import time

start = time.monotonic()
# ... process batch ...
duration = time.monotonic() - start
logging.info(f"Batch {batch_num} processed in {duration:.1f}s")
```

## 4.4 Security Audit

### Credentials Check:

- [ ] `settings.env` is in `.gitignore`
- [ ] `creds.json` (Google service account key) is in `.gitignore`
- [ ] `creds*.json` pattern covers all credential files
- [ ] No hardcoded secrets in source code
- [ ] No secrets logged (even at DEBUG level)
- [ ] API keys and tokens are never printed to console

### .gitignore Verification:

```
# Verify these entries exist:
settings.env
.env
creds*.json
__pycache__/
*.pyc
.pytest_cache/
venv/
.venv/
*.egg-info/
dist/
build/
```

## 4.5 Edge Case Testing

### Sheet Engine Edge Cases:
- [ ] Empty sheet → returns empty payloads list
- [ ] Sheet with only header, no data rows → returns empty list
- [ ] Header row is NOT row 1 (e.g., row 3) → correctly detected
- [ ] Row with `CHECK` ≠ "1" → skipped
- [ ] Row with missing `product_name` → Pydantic validation fails, row skipped
- [ ] External sheet reference with invalid spreadsheet ID → hydration fails gracefully
- [ ] Unbounded range `A1:A` → capped to `A1:A1000`

### Pricing Engine Edge Cases:
- [ ] Both `min_adj` and `max_adj` are `None` → no random adjustment
- [ ] `min_adj > max_adj` → still works (swapped internally)
- [ ] `price_rounding = 0` → rounds to integer
- [ ] `price_rounding = None` → handled (default to 2)
- [ ] `competitor_price = None` and `max_price = None` → skip
- [ ] `current_price = 0.0` → min price protection kicks in
- [ ] All competitors blacklisted → no competition, target = max

### Orchestrator Edge Cases:
- [ ] `product_id` is `None` → error logged, row skipped
- [ ] `product_id` is a number (not URL) with single adapter → works
- [ ] `product_id` is a number with multiple adapters → error
- [ ] `relax` field is non-numeric string → ignored (no crash)
- [ ] `workers = 1` → sequential processing
- [ ] `workers > len(payloads)` → one batch, no issue
- [ ] No adapters registered → all rows logged with "No adapter" error

## 4.6 Rate Limit Protection

### Verify rate limiting:
- [ ] Google Sheets: Semaphore(1) serializes all sheet reads
- [ ] Between rounds: `sleep(SLEEP_TIME)` configurable
- [ ] Per-row relax: `payload.relax` respected

### Consider adding:
- [ ] Global rate limiter for marketplace APIs (if needed)
- [ ] Exponential backoff on Google Sheets 429 errors
- [ ] Circuit breaker pattern for repeated API failures

## 4.7 Write Edge Case Smoke Tests

File: `tests/test_edge_cases.py`

Structural smoke tests to confirm no crashes under edge conditions. (Comprehensive data-driven tests with realistic fixtures are covered in **Phase 5**.)

- `test_empty_sheet_no_crash` — empty payloads list handled
- `test_no_adapter_for_platform` — error logged, row skipped
- `test_relax_non_numeric_ignored` — bad relax value doesn't crash
- `test_payload_from_row_empty` — blank row returns None
- `test_payload_from_row_partial` — missing optional fields → defaults

## 4.8 Documentation

### Create `docs/01_ARCHITECTURE.md`
- Architecture overview from Grand Design §2
- Actual file paths and module descriptions
- Dependency diagram
- Core vs Adapter boundary explanation

### Create `docs/02_ADDING_NEW_PLATFORM.md`

Step-by-step guide based on Grand Design Appendix C:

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
□ 6. Add platform domain to detect_platform() domain_map
□ 7. Add platform-specific settings to utils/config.py and settings.env
□ 8. Test: verify core/ was NOT modified
```

Include example code snippets showing how to implement each method.

### Create `README.md`
- Project overview (1 paragraph)
- Quick start guide:
  1. Clone repo
  2. `pip install -r requirements.txt`
  3. Copy `settings.env.example` → `settings.env` and fill in credentials
  4. Place `creds.json` in project root
  5. Implement at least one adapter (see `docs/02_ADDING_NEW_PLATFORM.md`)
  6. Register adapter in `main.py`
  7. `python main.py`
- Configuration reference (link to docs)
- Adding a new platform (link to docs)

## 4.9 Final Test Suite Run

```bash
# Run all tests
pytest tests/ -v

# Run with coverage
pytest tests/ --cov=. --cov-report=term-missing

# Check for import issues
python -c "from main import main; print('OK')"
```

### Expected test results:
- [ ] `tests/test_sheet_models.py` — all pass
- [ ] `tests/test_pricing_engine.py` — all pass
- [ ] `tests/test_competition_analyzer.py` — all pass
- [ ] `tests/test_integration.py` — all pass
- [ ] `tests/test_edge_cases.py` — all pass

> **Note:** Phase 5 adds comprehensive data-driven tests with realistic fixtures. Run `pytest tests/ -v` after Phase 5 to validate the full suite.

---

## Verification Checklist

After completing Phase 4, verify:

- [ ] Graceful shutdown works on SIGINT and SIGTERM
- [ ] No unhandled exceptions in any code path
- [ ] All errors logged with appropriate severity
- [ ] No credentials in source code or git history
- [ ] `.gitignore` covers all sensitive files
- [ ] All edge cases handled without crashes
- [ ] Rate limiting protections in place
- [ ] Documentation is complete and accurate
- [ ] Full test suite passes
- [ ] Framework is ready for adapter implementation — adding a new platform requires ZERO changes to `core/`

---

## Files Created in This Phase

| File | Purpose |
|------|---------|
| `docs/01_ARCHITECTURE.md` | Architecture overview |
| `docs/02_ADDING_NEW_PLATFORM.md` | New platform integration guide |
| `README.md` | Project readme with quick start |
| `tests/test_edge_cases.py` | Edge case tests |

## Files Modified in This Phase

| File | Change |
|------|--------|
| `core/orchestrator.py` | Add missing error handling, logging improvements, timing |
| `core/pricing_engine.py` | Edge case handling |
| `core/sheet_engine.py` | Error handling for Google API errors |
| `main.py` | Verify signal handlers, add logging config |
| `.gitignore` | Verify completeness |

