# Marketplace Automation Framework

Universal pricing automation framework for digital marketplace platforms. Reads product listings from a Google Sheet, compares prices against competitors, and automatically updates prices following configurable strategies.

## Features

- **Multi-platform support** — plug in any marketplace via the adapter interface
- **3 compare modes** — No Compare (Mode 0), Always Follow (Mode 1), Smart Follow (Mode 2)
- **Automatic price clamping** — min/max price protection with external sheet references
- **Random undercut** — configurable random adjustment range to avoid pattern detection
- **Blacklist filtering** — exclude specific sellers from competition analysis
- **Batch processing** — concurrent processing with configurable worker count
- **Graceful shutdown** — signal handling for clean exit

## Quick Start

1. **Clone and install:**
   ```bash
   cd marketplace_automation
   python -m venv venv
   source venv/bin/activate
   pip install -r requirements.txt
   ```

2. **Configure:**
   ```bash
   # Edit settings.env with your Google Sheet details
   # Place your Google Service Account key as creds.json
   ```

3. **Implement an adapter** (see [Adding a New Platform](docs/02_ADDING_NEW_PLATFORM.md))

4. **Register the adapter in `main.py`** and run:
   ```bash
   python main.py
   ```

## Architecture

See [docs/01_ARCHITECTURE.md](docs/01_ARCHITECTURE.md) for the full architecture overview.

## Testing

```bash
python -m pytest tests/ -v
```

## Configuration Reference

All settings are in `settings.env`:

| Setting | Required | Description |
|---------|----------|-------------|
| `MAIN_SHEET_ID` | Yes | Google Spreadsheet ID |
| `MAIN_SHEET_NAME` | Yes | Sheet tab name |
| `GOOGLE_KEY_PATH` | Yes | Path to service account JSON key |
| `HEADER_KEY_COLUMNS_JSON` | No | JSON array of column names to detect the header row |
| `WORKERS` | No | Concurrent tasks per batch (default: 1) |
| `SLEEP_TIME` | No | Seconds between rounds (default: 5) |

