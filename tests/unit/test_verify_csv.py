from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import pandas as pd
import pytest

from receiptor import (
    VerificationResult,
    extract_receipt_summary,
    save_to_csv,
    verify_csv_against_pdf,
)


def _write_sample_csv(path: Path, rows: list[dict[str, object]]) -> None:
    df = pd.DataFrame(rows)
    save_to_csv(df, str(path))


def test_extract_receipt_summary_with_discount() -> None:
    text = (
        "Qtd. total de itens: 6\n"
        "Valor total R$: 46,60\n"
        "Descontos R$: 1,97\n"
        "Valor a pagar R$: 44,63\n"
    )

    summary = extract_receipt_summary(text)

    assert summary["total_items"] == 6
    assert summary["valor_total"] == pytest.approx(46.60)
    assert summary["valor_a_pagar"] == pytest.approx(44.63)
    assert summary["total_value"] == pytest.approx(46.60)


def test_extract_receipt_summary_falls_back_to_valor_a_pagar() -> None:
    text = (
        "Qtd. total de itens: 43\n"
        "Valor a pagar R$: 1.584,42\n"
    )

    summary = extract_receipt_summary(text)

    assert summary["total_items"] == 43
    assert summary["valor_total"] is None
    assert summary["valor_a_pagar"] == pytest.approx(1584.42)
    assert summary["total_value"] == pytest.approx(1584.42)


def test_extract_receipt_summary_missing_fields() -> None:
    summary = extract_receipt_summary("Unrelated text without totals")

    assert summary["total_items"] is None
    assert summary["total_value"] is None
    assert summary["valor_total"] is None
    assert summary["valor_a_pagar"] is None


def test_verify_csv_against_pdf_passes_exact_match(tmp_path: Path) -> None:
    csv_path = tmp_path / "items.csv"
    pdf_path = tmp_path / "receipt.pdf"
    pdf_path.write_bytes(b"%PDF-1.4")

    _write_sample_csv(
        csv_path,
        [
            {
                "item_name": "ARROZ",
                "quantity": "1",
                "unit": "UN",
                "unit_price": "19,90",
                "quantity_float": 1.0,
                "unit_price_float": 19.90,
            },
            {
                "item_name": "PAO FRANCES",
                "quantity": "0,27",
                "unit": "KG",
                "unit_price": "17,90",
                "quantity_float": 0.27,
                "unit_price_float": 17.90,
            },
        ],
    )

    pdf_text = "Qtd. total de itens: 2\nValor total R$: 24,73\n"
    with patch("receiptor.receiptor.extract_text_from_pdf", return_value=pdf_text):
        result = verify_csv_against_pdf(csv_path, pdf_path)

    assert isinstance(result, VerificationResult)
    assert result.passed is True
    assert result.item_count_match is True
    assert result.total_value_match is True
    assert result.pdf_item_count == 2
    assert result.csv_item_count == 2
    assert result.pdf_total_value == pytest.approx(24.73)
    assert result.csv_total_value == pytest.approx(24.73)
    assert result.value_difference == pytest.approx(0.0)
    assert result.errors == []


def test_verify_csv_against_pdf_detects_missing_items_and_value_mismatch(tmp_path: Path) -> None:
    csv_path = tmp_path / "items.csv"
    pdf_path = tmp_path / "receipt.pdf"
    pdf_path.write_bytes(b"%PDF-1.4")

    _write_sample_csv(
        csv_path,
        [
            {
                "item_name": "ITEM 1",
                "quantity": "1",
                "unit": "UN",
                "unit_price": "10,00",
                "quantity_float": 1.0,
                "unit_price_float": 10.0,
            }
        ],
    )

    pdf_text = "Qtd. total de itens: 43\nValor a pagar R$: 584,42\n"
    with patch("receiptor.receiptor.extract_text_from_pdf", return_value=pdf_text):
        result = verify_csv_against_pdf(csv_path, pdf_path)

    assert result.passed is False
    assert result.item_count_match is False
    assert result.total_value_match is False
    assert result.pdf_item_count == 43
    assert result.csv_item_count == 1
    assert result.value_difference == pytest.approx(-574.42)
    assert len(result.errors) == 2


def test_verify_csv_against_pdf_respects_value_tolerance(tmp_path: Path) -> None:
    csv_path = tmp_path / "items.csv"
    pdf_path = tmp_path / "receipt.pdf"
    pdf_path.write_bytes(b"%PDF-1.4")

    _write_sample_csv(
        csv_path,
        [
            {
                "item_name": "ITEM 1",
                "quantity": "1",
                "unit": "UN",
                "unit_price": "10,00",
                "quantity_float": 1.0,
                "unit_price_float": 10.0,
            }
        ],
    )

    pdf_text = "Qtd. total de itens: 1\nValor total R$: 10,01\n"
    with patch("receiptor.receiptor.extract_text_from_pdf", return_value=pdf_text):
        result_tolerant = verify_csv_against_pdf(csv_path, pdf_path, value_tolerance=0.02)
        result_strict = verify_csv_against_pdf(csv_path, pdf_path, value_tolerance=0.0)

    assert result_tolerant.passed is True
    assert result_strict.passed is False
    assert result_strict.total_value_match is False


def test_verify_csv_against_pdf_fails_when_pdf_summary_missing(tmp_path: Path) -> None:
    csv_path = tmp_path / "items.csv"
    pdf_path = tmp_path / "receipt.pdf"
    pdf_path.write_bytes(b"%PDF-1.4")

    _write_sample_csv(
        csv_path,
        [
            {
                "item_name": "ITEM 1",
                "quantity": "1",
                "unit": "UN",
                "unit_price": "10,00",
                "quantity_float": 1.0,
                "unit_price_float": 10.0,
            }
        ],
    )

    with patch("receiptor.receiptor.extract_text_from_pdf", return_value="No summary lines here"):
        result = verify_csv_against_pdf(csv_path, pdf_path)

    assert result.passed is False
    assert result.item_count_match is False
    assert result.total_value_match is False
    assert result.value_difference is None
    assert len(result.errors) == 2


def test_verify_csv_against_pdf_handles_empty_csv(tmp_path: Path) -> None:
    csv_path = tmp_path / "empty.csv"
    pdf_path = tmp_path / "receipt.pdf"
    csv_path.write_text("", encoding="utf-8-sig")
    pdf_path.write_bytes(b"%PDF-1.4")

    pdf_text = "Qtd. total de itens: 3\nValor total R$: 25,00\n"
    with patch("receiptor.receiptor.extract_text_from_pdf", return_value=pdf_text):
        result = verify_csv_against_pdf(csv_path, pdf_path)

    assert result.passed is False
    assert result.csv_item_count == 0
    assert result.csv_total_value == 0.0


def test_verify_csv_against_pdf_flags_invalid_numeric_rows(tmp_path: Path) -> None:
    csv_path = tmp_path / "invalid.csv"
    pdf_path = tmp_path / "receipt.pdf"
    pdf_path.write_bytes(b"%PDF-1.4")

    _write_sample_csv(
        csv_path,
        [
            {
                "item_name": "ITEM 1",
                "quantity": "oops",
                "unit": "UN",
                "unit_price": "10,00",
                "quantity_float": float("nan"),
                "unit_price_float": 10.0,
            }
        ],
    )

    pdf_text = "Qtd. total de itens: 1\nValor total R$: 0,00\n"
    with patch("receiptor.receiptor.extract_text_from_pdf", return_value=pdf_text):
        result = verify_csv_against_pdf(csv_path, pdf_path)

    assert result.passed is False
    assert any("invalid quantity or unit_price" in err for err in result.errors)


def test_verify_csv_against_pdf_missing_files_raise(tmp_path: Path) -> None:
    existing_csv = tmp_path / "items.csv"
    existing_csv.write_text("item_name;quantity_float;unit_price_float\n", encoding="utf-8-sig")
    missing = tmp_path / "missing"

    with pytest.raises(FileNotFoundError, match="CSV file not found"):
        verify_csv_against_pdf(missing, existing_csv)

    with pytest.raises(FileNotFoundError, match="PDF file not found"):
        verify_csv_against_pdf(existing_csv, missing)


def test_verify_csv_against_pdf_supports_raw_string_columns(tmp_path: Path) -> None:
    csv_path = tmp_path / "raw_cols.csv"
    pdf_path = tmp_path / "receipt.pdf"
    pdf_path.write_bytes(b"%PDF-1.4")

    _write_sample_csv(
        csv_path,
        [
            {"item_name": "ARROZ", "quantity": "2", "unit": "UN", "unit_price": "12,50"},
        ],
    )

    pdf_text = "Qtd. total de itens: 1\nValor total R$: 25,00\n"
    with patch("receiptor.receiptor.extract_text_from_pdf", return_value=pdf_text):
        result = verify_csv_against_pdf(csv_path, pdf_path)

    assert result.passed is True
    assert result.csv_total_value == pytest.approx(25.00)


def test_verify_csv_against_pdf_flags_missing_required_columns(tmp_path: Path) -> None:
    csv_path = tmp_path / "bad_cols.csv"
    pdf_path = tmp_path / "receipt.pdf"
    pdf_path.write_bytes(b"%PDF-1.4")

    _write_sample_csv(csv_path, [{"item_name": "ARROZ"}])

    pdf_text = "Qtd. total de itens: 1\nValor total R$: 10,00\n"
    with patch("receiptor.receiptor.extract_text_from_pdf", return_value=pdf_text):
        result = verify_csv_against_pdf(csv_path, pdf_path)

    assert result.passed is False
    assert any("CSV must contain" in err for err in result.errors)

