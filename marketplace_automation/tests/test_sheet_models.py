import pytest
from models.sheet_models import _col_letter_to_index, Payload, BaseGSheetModel


class TestColLetterToIndex:
    def test_single_letters(self):
        assert _col_letter_to_index("A") == 0
        assert _col_letter_to_index("B") == 1
        assert _col_letter_to_index("Z") == 25

    def test_double_letters(self):
        assert _col_letter_to_index("AA") == 26
        assert _col_letter_to_index("AB") == 27
        assert _col_letter_to_index("AZ") == 51

    def test_case_insensitive(self):
        assert _col_letter_to_index("a") == 0
        assert _col_letter_to_index("aa") == 26


class TestPayloadFromRow:
    def _make_row(self, **overrides):
        """Build a 28-column row with defaults, applying overrides by column letter."""
        col_map = {
            "A": 0, "B": 1, "C": 2, "D": 3, "E": 4, "F": 5,
            "G": 6, "H": 7, "I": 8, "J": 9, "K": 10, "L": 11,
            "M": 12, "N": 13, "O": 14, "P": 15, "Q": 16,
            "R": 17, "S": 18, "T": 19, "U": 20, "V": 21,
            "W": 22, "X": 23, "Y": 24, "Z": 25, "AA": 26, "AB": 27,
        }
        row = [""] * 28
        # Defaults: CHECK=1, product_name=TestProduct
        row[1] = "1"
        row[2] = "TestProduct"
        for letter, value in overrides.items():
            row[col_map[letter]] = value
        return row

    def test_from_row_parses_correct_columns(self):
        row = self._make_row(
            C="Game Key Pro",
            G="https://example.com/12345",
            H="1",
            L="0.01",
            M="0.05",
            N="2",
        )
        payload = Payload.from_row(row, row_index=5)
        assert payload is not None
        assert payload.product_name == "Game Key Pro"
        assert payload.product_id == "https://example.com/12345"
        assert payload.is_compare_enabled_str == "1"
        assert payload.min_price_adjustment == 0.01
        assert payload.max_price_adjustment == 0.05
        assert payload.price_rounding == 2
        assert payload.row_index == 5

    def test_from_row_empty_string_is_none(self):
        row = self._make_row(G="", H="", L="")
        payload = Payload.from_row(row, row_index=3)
        assert payload is not None
        assert payload.product_id is None
        assert payload.is_compare_enabled_str is None
        assert payload.min_price_adjustment is None

    def test_from_row_blank_row_returns_none(self):
        row = [""] * 28
        payload = Payload.from_row(row, row_index=10)
        assert payload is None

    def test_from_row_missing_required_field(self):
        """product_name (C) is required — blank should fail validation."""
        row = [""] * 28
        row[1] = "1"  # CHECK enabled but no product_name
        payload = Payload.from_row(row, row_index=10)
        assert payload is None  # Validation error → None

    def test_from_row_external_sheet_refs(self):
        row = self._make_row(
            O="spreadsheet_id_1",
            P="Prices",
            Q="B5",
            R="spreadsheet_id_2",
            S="MaxPrices",
            T="C5",
        )
        payload = Payload.from_row(row, row_index=4)
        assert payload is not None
        assert payload.min_price_location.sheet_id == "spreadsheet_id_1"
        assert payload.min_price_location.sheet_name == "Prices"
        assert payload.min_price_location.cell == "B5"
        assert payload.max_price_location.sheet_id == "spreadsheet_id_2"
        assert payload.max_price_location.sheet_name == "MaxPrices"
        assert payload.max_price_location.cell == "C5"


class TestPayloadPrepareUpdate:
    def test_prepare_update_generates_correct_ranges(self):
        row = [""] * 28
        row[1] = "1"
        row[2] = "TestProduct"
        payload = Payload.from_row(row, row_index=15)
        assert payload is not None

        updates = payload.prepare_update("MySheet", {
            "note": "Updated price",
            "last_update": "2026-02-28 10:30:00",
        })
        assert len(updates) == 2

        ranges = {u['range'] for u in updates}
        assert "MySheet!E15" in ranges  # note → col E
        assert "MySheet!F15" in ranges  # last_update → col F

        for u in updates:
            if u['range'] == "MySheet!E15":
                assert u['values'] == [["Updated price"]]
            if u['range'] == "MySheet!F15":
                assert u['values'] == [["2026-02-28 10:30:00"]]

    def test_prepare_update_unknown_field_skipped(self):
        row = [""] * 28
        row[1] = "1"
        row[2] = "TestProduct"
        payload = Payload.from_row(row, row_index=5)
        updates = payload.prepare_update("Sheet", {"nonexistent_field": "value"})
        assert updates == []


class TestPayloadProperties:
    def _make_payload(self, check="1", compare=None, min_price_str=None):
        row = [""] * 28
        row[1] = check
        row[2] = "TestProduct"
        if compare is not None:
            row[7] = compare
        if min_price_str is not None:
            row[27] = min_price_str
        return Payload.from_row(row, row_index=5)

    def test_is_check_enabled_true(self):
        p = self._make_payload(check="1")
        assert p.is_check_enabled is True

    def test_is_check_enabled_false(self):
        p = self._make_payload(check="0")
        assert p.is_check_enabled is False

    def test_is_check_enabled_none(self):
        p = self._make_payload(check="")
        # Empty string → None, which is not "1"
        assert p is not None
        assert p.is_check_enabled is False

    def test_compare_mode_0(self):
        p = self._make_payload(compare="0")
        assert p.compare_mode == 0

    def test_compare_mode_1(self):
        p = self._make_payload(compare="1")
        assert p.compare_mode == 1

    def test_compare_mode_2(self):
        p = self._make_payload(compare="2")
        assert p.compare_mode == 2

    def test_compare_mode_none(self):
        p = self._make_payload(compare=None)
        assert p.compare_mode == 0

    def test_get_min_price_value(self):
        p = self._make_payload(min_price_str="8.50")
        assert p.get_min_price_value() == 8.50

    def test_get_min_price_value_with_comma(self):
        p = self._make_payload(min_price_str="1,250.00")
        assert p.get_min_price_value() == 1250.00

    def test_get_min_price_value_none(self):
        p = self._make_payload(min_price_str=None)
        assert p.get_min_price_value() is None

    def test_get_min_price_value_invalid(self):
        p = self._make_payload(min_price_str="not_a_number")
        assert p.get_min_price_value() is None

