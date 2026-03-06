# Phase 5: End-to-End Testing with Realistic Data

> **Goal:** Validate the entire framework end-to-end using realistic test data that matches every interface contract — sheet rows, payloads, hydrated values, competitor offers, and processing results. No real API calls; all external dependencies are mocked with data that mirrors real-world structure.  
> **Estimated Time:** Day 9-10  
> **Dependencies:** Phases 1-4 must be complete. All core modules, orchestrator, and MockAdapter working.

---

## 5.1 Test Data Fixtures — `tests/conftest.py`

Extend `conftest.py` with reusable fixtures that produce data matching every model contract.

### 5.1.1 Raw Sheet Rows (matches Google Sheet column layout A–AB)

Build raw row data exactly as the Google Sheets API returns it — a `List[str]` with 28 columns positionally mapped to the Payload model.

```python
# Column mapping reminder:
# A=is_2lai  B=CHECK  C=product_name  D=parameters  E=note  F=last_update
# G=product_id  H=compare_mode  I=product_compare  J=include_keyword
# K=filter_options  L=min_adj  M=max_adj  N=rounding
# O=idsheet_min  P=sheet_min  Q=cell_min
# R=idsheet_max  S=sheet_max  T=cell_max
# U=idsheet_stock  V=sheet_stock  W=cell_stock
# X=idsheet_blacklist  Y=sheet_blacklist  Z=cell_blacklist
# AA=relax  AB=min_price

HEADER_ROW = [
    "2LAI", "CHECK", "Product_name", "Product_pack", "Note", "Last_update",
    "Product_ID", "Compare", "Product_compare", "Include_keyword",
    "Filter_options", "Min_adj", "Max_adj", "Rounding",
    "IDSheet_min", "Sheet_min", "Cell_min",
    "IDSheet_max", "Sheet_max", "Cell_max",
    "IDSheet_stock", "Sheet_stock", "Cell_stock",
    "IDSheet_blacklist", "Sheet_blacklist", "Cell_blacklist",
    "Relax", "Min_price"
]
```

Provide these fixture rows:

| Fixture Name | Description | Key Fields |
|---|---|---|
| `row_mode1_full` | Mode 1 (always follow), all fields populated | CHECK=1, compare=1, min_adj=0.01, max_adj=0.05, rounding=2, external min/max refs, blacklist ref |
| `row_mode0_inline_min` | Mode 0 (no compare), inline min_price in col AB | CHECK=1, compare=0, min_price=8.50 |
| `row_mode2_smart` | Mode 2 (smart follow), with adjustments | CHECK=1, compare=2, min_adj=0.02, max_adj=0.04 |
| `row_disabled` | Row with CHECK=0 — should be skipped | CHECK=0 |
| `row_empty` | Completely empty row — should return None | All cells empty |
| `row_missing_name` | Missing required product_name — should fail validation | CHECK=1, product_name="" |
| `row_no_min_price` | No min price anywhere (no external ref, no inline) | CHECK=1, compare=1, all min price fields empty |
| `row_no_adjustments` | No random adjustment configured | CHECK=1, compare=1, min_adj="", max_adj="" |
| `row_with_relax` | Has relax=3 seconds | CHECK=1, relax=3 |
| `row_bad_relax` | Has non-numeric relax value | CHECK=1, relax="abc" |

### 5.1.2 Complete Sheet Data (header + data rows)

```python
@pytest.fixture
def full_sheet_data():
    """
    Simulates what GoogleSheetsClient.get_data() returns.
    Includes 2 junk rows above the header (to test header auto-detection),
    the header row, then multiple data rows.
    """
    return [
        ["NOTES ABOVE THE TABLE", "", "", ""],              # Row 1 (junk)
        ["Last edited: 2026-02-28", "", "", ""],            # Row 2 (junk)
        HEADER_ROW,                                          # Row 3 (header)
        row_mode1_full,                                      # Row 4 (data)
        row_mode0_inline_min,                                # Row 5 (data)
        row_disabled,                                        # Row 6 (skipped)
        row_mode2_smart,                                     # Row 7 (data)
        row_empty,                                           # Row 8 (skipped)
        row_no_min_price,                                    # Row 9 (data — will fail at pricing)
    ]
```

### 5.1.3 Hydration Responses (external sheet cell values)

Simulate what `GoogleSheetsClient.batch_get_data()` returns for external sheet references:

```python
@pytest.fixture
def hydration_responses():
    """
    Maps range strings to raw values as returned by the Sheets API.
    Used to mock batch_get_data().
    """
    return {
        # Min price from external sheet
        "'Prices'!B5": [[12.50]],
        # Max price from external sheet
        "'Prices'!C5": [[18.00]],
        # Stock count
        "'Inventory'!D5": [[42]],
        # Blacklist — column range with multiple sellers
        "'Blacklist'!A1:A1000": [
            ["CheapKeys"],
            ["ShadySeller"],
            ["BotStore99"],
        ],
    }
```

### 5.1.4 Competitor Offer Sets

Create multiple competitor scenarios as `List[StandardCompetitorOffer]`:

```python
@pytest.fixture
def competitors_normal():
    """5 competitors, mix of eligible and ineligible, one blacklisted."""
    return [
        StandardCompetitorOffer(seller_name="AlphaKeys", price=14.20, is_eligible=True),
        StandardCompetitorOffer(seller_name="BetaGames", price=14.80, is_eligible=True),
        StandardCompetitorOffer(seller_name="CheapKeys", price=11.00, is_eligible=True),  # blacklisted
        StandardCompetitorOffer(seller_name="DeltaShop", price=19.50, is_eligible=False, note="Base > Max"),
        StandardCompetitorOffer(seller_name="EpsilonStore", price=10.00, is_eligible=False, note="Base < Min"),
    ]

@pytest.fixture
def competitors_all_blacklisted():
    """All competitors are on the blacklist."""
    return [
        StandardCompetitorOffer(seller_name="CheapKeys", price=13.00, is_eligible=True),
        StandardCompetitorOffer(seller_name="ShadySeller", price=14.00, is_eligible=True),
    ]

@pytest.fixture
def competitors_empty():
    """No competitors at all."""
    return []

@pytest.fixture
def competitors_all_ineligible():
    """All competitors are out of price range."""
    return [
        StandardCompetitorOffer(seller_name="HighSeller", price=25.00, is_eligible=False, note="Base > Max"),
        StandardCompetitorOffer(seller_name="LowSeller", price=5.00, is_eligible=False, note="Base < Min"),
    ]

@pytest.fixture
def competitors_single_rival():
    """One competitor just above min price."""
    return [
        StandardCompetitorOffer(seller_name="OnlyRival", price=13.50, is_eligible=True),
    ]
```

### 5.1.5 MockAdapter Variants

```python
class ConfigurableMockAdapter(IMarketplaceAdapter):
    """
    Mock adapter with configurable return values.
    Allows tests to set up any scenario without real API calls.
    """
    def __init__(
        self,
        platform: str = "mock",
        my_price: float = 15.00,
        my_status: str = "active",
        competitors: List[StandardCompetitorOffer] = None,
        update_succeeds: bool = True,
        resolve_fails: bool = False,
        offer_fails: bool = False,
    ):
        self.platform = platform
        self.my_price = my_price
        self.my_status = my_status
        self.competitors = competitors or []
        self.update_succeeds = update_succeeds
        self.resolve_fails = resolve_fails
        self.offer_fails = offer_fails
        self.updated_prices = []  # Track all update_price calls

    def get_platform_name(self) -> str:
        return self.platform

    async def resolve_identifiers(self, raw_product_id: str) -> PlatformIdentifiers:
        if self.resolve_fails:
            raise ValueError(f"Cannot resolve: {raw_product_id}")
        return PlatformIdentifiers(offer_id="offer_001", product_id="prod_001", platform=self.platform)

    async def get_my_offer(self, offer_id: str) -> Optional[StandardCurrentOffer]:
        if self.offer_fails:
            return None
        return StandardCurrentOffer(
            offer_id=offer_id, price=self.my_price,
            status=self.my_status, offer_type="key"
        )

    async def get_competitors(self, product_id, min_price=None, max_price=None) -> CompetitionResult:
        return CompetitionResult(offers=self.competitors)

    async def update_price(self, offer_id: str, new_price: float) -> bool:
        self.updated_prices.append({"offer_id": offer_id, "price": new_price})
        return self.update_succeeds

    async def close(self):
        pass
```

### 5.1.6 Payload Factory Helper

```python
def make_payload(
    product_name: str = "Test Game Key",
    product_id: str = "https://mock.com/product/12345",
    compare_mode: str = "1",
    min_adj: float = None,
    max_adj: float = None,
    rounding: int = 2,
    fetched_min: float = None,
    fetched_max: float = None,
    fetched_stock: int = 999,
    fetched_blacklist: List[str] = None,
    inline_min_price: str = None,
    relax: str = None,
    row_index: int = 5,
) -> Payload:
    """Build a Payload with sensible defaults, pre-hydrated."""
    # ... construct via Payload.model_validate() with all fields mapped ...
```

---

## 5.2 Sheet Engine Tests — `tests/test_sheet_engine.py`

Test the full sheet read → parse → hydrate → write-back cycle with mocked Google Sheets client.

### 5.2.1 Mock GoogleSheetsClient

```python
class MockGoogleSheetsClient:
    """Simulates GoogleSheetsClient with pre-loaded data."""
    def __init__(self, sheet_data, batch_data=None):
        self.sheet_data = sheet_data    # for get_data()
        self.batch_data = batch_data    # for batch_get_data()
        self.written_updates = []       # capture batch_update calls

    def get_data(self, spreadsheet_id, range_name):
        return self.sheet_data

    def batch_get_data(self, spreadsheet_id, ranges):
        return self.batch_data or {}

    def batch_update(self, spreadsheet_id, data):
        self.written_updates.extend(data)
```

### 5.2.2 Test Cases

| Test | Description | Assertions |
|------|-------------|------------|
| `test_get_payloads_header_on_row3` | Header is row 3 (2 junk rows above) | Header detected, data starts row 4, `row_index` values correct |
| `test_get_payloads_filters_disabled` | Rows with CHECK≠"1" excluded | Only enabled rows returned |
| `test_get_payloads_skips_empty_rows` | Empty rows produce None, are excluded | Count matches expected |
| `test_get_payloads_empty_sheet` | Sheet has no rows | Returns `[]` |
| `test_get_payloads_no_header_found` | Header keywords not present | Returns `[]`, logs error |
| `test_hydrate_min_max_price` | External min/max refs resolve correctly | `fetched_min_price=12.50`, `fetched_max_price=18.00` |
| `test_hydrate_stock` | External stock ref resolves correctly | `fetched_stock=42` |
| `test_hydrate_blacklist` | External blacklist column range resolves | `fetched_black_list=["CheapKeys", "ShadySeller", "BotStore99"]` |
| `test_hydrate_missing_refs` | Missing sheet references → fields stay None | `fetched_min_price is None` |
| `test_hydrate_caps_unbounded_range` | `A1:A` becomes `A1:A1000` | Capped range passed to API |
| `test_batch_write_logs` | Write note + timestamp back to sheet | `batch_update` called with correct ranges (e.g., `Sheet!E5`, `Sheet!F5`) |
| `test_batch_write_logs_empty` | No updates → no API call | `batch_update` not called |

---

## 5.3 Competition Analyzer Tests — `tests/test_competition_analyzer_e2e.py`

Test with realistic data sets including blacklist interaction.

| Test | Input | Expected |
|------|-------|----------|
| `test_normal_with_blacklist` | `competitors_normal` + blacklist `["CheapKeys"]` | Target: AlphaKeys @ 14.20 (CheapKeys removed) |
| `test_all_blacklisted` | `competitors_all_blacklisted` + blacklist `["CheapKeys","ShadySeller"]` | `competitor_name=None`, `competitive_price=None` |
| `test_no_competitors` | `competitors_empty` | `competitor_name=None` |
| `test_all_ineligible` | `competitors_all_ineligible` | `competitive_price=None` (no eligible offers) |
| `test_single_rival` | `competitors_single_rival` + no blacklist | Target: OnlyRival @ 13.50 |
| `test_sellers_below_min_detected` | `competitors_normal` + min=12.00 | `sellers_below_min` contains CheapKeys(11.00) and EpsilonStore(10.00) |
| `test_top_sellers_sorted` | `competitors_normal` | `top_sellers_for_log` sorted by eligible-first then price |

---

## 5.4 Pricing Engine End-to-End — `tests/test_pricing_engine_e2e.py`

Full `process()` pipeline tests using `ConfigurableMockAdapter` with realistic data.

### Scenario Table

Each test builds a `Payload` with specific hydrated values and a `ConfigurableMockAdapter` with specific competitor data, then calls `pricing_engine.process()`.

| Test | Mode | My Price | Competitors | Min | Max | Adj | Expected Status | Expected Behavior |
|------|------|----------|-------------|-----|-----|-----|-----------------|-------------------|
| `test_mode1_undercut_competitor` | 1 | 15.00 | AlphaKeys@14.20 | 12.50 | 18.00 | 0.01–0.05 | 1 (update) | final_price ∈ [12.50, 14.19] |
| `test_mode1_no_competitors_use_max` | 1 | 15.00 | (none) | 12.50 | 18.00 | 0.01–0.05 | 1 (update) | final_price ≈ 18.00 (max) |
| `test_mode1_competitor_below_min` | 1 | 15.00 | LowSeller@10.00 (ineligible) | 12.50 | 18.00 | 0.01–0.05 | varies | target clamped to min or uses max |
| `test_mode1_price_already_matches` | 1 | 14.18 | AlphaKeys@14.20 | 12.50 | 18.00 | 0.01–0.05 | 2 (no-change) | Within noise threshold |
| `test_mode0_inline_min` | 0 | 15.00 | (ignored) | — | — | — | 1 (update) | final_price = 8.50 (inline min) |
| `test_mode0_no_min_price` | 0 | 15.00 | (ignored) | None | None | — | 0 (skip) | "No min price set" |
| `test_mode2_already_cheaper` | 2 | 13.00 | AlphaKeys@14.20 | 12.50 | 18.00 | 0.01–0.05 | 2 (no-change) | Hold — already below target |
| `test_mode2_needs_decrease` | 2 | 16.00 | AlphaKeys@14.20 | 12.50 | 18.00 | 0.01–0.05 | 1 (update) | Decrease to undercut |
| `test_mode2_within_noise` | 2 | 14.17 | AlphaKeys@14.20 | 12.50 | 18.00 | 0.01–0.05 | 2 (no-change) | Noise threshold → hold |
| `test_min_price_protection_rescue` | 1 | 10.00 | AlphaKeys@14.20 | 12.50 | 18.00 | 0.01–0.05 | 1 (update) | Forced to 12.50 (rescue) |
| `test_clamp_to_min_floor` | 1 | 15.00 | AlphaKeys@12.80 | 12.50 | 18.00 | 0.50–0.50 | 1 (update) | 12.80 - 0.50 = 12.30 → clamped to 12.50 |
| `test_clamp_to_max_ceiling` | 1 | 15.00 | (none) | 12.50 | 18.00 | 0.00–0.00 | varies | Target = 18.00 (max) |
| `test_round_up_behavior` | 1 | 15.00 | AlphaKeys@14.236 | 12.50 | 18.00 | 0.00–0.00 | 1 (update) | rounding=2 → 14.24 (ceil, not round) |
| `test_zero_rounding` | 1 | 15.00 | AlphaKeys@14.70 | 10.00 | 20.00 | 0.01–0.01 | 1 (update) | rounding=0 → 15 (integer) |
| `test_no_adjustment_range` | 1 | 15.00 | AlphaKeys@14.20 | 12.50 | 18.00 | None | 1 (update) | No random subtract, final = 14.20 |
| `test_resolve_fails` | 1 | — | — | 12.50 | 18.00 | — | 0 (error) | "Error resolving IDs" in log |
| `test_offer_not_found` | 1 | — | — | 12.50 | 18.00 | — | 0 (error) | "Failed to fetch current offer" |
| `test_update_api_fails` | 1 | 15.00 | AlphaKeys@14.20 | 12.50 | 18.00 | 0.01–0.05 | 1 (update) | `update_price` returns False → logged as error |

### Key Assertions for Each Test:

```python
# Status
assert result.status == expected_status

# Price bounds (for status=1)
if result.status == 1:
    assert result.final_price is not None
    assert result.final_price.price >= payload.fetched_min_price
    assert result.final_price.price <= payload.fetched_max_price

# Log message exists
assert result.log_message is not None
assert len(result.log_message) > 0

# Offer tracking
if result.status == 1:
    assert result.offer_id is not None
```

---

## 5.5 Orchestrator End-to-End — `tests/test_orchestrator_e2e.py`

Test the orchestrator's batch processing, platform detection, and log writing with a fully mocked sheet engine.

### 5.5.1 Mock SheetEngine

```python
class MockSheetEngine:
    def __init__(self, payloads, hydration_overrides=None):
        self.payloads = payloads
        self.hydration_overrides = hydration_overrides or {}
        self.written_logs = []

    def get_payloads(self):
        return self.payloads

    def hydrate_payload(self, payload):
        overrides = self.hydration_overrides.get(payload.row_index, {})
        for k, v in overrides.items():
            setattr(payload, k, v)
        return payload

    def batch_write_logs(self, updates):
        self.written_logs.extend(updates)
```

### 5.5.2 Test Cases

| Test | Setup | Expected |
|------|-------|----------|
| `test_one_round_processes_all_enabled` | 3 enabled payloads + 1 disabled | 3 payloads processed, 3 log entries written |
| `test_batch_splitting` | 5 payloads, workers=2 | 3 batches (2+2+1), all processed |
| `test_platform_detection_url` | Payload with `product_id="https://mock.com/prod/123"` | Detects "mock" platform |
| `test_platform_detection_single_adapter` | Payload with `product_id="12345"`, one adapter registered | Falls back to the single adapter |
| `test_no_adapter_error` | Payload with unknown platform URL | Error logged to sheet note |
| `test_update_success_logged` | Processing result status=1 | "SUCCESS" in log, timestamp written |
| `test_update_failure_logged` | Adapter returns False on update_price | "API update failed" in log |
| `test_relax_respected` | Payload with relax=1 | Processing takes ≥1 second |
| `test_bad_relax_ignored` | Payload with relax="abc" | No crash, processes normally |
| `test_exception_in_process_one` | Adapter raises exception | Error caught, logged to sheet, other rows unaffected |
| `test_empty_payloads_round` | No enabled payloads | Round completes with 0 writes |

---

## 5.6 Log Formatter Tests — `tests/test_log_formatter_e2e.py`

Validate that log output is human-readable and contains all expected data.

| Test | Mode | Input | Expected in Output |
|------|------|-------|--------------------|
| `test_format_compare_update` | "compare" | price=14.15, analysis with AlphaKeys@14.20 | Contains "UPDATE", "14.150", "Targeting: AlphaKeys", "Range: [12.500 - 18.000]" |
| `test_format_not_compare` | "not_compare" | price=8.50 | Contains "UPDATE", "no comparison", "8.500" |
| `test_format_below_min` | "below_min" | price=11.00, min=12.50 | Contains "SKIP", "below min", "11.000", "12.500" |
| `test_format_no_min_price` | "no_min_price" | — | Contains "SKIP", "Min price not configured" |
| `test_format_equal` | "equal" | price=14.18 | Contains "SKIP", "matches target" |
| `test_format_with_sellers_below_min` | "compare" | analysis with sellers_below_min | Contains "Below Min:" section |
| `test_format_with_top_sellers` | "compare" | analysis with 6 sellers | Contains "Top Sellers:" with max 4 entries |
| `test_format_no_competition_fallback` | "compare" | competitive_price=None | "Targeting: Max price" |

---

## 5.7 Full Round-Trip Scenario Tests — `tests/test_scenarios.py`

End-to-end scenario tests that simulate a complete round: sheet read → hydrate → process → update → log write. Everything mocked except the core logic.

### Scenario 1: Standard Undercut (Happy Path)

```
Setup:
  - Sheet row: Game Key, CHECK=1, Mode=1, product_id=mock URL
  - Hydrated: min=12.50, max=18.00, adj=0.01–0.05, rounding=2
  - Adapter: my_price=15.00, competitor AlphaKeys@14.20
  
Expected:
  - PricingEngine calculates: 14.20 - rand(0.01,0.05) → ~14.16
  - Clamped: [12.50, 18.00] → OK
  - Rounded up: 14.16 → 14.16 (already 2 decimals)
  - Status=1 (update)
  - adapter.update_price called with price ∈ [14.15, 14.19]
  - Log written: "UPDATE\n[...] Updated successfully: 14.xxx\n- Targeting: AlphaKeys (14.200)"
```

### Scenario 2: All Competitors Blacklisted → Use Max

```
Setup:
  - Sheet row: Mode=1, blacklist=["CheapKeys","ShadySeller"]
  - Hydrated: min=12.50, max=18.00, adj=0.01–0.05
  - Adapter: my_price=15.00, competitors=[CheapKeys@13, ShadySeller@14]
  
Expected:
  - All competitors filtered by blacklist
  - No valid competitor → target = max_price = 18.00
  - Status=1 (update), final_price ≈ 17.95–17.99
```

### Scenario 3: Mode 2 Hold Position

```
Setup:
  - Sheet row: Mode=2
  - Hydrated: min=12.50, max=18.00, adj=0.01–0.05
  - Adapter: my_price=13.00, competitor AlphaKeys@14.20
  
Expected:
  - Target ≈ 14.15–14.19
  - current (13.00) < target → Hold (Mode 2 never increases)
  - Status=2 (no-change)
  - adapter.update_price NOT called
```

### Scenario 4: Min Price Protection Rescue

```
Setup:
  - Sheet row: Mode=1
  - Hydrated: min=12.50, max=18.00, adj=0.01–0.05
  - Adapter: my_price=10.00, competitor AlphaKeys@14.20
  
Expected:
  - current (10.00) < min (12.50) → force target = 12.50
  - Status=1 (update), final_price = 12.50
  - adapter.update_price called with 12.50
```

### Scenario 5: Mode 0 No Compare

```
Setup:
  - Sheet row: Mode=0, inline min_price=8.50
  - Hydrated: min=8.50 (from inline)
  - Adapter: my_price=15.00 (competitors irrelevant)
  
Expected:
  - Competitors NOT fetched
  - target = 8.50 (rounded up)
  - Status=1, final_price = 8.50
```

### Scenario 6: Adapter Error Recovery

```
Setup:
  - Sheet row: Mode=1
  - Adapter: resolve_fails=True
  
Expected:
  - Status=0 (error)
  - Log contains "Error resolving IDs"
  - No update_price call
  - Other rows in the batch still process normally
```

### Scenario 7: Multi-Row Batch with Mixed Results

```
Setup:
  - 4 payloads in one batch (workers=4):
    1. Mode=1, normal → update
    2. Mode=0, inline min → update
    3. Mode=2, already cheaper → hold
    4. Mode=1, resolve fails → error
  
Expected:
  - All 4 processed concurrently
  - 2 update_price calls (rows 1,2)
  - 0 update_price calls for rows 3,4
  - 4 log entries written to sheet
  - No crash from row 4's error
```

---

## 5.8 Math Utils Tests — `tests/test_math_utils.py`

Exhaustive `round_up_to_n_decimals` tests with realistic price values:

| Test | Input | n | Expected |
|------|-------|---|----------|
| `test_exact_value` | 12.50 | 2 | 12.50 |
| `test_round_up_3rd_decimal` | 12.341 | 2 | 12.35 |
| `test_round_up_already_round` | 12.30 | 2 | 12.30 |
| `test_round_to_integer` | 12.341 | 0 | 13.0 |
| `test_round_to_1_decimal` | 12.34 | 1 | 12.4 |
| `test_round_to_3_decimals` | 12.3411 | 3 | 12.342 |
| `test_tiny_value` | 0.001 | 2 | 0.01 |
| `test_large_value` | 999.991 | 2 | 999.10 — wait, 1000.00? No: ceil(999.991*100)/100 = ceil(99999.1)/100 = 100000/100 = 1000.00 |
| `test_negative_decimals_raises` | 12.50 | -1 | `ValueError` |
| `test_zero_value` | 0.0 | 2 | 0.0 |

---

## Verification Checklist

After completing Phase 5, verify:

- [ ] `pytest tests/ -v` — ALL tests pass (including Phases 1-4 tests)
- [ ] Every `IMarketplaceAdapter` method is exercised by test data
- [ ] Every `Payload` field (A through AB) is covered by at least one fixture row
- [ ] Every compare mode (0, 1, 2) has dedicated end-to-end scenarios
- [ ] Every `ProcessingResult.status` value (0, 1, 2) is produced by at least one test
- [ ] Error paths tested: resolve fails, offer not found, update fails, no min price, no adapter
- [ ] Edge cases tested: empty competitors, all blacklisted, all ineligible, no adjustments
- [ ] Hydration tested: min, max, stock, blacklist — including missing refs
- [ ] Log formatter output validated against expected strings
- [ ] Math utils exhaustively tested with boundary values
- [ ] No test depends on external APIs, network, or real Google Sheets

---

## Files Created in This Phase

| File | Purpose |
|------|---------|
| `tests/test_sheet_engine.py` | Sheet read/hydrate/write with mocked Sheets client |
| `tests/test_competition_analyzer_e2e.py` | Analyzer with realistic competitor data sets |
| `tests/test_pricing_engine_e2e.py` | Full `process()` pipeline with ConfigurableMockAdapter |
| `tests/test_orchestrator_e2e.py` | Orchestrator batch processing with mocked engines |
| `tests/test_log_formatter_e2e.py` | Log output validation |
| `tests/test_scenarios.py` | Complete round-trip scenario tests |
| `tests/test_math_utils.py` | Exhaustive math utility tests |

## Files Modified in This Phase

| File | Change |
|------|--------|
| `tests/conftest.py` | Add all fixtures: raw rows, sheet data, competitors, ConfigurableMockAdapter, make_payload helper |

