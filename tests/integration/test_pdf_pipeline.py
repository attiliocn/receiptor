from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from receiptor import (
    extract_receipt_summary,
    extract_text_from_pdf,
    process_receipt,
    verify_csv_against_pdf,
)


@pytest.mark.integration
def test_extract_text_from_pdf_non_empty(fixtures_dir: Path) -> None:
    pdf_path = fixtures_dir / "pdfs" / "paraiso_baseline.pdf"

    text = extract_text_from_pdf(str(pdf_path))

    assert isinstance(text, str)
    assert text.strip() != ""


@pytest.mark.integration
def test_process_receipt_creates_output_and_columns(fixtures_dir: Path, temp_output_csv: Path) -> None:
    pdf_path = fixtures_dir / "pdfs" / "paraiso_baseline.pdf"

    df = process_receipt(str(pdf_path), str(temp_output_csv))

    assert isinstance(df, pd.DataFrame)
    assert not df.empty
    assert temp_output_csv.exists()
    assert list(df.columns) == [
        "item_name",
        "quantity",
        "unit",
        "unit_price",
        "quantity_float",
        "unit_price_float",
        "total_price_float",
        "issue_date",
        "issue_month",
        "store_name",
        "cnpj",
        "city",
        "state",
    ]
    assert (df["store_name"] == "SUPERMERCADO JARDIM PARAISO LTDA").all()
    assert (df["cnpj"] == "43.248.513/0001-29").all()
    assert (df["city"] == "ITAPIRA").all()
    assert (df["state"] == "SP").all()
    assert df["issue_date"].str.fullmatch(r"\d{4}-\d{2}-\d{2}").all()
    assert df["issue_month"].str.fullmatch(r"\d{4}-\d{2}").all()


@pytest.mark.integration
def test_process_receipt_variant_layout_regression(fixtures_dir: Path, temp_output_csv: Path) -> None:
    pdf_path = fixtures_dir / "pdfs" / "antonelli_variant.pdf"

    df = process_receipt(str(pdf_path), str(temp_output_csv))

    assert not df.empty

@pytest.mark.integration
def test_has_comma_prod_name(fixtures_dir: Path, temp_output_csv: Path) -> None:
    pdf_path = fixtures_dir / "pdfs" / "has_comma_prod_name.pdf"

    df = process_receipt(str(pdf_path), str(temp_output_csv))

    assert df['item_name'].str.contains(',').any(), "No item_name contains a comma"

    raw = temp_output_csv.read_text(encoding="utf-8-sig")
    assert raw.startswith("item_name;"), "Output CSV does not have semicolon delimiter"


@pytest.mark.integration
def test_verify_csv_against_pdf_passes_for_baseline(fixtures_dir: Path, temp_output_csv: Path) -> None:
    pdf_path = fixtures_dir / "pdfs" / "paraiso_baseline.pdf"

    process_receipt(str(pdf_path), str(temp_output_csv))
    result = verify_csv_against_pdf(temp_output_csv, pdf_path)

    assert result.passed is True
    assert result.pdf_item_count == 6
    assert result.csv_item_count == 6
    assert result.pdf_total_value == pytest.approx(46.60)
    assert result.csv_total_value == pytest.approx(46.60)
    assert result.errors == []


@pytest.mark.integration
def test_verify_csv_against_pdf_detects_incomplete_csv(fixtures_dir: Path, temp_output_csv: Path) -> None:
    pdf_path = fixtures_dir / "pdfs" / "paraiso_baseline.pdf"

    df = process_receipt(str(pdf_path), str(temp_output_csv))
    df.iloc[:-1].to_csv(temp_output_csv, index=False, encoding="utf-8-sig", sep=";")

    result = verify_csv_against_pdf(temp_output_csv, pdf_path)

    assert result.passed is False
    assert result.item_count_match is False
    assert result.total_value_match is False
    assert result.csv_item_count == result.pdf_item_count - 1


@pytest.mark.integration
def test_extract_receipt_summary_rede_krill_without_valor_total_line(fixtures_dir: Path) -> None:
    pdf_path = fixtures_dir / "pdfs" / "rede_krill.pdf"

    text = extract_text_from_pdf(str(pdf_path))
    summary = extract_receipt_summary(text)

    assert summary["total_items"] == 43
    assert summary["valor_total"] is None
    assert summary["valor_a_pagar"] == pytest.approx(584.42)
    assert summary["total_value"] == pytest.approx(584.42)


@pytest.mark.integration
def test_process_and_verify_rede_krill_receipt(fixtures_dir: Path, temp_output_csv: Path) -> None:
    pdf_path = fixtures_dir / "pdfs" / "rede_krill.pdf"

    df = process_receipt(str(pdf_path), str(temp_output_csv))
    result = verify_csv_against_pdf(temp_output_csv, pdf_path)

    assert len(df) == 43
    assert df["total_price_float"].sum() == pytest.approx(584.42)
    assert (df["issue_date"] == "2026-11-03").all()
    assert (df["issue_month"] == "2026-11").all()
    assert (df["store_name"] == "REDE KRILL SUPERMERCADOS LTDA").all()
    assert (df["cnpj"] == "21.010.503/0022-42").all()
    assert (df["city"] == "SAO SEBASTIAO").all()
    assert (df["state"] == "SP").all()
    assert result.passed is True
    assert result.pdf_item_count == 43
    assert result.csv_item_count == 43
    assert result.pdf_total_value == pytest.approx(584.42)
    assert result.csv_total_value == pytest.approx(584.42)
    assert result.errors == []



