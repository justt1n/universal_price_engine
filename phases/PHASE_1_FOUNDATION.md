# Phase 1: Foundation

> **Goal:** Set up the project structure, configuration system, utility functions, and all data models.  
> **Estimated Time:** Day 1-2  
> **Dependencies:** None — this is the starting point.

---

## 1.1 Create Project Structure

Create the following directory tree with `__init__.py` files:

```
marketplace_automation/
├── main.py
├── settings.env
├── requirements.txt
├── .gitignore
├── core/
│   └── __init__.py
├── interfaces/
│   └── __init__.py
├── adapters/
│   └── __init__.py
├── clients/
│   └── __init__.py
├── models/
│   └── __init__.py
├── auth/
│   └── __init__.py
├── utils/
│   └── __init__.py
├── tests/
│   └── conftest.py
└── docs/
```

## 1.2 Create `requirements.txt`

```
pydantic>=2.0
pydantic-settings>=2.0
python-dotenv
httpx>=0.27
google-api-python-client
google-auth-httplib2
google-auth-oauthlib
tenacity>=8.0
pytest
pytest-asyncio
```

## 1.3 Create `.gitignore`

Must include:
- `settings.env`
- `creds*.json`
- `__pycache__/`
- `.pytest_cache/`
- `*.pyc`
- `.env`
- `venv/`

## 1.4 Create `settings.env` (Template)

```dotenv
# Google Sheets
MAIN_SHEET_ID=your_spreadsheet_id_here
MAIN_SHEET_NAME=your_sheet_tab_name
GOOGLE_KEY_PATH=creds.json

# Header detection
HEADER_KEY_COLUMNS_JSON=["CHECK", "Product_name", "Product_pack"]

# Orchestrator
WORKERS=1
SLEEP_TIME=5

# Platform-specific settings will be added here when adapters are implemented.
# Example pattern:
# PLATFORM_BASE_URL=https://...
# PLATFORM_AUTH_SECRET=your_secret_here
```

## 1.5 Implement `utils/config.py`

**Reference:** Grand Design §4 — Configuration System

- Use `pydantic-settings` `BaseSettings` with `SettingsConfigDict`
- Load from `settings.env`
- Required fields: `MAIN_SHEET_ID`, `MAIN_SHEET_NAME`, `GOOGLE_KEY_PATH`
- Property `HEADER_KEY_COLUMNS` that parses `HEADER_KEY_COLUMNS_JSON` from JSON string to `List[str]`
- Singleton `settings = Settings()` at module level
- **Note:** Platform-specific settings (e.g., API URLs, secrets) will be added later when adapters are implemented. Keep the config class extensible with `extra='ignore'`.

## 1.6 Implement `utils/math_utils.py`

**Reference:** Grand Design §8.6

- `round_up_to_n_decimals(number: float, n: int) -> float`
  - Uses `math.ceil(number * 10^n) / 10^n`
  - Raises `ValueError` if `n < 0`

## 1.7 Implement `models/standard_models.py`

**Reference:** Grand Design §6.3

Pydantic models — the universal language between core and adapters:

- `PlatformIdentifiers`: `offer_id: str`, `product_id: str`, `platform: str`
- `StandardCurrentOffer`: `offer_id: str`, `price: float`, `status: str`, `offer_type: str`, `currency: str = "EUR"`
- `StandardCompetitorOffer`: `seller_name: str`, `price: float`, `rating: int = 0`, `is_eligible: bool = True`, `note: Optional[str] = None`
- `CompetitionResult`: `offers: List[StandardCompetitorOffer]`

## 1.8 Implement `models/sheet_models.py`

**Reference:** Grand Design §6.1, §6.2

This is the most critical model file. Implement:

### `_col_letter_to_index(col_name: str) -> int`
- Converts column letters to 0-based index: `A→0`, `Z→25`, `AA→26`, `AB→27`

### `BaseGSheetModel(BaseModel)`
- `row_index: int` — 1-based sheet row number
- Class variables `_index_map` and `_col_map` (ClassVar)
- `_build_maps_if_needed()` — introspects field annotations to extract column letter metadata
- `from_row(row_data, row_index)` — parses a raw sheet row into a model instance
  - Empty strings → `None`
  - All-empty rows → return `None`
  - Validation errors → log warning, return `None`
- `prepare_update(sheet_name, updates)` — generates batch-update payloads with A1 notation

### `SheetLocation(BaseModel)`
- `sheet_id: Optional[str]`, `sheet_name: Optional[str]`, `cell: Optional[str]`

### `Payload(BaseGSheetModel)`
- All 28 sheet columns (A through AB) with `Annotated[type, "LETTER"]` metadata
- Runtime fields: `fetched_min_price`, `fetched_max_price`, `fetched_stock`, `fetched_black_list`, `offer_id`, `real_product_id`, `current_price`, `applied_adj`
- Computed fields: `min_price_location`, `max_price_location`, `stock_location`, `blacklist_location`
- Properties: `is_check_enabled`, `compare_mode`, `get_min_price_value()`

## 1.9 Implement `models/processing_models.py`

**Reference:** Grand Design §6.4

- `CompareTarget`: `name: str`, `price: float`
- `AnalysisResult`: `competitor_name`, `competitive_price`, `top_sellers_for_log`, `sellers_below_min`
- `ProcessingResult`: `status: int` (0=error, 1=update, 2=no-change), `payload`, `final_price`, `log_message`, `offer_id`, `offer_type`, `competition`

## 1.10 Write Unit Tests for Sheet Models

**Reference:** Grand Design §19.1

File: `tests/test_sheet_models.py`

Test cases:
- `test_col_letter_to_index` — A=0, Z=25, AA=26, AB=27
- `test_from_row_parses_correct_columns` — verify Payload fields map to correct positions
- `test_from_row_empty_string_is_none` — empty string cells become None
- `test_from_row_blank_row_returns_none` — all-empty row returns None
- `test_prepare_update_generates_correct_ranges` — verify A1 notation output
- `test_payload_is_check_enabled` — "1" → True, anything else → False
- `test_payload_compare_mode` — "0"→0, "1"→1, "2"→2, None→0

---

## Verification Checklist

After completing Phase 1, verify:

- [ ] `pip install -r requirements.txt` succeeds
- [ ] `from utils.config import settings` loads without error (with valid settings.env)
- [ ] `from utils.math_utils import round_up_to_n_decimals` works correctly
- [ ] `from models.standard_models import *` imports all 4 models
- [ ] `from models.sheet_models import Payload` works
- [ ] `from models.processing_models import ProcessingResult` works
- [ ] `pytest tests/test_sheet_models.py` — all tests pass
- [ ] No circular imports between any modules

---

## Files Created in This Phase

| File | Purpose |
|------|---------|
| `requirements.txt` | Python dependencies |
| `.gitignore` | Git ignore rules |
| `settings.env` | Environment config template |
| `utils/__init__.py` | Package init |
| `utils/config.py` | Settings loader |
| `utils/math_utils.py` | Math utilities |
| `models/__init__.py` | Package init |
| `models/standard_models.py` | Universal adapter ↔ core models |
| `models/sheet_models.py` | Sheet row ↔ Python model mapping |
| `models/processing_models.py` | Processing pipeline output models |
| `tests/conftest.py` | Pytest fixtures |
| `tests/test_sheet_models.py` | Unit tests for sheet models |
| All `__init__.py` files | Package markers |

