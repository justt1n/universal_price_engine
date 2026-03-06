# Phase 2: Core Engine

> **Goal:** Implement all core framework components — Sheet Engine, Competition Analyzer, Log Formatter, and Pricing Engine.  
> **Estimated Time:** Day 3-4  
> **Dependencies:** Phase 1 (all models, config, and utils must be complete)

---

## 2.1 Implement `clients/google_sheets_client.py`

**Reference:** Grand Design §7.1

A thin wrapper around Google Sheets API v4 using a Service Account.

### Class: `GoogleSheetsClient`

**Constructor:**
- Takes `key_path: str` (path to service account JSON)
- Creates credentials via `service_account.Credentials.from_service_account_file()`
- Scopes: `['https://www.googleapis.com/auth/spreadsheets']`
- Builds the `sheets` service via `build('sheets', 'v4', credentials=creds)`

**Methods:**

| Method | Signature | Description |
|--------|-----------|-------------|
| `get_data` | `(spreadsheet_id, range_name) -> List[List[str]]` | Read all rows from a sheet tab |
| `batch_get_data` | `(spreadsheet_id, ranges) -> Dict[str, Any]` | Fetch multiple cell ranges in one call. Uses `UNFORMATTED_VALUE`. Normalizes range keys (strip quotes from sheet names). |
| `batch_update` | `(spreadsheet_id, data)` | Write multiple cell values. `data` = list of `{'range': 'Sheet!A1', 'values': [['val']]}`. Uses `USER_ENTERED`. |

### Key Details:
- `batch_get_data` must normalize range keys: `'Sheet Name'!A1` and `Sheet Name!A1` should map to the same key
- `batch_get_data` uses `valueRenderOption='UNFORMATTED_VALUE'` to get raw numbers

## 2.2 Implement `core/sheet_engine.py`

**Reference:** Grand Design §7.2

### Class: `SheetEngine`

**Constructor:** Takes `GoogleSheetsClient` and `Settings`

### Method: `get_payloads() -> List[Payload]`

Algorithm:
1. Fetch ALL rows from the sheet tab via `client.get_data()`
2. Find header row using `_find_header_row()` — scan top-down for the first row containing ALL `HEADER_KEY_COLUMNS` strings
3. Data starts at `header_index + 1`
4. Parse each data row with `Payload.from_row(row_data, row_index)` where `row_index` is the 1-based sheet row number
5. Filter: only return rows where `payload.is_check_enabled == True`

### Method: `_find_header_row(rows) -> Optional[int]`
- Linear scan, return index of first row containing all key column names

### Method: `hydrate_payload(payload: Payload) -> Payload`

Algorithm:
1. Collect all 4 `SheetLocation` pointers: `min_price`, `max_price`, `stock`, `blacklist`
2. Group by `spreadsheet_id` to minimize API calls
3. Call `batch_get_data()` once per unique spreadsheet
4. Parse values: `float` for prices, `int` for stock, `List[str]` for blacklist
5. Set `fetched_*` fields on the payload
6. Handle unbounded ranges: cap `A1:A` → `A1:A1000`

### Method: `_cap_unbounded_range(range_str, limit=1000) -> str`
- Regex check for range ending with column letter only (no row number)
- Append limit: `A1:A` → `A1:A1000`

### Method: `_process_fetched_value(key, raw_value) -> Optional[Any]`
- `'black_list'` → flatten `List[List[str]]` into `List[str]`
- `'stock'` → `int`
- Everything else → `float`
- Handle nested list structure from Sheets API

### Method: `batch_write_logs(updates: List[tuple])`
- Takes list of `(payload, log_data)` tuples
- Calls `payload.prepare_update()` for each
- Aggregates all into a single `batch_update()` call

## 2.3 Implement `core/competition_analyzer.py`

**Reference:** Grand Design §9

### Class: `CompetitionAnalyzer`

Stateless service. Single method:

### Method: `analyze(payload, offers) -> AnalysisResult`

Algorithm:
1. Build blacklist set (case-insensitive) from `payload.fetched_black_list`
2. Filter out blacklisted sellers
3. Separate eligible (`is_eligible=True`) from ineligible
4. Find lowest-priced eligible offer → `competitor_name` + `competitive_price`
5. Identify sellers below `min_price` (for logging)
6. Sort non-blacklisted offers for log: eligible first, then by price
7. Return `AnalysisResult`

Edge cases:
- No non-blacklisted offers → return `AnalysisResult` with `None` competitor
- No eligible offers → return `None` competitive price
- Empty blacklist → no filtering

## 2.4 Implement `core/log_formatter.py`

**Reference:** Grand Design §12

### Class: `LogFormatter`

### Method: `format(mode, payload, final_price, analysis=None) -> str`

Generates structured log strings with format:
```
STATUS_PREFIX
[DD/MM HH:MM] Main message
- Targeting: SellerName (price)
- Range: [min - max]
- Below Min: seller1=price; seller2=price
- Top Sellers: seller1=price; seller2=price; ...
```

Mode → message mapping:
| Mode | Prefix | Message |
|------|--------|---------|
| `not_compare` | UPDATE | Updated (no comparison): {price} |
| `compare` | UPDATE | Updated successfully: {price} |
| `below_min` | SKIP | Calculated ({price}) below min ({min}) |
| `no_min_price` | SKIP | Min price not configured. |
| `equal` | SKIP | Current price ({price}) matches target |

### Method: `_format_analysis(payload, analysis) -> str`
- Format targeting info, price range, sellers below min, top sellers
- Limit top sellers to 4, below-min sellers to 3
- Handle `None`/`inf` competitive prices gracefully

## 2.5 Implement `core/pricing_engine.py`

**Reference:** Grand Design §8

### Class: `PricingEngine`

**Constructor:** Takes `CompetitionAnalyzer` and `LogFormatter`

### Method: `async process(payload, adapter) -> ProcessingResult`

Full pipeline:
1. **Resolve IDs** via `adapter.resolve_identifiers()` → set `payload.offer_id`, `payload.real_product_id`
2. **Get current offer** via `adapter.get_my_offer()` → set `payload.current_price`
3. **Mode 0**: No compare → `_handle_mode_0()`
4. **Modes 1-2**: Fetch competitors → analyze → calculate price → apply min protection → mode decision

### Method: `_calc_final_price(payload, competitor_price) -> float`

Formula (4 steps):
1. **Raw target**: use competitor_price, fallback to max_price
2. **Random undercut**: if both min_adj and max_adj set, subtract `random.uniform(min, max)`
3. **Clamp**: to `[fetched_min_price, fetched_max_price]`
4. **Round up**: `round_up_to_n_decimals(price, rounding)`

### Method: `_handle_mode_0(payload, current_offer) -> ProcessingResult`
- Target = `min_price` (rounded up)
- No random adjustment
- If `min_price` not set → status=0

### Method: `_handle_mode_1(payload, target, comp_name, analysis, current_offer) -> ProcessingResult`
- Always follow: update to target regardless of direction
- Check significance first → if not significant → status=2

### Method: `_handle_mode_2(payload, target, comp_name, analysis, current_offer) -> ProcessingResult`
- Smart follow: only decrease, never increase
- If `current_price < target` (and significant) → HOLD (status=2)
- If not significant → HOLD (status=2)
- Otherwise → UPDATE (status=1)

### Method: `_is_significant(price1, price2, payload) -> bool`

**Reference:** Grand Design §8.4

```
step = 1 / 10^rounding
noise = |max_adj - min_adj| (if both set, else 0)
threshold = max(noise + step * 0.5, step * 1.5)
significant = |price1 - price2| > threshold
```

### Min Price Protection (in `process()` method):
- If `min_price` not configured → SKIP (status=0)
- If `current_price < min_price` → force target = min_price
- If `target < min_price` → SKIP (status=0)

## 2.6 Write Unit Tests for Pricing Engine

File: `tests/test_pricing_engine.py`

Test cases:
- `test_calc_no_competitor_uses_max` — no competitor → target = max_price
- `test_undercut_with_adjustment` — random adjustment subtracted
- `test_clamp_to_min` — price clamped to min_price
- `test_clamp_to_max` — price clamped to max_price  
- `test_round_up` — prices rounded UP (ceil), not standard rounding
- `test_mode_0_uses_min_price` — Mode 0 ignores competitors
- `test_mode_2_holds_when_already_lower` — Mode 2 does not increase
- `test_significance_check_noise` — noise within threshold → not significant
- `test_significance_check_real_change` — real price diff → significant
- `test_min_price_protection_force_update` — current < min → force
- `test_no_min_price_skips` — no min configured → skip

## 2.7 Write Unit Tests for Competition Analyzer

File: `tests/test_competition_analyzer.py`

Test cases:
- `test_blacklist_filters_sellers` — blacklisted sellers removed
- `test_blacklist_case_insensitive` — "seller" and "SELLER" both filtered
- `test_empty_offers_returns_none` — no offers → None competitor
- `test_all_ineligible_returns_no_target` — all ineligible → None competitive_price
- `test_finds_lowest_eligible` — correctly identifies cheapest eligible
- `test_sellers_below_min_identified` — alerts for sellers under floor
- `test_no_blacklist_no_filtering` — empty blacklist → all sellers kept

---

## Verification Checklist

After completing Phase 2, verify:

- [ ] `from clients.google_sheets_client import GoogleSheetsClient` imports cleanly
- [ ] `from core.sheet_engine import SheetEngine` imports cleanly
- [ ] `from core.competition_analyzer import CompetitionAnalyzer` imports cleanly
- [ ] `from core.log_formatter import LogFormatter` imports cleanly
- [ ] `from core.pricing_engine import PricingEngine` imports cleanly
- [ ] `pytest tests/test_pricing_engine.py` — all tests pass
- [ ] `pytest tests/test_competition_analyzer.py` — all tests pass
- [ ] No circular imports between core modules

---

## Files Created in This Phase

| File | Purpose |
|------|---------|
| `clients/google_sheets_client.py` | Google Sheets API wrapper |
| `core/sheet_engine.py` | Sheet read, hydrate, batch-write |
| `core/competition_analyzer.py` | Blacklist filter, lowest competitor finder |
| `core/log_formatter.py` | Human-readable log string builder |
| `core/pricing_engine.py` | Price formula, compare modes, significance check |
| `tests/test_pricing_engine.py` | Pricing engine unit tests |
| `tests/test_competition_analyzer.py` | Competition analyzer unit tests |

