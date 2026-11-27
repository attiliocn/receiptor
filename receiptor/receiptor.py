#!/usr/bin/env python3

"""
Simplified script to extract only essential item data from supermarket receipts.

Extracts for each item:
- Item name
- Quantity
- Unit (KG, UN, etc.)
- Unit price

Usage:
    python extract_items_simple.py input.pdf
    python extract_items_simple.py input.pdf -o output.csv
    python extract_items_simple.py input.pdf --output custom_name.csv --quiet
"""

import argparse
import contextlib
import io
import re
import sys
from dataclasses import dataclass, field
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Union
import pdfplumber
import pandas as pd
import numpy as np


# Global flag for quiet mode
QUIET_MODE = False


def print_verbose(message: str, force: bool = False):
    """
    Print message only if not in quiet mode.
    
    Args:
        message: Message to print
        force: If True, print even in quiet mode
    """
    if force or not QUIET_MODE:
        print(message)


def extract_text_from_pdf(pdf_path: str) -> str:
    """
    Extract all text content from a PDF file.
    
    Args:
        pdf_path: Path to the PDF file
        
    Returns:
        Extracted text as a single string
    """
    print_verbose(f"[INFO] Opening PDF file: {pdf_path}")
    
    text_content = ""
    with pdfplumber.open(pdf_path) as pdf:
        print_verbose(f"[INFO] PDF has {len(pdf.pages)} page(s)")
        for page_num, page in enumerate(pdf.pages, 1):
            print_verbose(f"[INFO] Extracting text from page {page_num}")
            page_text = page.extract_text()
            if page_text:
                text_content += page_text + "\n"
    
    print_verbose(f"[INFO] Total extracted text length: {len(text_content)} characters")
    return text_content


_QTDE_LINE_RE = re.compile(
    r"^\s*Qtde\.:\s*([\d,\.]+)\s+UN:\s*([A-Za-z0-9]+)\s+Vl\.\s+Unit\.:\s*([\d,\.]+)"
)
_VL_TOTAL_SUFFIX_RE = re.compile(r"\s+Vl\.\s+Total\s*$")
_CODIGO_BLOCK_RE = re.compile(r"\(Código:[^)]*\)")
_CNPJ_RE = re.compile(r"CNPJ\s*:\s*([\d./-]+)", re.IGNORECASE)
_EMISSAO_DATE_RE = re.compile(r"Emiss[aã]o\s*:\s*(\d{2})/(\d{2})/(\d{4})", re.IGNORECASE)
_PRINT_HEADER_NOISE_RE = re.compile(
    r"(?:https?://|^(?:DOCUMENTO\s+AUXILIAR|Consulta\s+Resumida|Data/Hora:))",
    re.IGNORECASE,
)


def extract_receipt_metadata(text: str) -> Dict[str, str]:
    """
    Extract receipt-level metadata from NFCe text.

    Extracts:
    - issue_date: ISO date "YYYY-MM-DD" from "Emissão: DD/MM/YYYY ..."
    - issue_month: "YYYY-MM" derived from issue_date
    - store_name: Store legal/display name from the header line(s) above "CNPJ:"
    - cnpj: Formatted CNPJ string (e.g. "21.010.503/0022-42")
    - city: City name from the comma-separated address block below "CNPJ:"
    - state: Two-letter Brazilian state code (UF) from the address block

    Missing fields default to empty strings.
    """
    metadata: Dict[str, str] = {
        "issue_date": "",
        "issue_month": "",
        "store_name": "",
        "cnpj": "",
        "city": "",
        "state": "",
    }

    lines = text.splitlines()
    header_lines: List[str] = []
    for raw_line in lines:
        if _VL_TOTAL_SUFFIX_RE.search(raw_line):
            break
        header_lines.append(raw_line.strip())

    cnpj_idx: Optional[int] = None
    for idx, line in enumerate(header_lines):
        match = _CNPJ_RE.search(line)
        if match:
            metadata["cnpj"] = match.group(1).strip()
            cnpj_idx = idx
            break

    if cnpj_idx is None:
        fallback_cnpj = _CNPJ_RE.search(text)
        if fallback_cnpj:
            metadata["cnpj"] = fallback_cnpj.group(1).strip()
    else:
        name_lines = [
            line
            for line in header_lines[:cnpj_idx]
            if line and not _PRINT_HEADER_NOISE_RE.search(line)
        ]
        if name_lines:
            metadata["store_name"] = re.sub(r"\s+", " ", " ".join(name_lines)).strip()

        address_lines = [line for line in header_lines[cnpj_idx + 1 :] if line]
        if address_lines:
            address_text = " ".join(address_lines)
            parts = [part.strip() for part in address_text.split(",") if part.strip()]
            if len(parts) >= 2 and re.fullmatch(r"[A-Za-z]{2}", parts[-1]):
                metadata["state"] = parts[-1].upper()
                metadata["city"] = re.sub(r"\s+", " ", parts[-2]).strip()

    emissao_match = _EMISSAO_DATE_RE.search(text)
    if emissao_match:
        day, month, year = emissao_match.groups()
        metadata["issue_date"] = f"{year}-{month}-{day}"
        metadata["issue_month"] = f"{year}-{month}"

    return metadata


def extract_items(text: str) -> List[Dict[str, str]]:
    """
    Extract items with only: name, quantity, unit, unit price.

    Uses the fixed SEFAZ NFCe template anchors instead of whitelisting
    product-name characters:
    - Each item block begins on a line ending with "Vl. Total"
    - Continuation lines (when long names or "(Código: ...)" wrap) are joined
    - Each item block ends on a "Qtde.: ... UN: ... Vl. Unit.: ..." line
    
    Args:
        text: Receipt text content
        
    Returns:
        List of dictionaries with item information
    """
    print_verbose("[INFO] Extracting items from receipt")
    
    items: List[Dict[str, str]] = []
    header_lines: Optional[List[str]] = None

    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue

        qtde_match = _QTDE_LINE_RE.match(line)
        if qtde_match:
            if header_lines is not None:
                header_text = " ".join(part for part in header_lines if part)
                codigo_matches = list(_CODIGO_BLOCK_RE.finditer(header_text))
                if codigo_matches:
                    raw_name = header_text[: codigo_matches[-1].start()]
                    item_name = re.sub(r"\s+", " ", raw_name).strip()
                    if item_name:
                        item = {
                            "item_name": item_name,
                            "quantity": qtde_match.group(1).strip(),
                            "unit": qtde_match.group(2).strip(),
                            "unit_price": qtde_match.group(3).strip(),
                        }
                        items.append(item)
                        print_verbose(f"[INFO] Item {len(items)}: {item['item_name'][:50]}")
            header_lines = None
            continue

        if _VL_TOTAL_SUFFIX_RE.search(line):
            header_lines = [_VL_TOTAL_SUFFIX_RE.sub("", line).strip()]
            continue

        if header_lines is not None:
            header_lines.append(line)

    print_verbose(f"[INFO] Total items extracted: {len(items)}")
    return items


def convert_to_float(value: str) -> float:
    """
    Convert Brazilian currency format string to float.
    Returns np.nan if conversion fails.
    
    Args:
        value: String in format "1.234,56" or "1234,56" or "1,07"
        
    Returns:
        Float value or np.nan if conversion fails
    """
    if not value or not isinstance(value, str):
        print(f"[WARNING] Invalid input for conversion: {value}")
        return np.nan
    
    try:
        # Remove any whitespace
        value = value.strip()
        
        # Remove dots (thousand separators) and replace comma with dot
        value_converted = value.replace('.', '').replace(',', '.')
        
        # Try to convert to float
        result = float(value_converted)
        
        print(f"[DEBUG] Converted '{value}' to {result}")
        return result
        
    except (ValueError, AttributeError) as e:
        print(f"[ERROR] Failed to convert '{value}' to float: {e}")
        return np.nan


def _compute_line_total(qty: float, price: float) -> float:
    """Compute a single item line total rounded to 2 decimal places (ROUND_HALF_UP)."""
    if pd.isna(qty) or pd.isna(price):
        return np.nan
    total = (Decimal(str(qty)) * Decimal(str(price))).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )
    return float(total)


def create_dataframe(
    items: List[Dict[str, str]],
    metadata: Optional[Dict[str, str]] = None,
) -> pd.DataFrame:
    """
    Create a pandas DataFrame from items list with proper type conversions
    and receipt-level metadata columns.
    
    Args:
        items: List of item dictionaries
        metadata: Optional receipt-level metadata dictionary (issue_date,
            issue_month, store_name, cnpj, city, state)
        
    Returns:
        DataFrame with item and receipt metadata information
    """
    print("[INFO] Creating DataFrame")
    
    if not items:
        print("[WARNING] No items to create DataFrame")
        return pd.DataFrame()
    
    df = pd.DataFrame(items)
    
    print("[INFO] Validating data types")
    
    # Ensure item_name is always string
    df['item_name'] = df['item_name'].astype(str)
    print(f"[INFO] item_name column: dtype = {df['item_name'].dtype}")
    
    # Ensure unit is always string
    df['unit'] = df['unit'].astype(str)
    print(f"[INFO] unit column: dtype = {df['unit'].dtype}")
    
    # Convert quantity from string to float with validation
    print("[INFO] Converting quantity to float")
    df['quantity_float'] = df['quantity'].apply(convert_to_float)
    successful_qty = df['quantity_float'].notna().sum()
    print(f"[INFO] Successfully converted {successful_qty}/{len(df)} quantity values")
    
    # Convert unit_price from string to float with validation
    print("[INFO] Converting unit_price to float")
    df['unit_price_float'] = df['unit_price'].apply(convert_to_float)
    successful_price = df['unit_price_float'].notna().sum()
    print(f"[INFO] Successfully converted {successful_price}/{len(df)} unit_price values")

    # Compute per-line total price (commercial half-up rounding to 2 decimals)
    df['total_price_float'] = [
        _compute_line_total(qty, price)
        for qty, price in zip(df['quantity_float'], df['unit_price_float'])
    ]

    # Attach receipt-level metadata columns (repeated per row for consolidation)
    meta = metadata or {}
    for col in ('issue_date', 'issue_month', 'store_name', 'cnpj', 'city', 'state'):
        df[col] = str(meta.get(col, '') or '')
    
    # Verify column order and types
    columns_order = [
        'item_name',
        'quantity',
        'unit',
        'unit_price',
        'quantity_float',
        'unit_price_float',
        'total_price_float',
        'issue_date',
        'issue_month',
        'store_name',
        'cnpj',
        'city',
        'state',
    ]
    df = df[columns_order]
    
    print(f"[INFO] DataFrame created with {len(df)} rows and {len(df.columns)} columns")
    print(f"[INFO] Data types: {dict(df.dtypes)}")
    
    return df


def validate_dataframe(df: pd.DataFrame) -> None:
    """
    Validate the extracted data and report any issues.
    
    Args:
        df: DataFrame to validate
    """
    print("\n" + "="*70)
    print("DATA VALIDATION REPORT")
    print("="*70)
    
    if df.empty:
        print("[WARNING] DataFrame is empty!")
        return
    
    # Check for missing values
    print("\n[INFO] Checking for missing or invalid values:")
    
    missing_qty = df['quantity_float'].isna().sum()
    if missing_qty > 0:
        print(f"[WARNING] {missing_qty} items have invalid quantity values")
        invalid_rows = df[df['quantity_float'].isna()][['item_name', 'quantity']]
        print(invalid_rows.to_string(index=False))
    else:
        print("[OK] All quantity values converted successfully")
    
    missing_price = df['unit_price_float'].isna().sum()
    if missing_price > 0:
        print(f"[WARNING] {missing_price} items have invalid unit_price values")
        invalid_rows = df[df['unit_price_float'].isna()][['item_name', 'unit_price']]
        print(invalid_rows.to_string(index=False))
    else:
        print("[OK] All unit_price values converted successfully")
    
    # Check data ranges
    print("\n[INFO] Data range validation:")
    
    if 'quantity_float' in df.columns and df['quantity_float'].notna().any():
        min_qty = df['quantity_float'].min()
        max_qty = df['quantity_float'].max()
        print(f"[INFO] Quantity range: {min_qty:.3f} to {max_qty:.3f}")
        
        if min_qty <= 0:
            print(f"[WARNING] Found quantity <= 0")
    
    if 'unit_price_float' in df.columns and df['unit_price_float'].notna().any():
        min_price = df['unit_price_float'].min()
        max_price = df['unit_price_float'].max()
        print(f"[INFO] Unit price range: R$ {min_price:.2f} to R$ {max_price:.2f}")
        
        if min_price <= 0:
            print(f"[WARNING] Found unit_price <= 0")
    
    # Check for common units
    print("\n[INFO] Units found:")
    unit_counts = df['unit'].value_counts()
    for unit, count in unit_counts.items():
        print(f"  {unit}: {count} items")
    
    print("\n" + "="*70)


def save_to_csv(df: pd.DataFrame, output_file: str = "items.csv", delimiter: str = ";") -> None:
    """
    Save DataFrame to CSV file.
    
    Args:
        df: DataFrame with items
        output_file: Output filename
        delimiter: CSV delimiter (default: ";")
    """
    print(f"[INFO] Saving data to {output_file}")
    df.to_csv(output_file, index=False, encoding='utf-8-sig', sep=delimiter)
    print(f"[SUCCESS] Data saved successfully")


@dataclass
class VerificationResult:
    """Result of verifying an extracted CSV against its source PDF receipt."""

    passed: bool
    pdf_item_count: Optional[int]
    csv_item_count: int
    item_count_match: bool
    pdf_total_value: Optional[float]
    csv_total_value: float
    total_value_match: bool
    value_difference: Optional[float]
    errors: List[str] = field(default_factory=list)


def extract_receipt_summary(text: str) -> Dict[str, Optional[Union[int, float]]]:
    """
    Extract consolidated summary fields from NFCe receipt text.

    Extracts:
    - total_items: from "Qtd. total de itens"
    - valor_total: from "Valor total R$" (present when discounts apply)
    - valor_a_pagar: from "Valor a pagar R$"
    - total_value: gross expected total (uses "Valor total R$" when present,
      falling back to "Valor a pagar R$" when no discount section exists)

    Args:
        text: Extracted receipt text content

    Returns:
        Dictionary with consolidated summary values (None when not found)
    """
    item_count_match = re.search(
        r"Qtd\.?\s+total\s+de\s+itens\s*:?\s*(\d+)",
        text,
        re.IGNORECASE,
    )
    total_items = int(item_count_match.group(1)) if item_count_match else None

    valor_total_match = re.search(
        r"Valor\s+total\s+R\$\s*:?\s*([\d.,]+)",
        text,
        re.IGNORECASE,
    )
    valor_total: Optional[float] = None
    if valor_total_match:
        parsed = convert_to_float(valor_total_match.group(1))
        if not np.isnan(parsed):
            valor_total = parsed

    valor_a_pagar_match = re.search(
        r"Valor\s+a\s+pagar\s+R\$\s*:?\s*([\d.,]+)",
        text,
        re.IGNORECASE,
    )
    valor_a_pagar: Optional[float] = None
    if valor_a_pagar_match:
        parsed = convert_to_float(valor_a_pagar_match.group(1))
        if not np.isnan(parsed):
            valor_a_pagar = parsed

    total_value = valor_total if valor_total is not None else valor_a_pagar

    print_verbose(
        f"[INFO] PDF summary: total_items={total_items}, total_value={total_value}"
    )
    return {
        "total_items": total_items,
        "total_value": total_value,
        "valor_total": valor_total,
        "valor_a_pagar": valor_a_pagar,
    }


def _compute_csv_total_value(df: pd.DataFrame) -> tuple[float, int]:
    """
    Compute gross total value from a receipt CSV DataFrame.

    Each item line total is rounded to 2 decimal places (commercial half-up)
    before summing, matching NFCe item total rounding.

    Returns:
        Tuple of (total_value, invalid_row_count)
    """
    if df.empty:
        return 0.0, 0

    if "quantity_float" in df.columns and "unit_price_float" in df.columns:
        quantities = pd.to_numeric(df["quantity_float"], errors="coerce")
        unit_prices = pd.to_numeric(df["unit_price_float"], errors="coerce")
    elif "quantity" in df.columns and "unit_price" in df.columns:
        quantities = df["quantity"].astype(str).apply(convert_to_float)
        unit_prices = df["unit_price"].astype(str).apply(convert_to_float)
    else:
        raise ValueError(
            "CSV must contain 'quantity_float'/'unit_price_float' or 'quantity'/'unit_price' columns"
        )

    valid_mask = quantities.notna() & unit_prices.notna()
    invalid_rows = int((~valid_mask).sum())

    total = Decimal("0.00")
    for qty, price in zip(quantities[valid_mask], unit_prices[valid_mask]):
        line_total = (Decimal(str(qty)) * Decimal(str(price))).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
        total += line_total

    return float(total), invalid_rows


def verify_csv_against_pdf(
    csv_path: Union[str, Path],
    pdf_path: Union[str, Path],
    delimiter: str = ";",
    value_tolerance: float = 0.02,
) -> VerificationResult:
    """
    Verify an extracted CSV file against consolidated totals in the source PDF.

    Checks:
    1. Row count in CSV matches "Qtd. total de itens" in the PDF.
    2. Sum of per-item totals in CSV matches "Valor total R$" (or "Valor a pagar R$"
       when no discount line is present) in the PDF within value_tolerance.
    3. No rows have invalid/missing numeric quantity or unit_price values.

    Args:
        csv_path: Path to the generated CSV file
        pdf_path: Path to the original PDF receipt file
        delimiter: CSV column delimiter (default: ";")
        value_tolerance: Allowed absolute difference in R$ for rounding (default: 0.02)

    Returns:
        VerificationResult with match flags, extracted totals, and error messages
    """
    csv_file = Path(csv_path)
    pdf_file = Path(pdf_path)

    if not csv_file.exists():
        raise FileNotFoundError(f"CSV file not found: {csv_file}")
    if not pdf_file.exists():
        raise FileNotFoundError(f"PDF file not found: {pdf_file}")

    pdf_text = extract_text_from_pdf(str(pdf_file))
    summary = extract_receipt_summary(pdf_text)
    pdf_item_count = summary["total_items"]
    pdf_total_value = summary["total_value"]

    errors: List[str] = []

    try:
        df = pd.read_csv(csv_file, sep=delimiter, encoding="utf-8-sig")
    except pd.errors.EmptyDataError:
        df = pd.DataFrame()

    csv_item_count = len(df)
    csv_total_value = 0.0
    invalid_rows = 0

    try:
        csv_total_value, invalid_rows = _compute_csv_total_value(df)
    except ValueError as exc:
        errors.append(str(exc))

    if invalid_rows > 0:
        errors.append(
            f"CSV contains {invalid_rows} row(s) with invalid quantity or unit_price values"
        )

    if pdf_item_count is None:
        item_count_match = False
        errors.append("Could not find 'Qtd. total de itens' in PDF")
    else:
        item_count_match = csv_item_count == pdf_item_count
        if not item_count_match:
            errors.append(
                f"Item count mismatch: CSV has {csv_item_count}, PDF reports {pdf_item_count}"
            )

    if pdf_total_value is None:
        total_value_match = False
        value_difference = None
        errors.append("Could not find 'Valor total R$' or 'Valor a pagar R$' in PDF")
    else:
        value_difference = round(csv_total_value - pdf_total_value, 2)
        total_value_match = abs(value_difference) <= value_tolerance
        if not total_value_match:
            errors.append(
                f"Total value mismatch: CSV sums to R$ {csv_total_value:.2f}, "
                f"PDF reports R$ {pdf_total_value:.2f} (diff: R$ {value_difference:+.2f})"
            )

    passed = item_count_match and total_value_match and len(errors) == 0

    return VerificationResult(
        passed=passed,
        pdf_item_count=pdf_item_count,
        csv_item_count=csv_item_count,
        item_count_match=item_count_match,
        pdf_total_value=pdf_total_value,
        csv_total_value=csv_total_value,
        total_value_match=total_value_match,
        value_difference=value_difference,
        errors=errors,
    )


@dataclass
class FileProcessingResult:
    """Result of processing, writing reports, and verifying a single PDF receipt."""

    pdf_path: Path
    csv_path: Path
    txt_path: Path
    item_count: int
    verification: Optional[VerificationResult]
    passed: bool
    errors: List[str] = field(default_factory=list)


def process_receipt(
    pdf_path: str,
    output_file: str = "items.csv",
    validate: bool = True,
) -> pd.DataFrame:
    """
    Main processing function for receipt extraction.
    
    Args:
        pdf_path: Path to the PDF receipt file
        output_file: Output filename for CSV
        validate: Whether to print the data validation report
        
    Returns:
        DataFrame with items
    """
    print("\n" + "="*70)
    print("SUPERMARKET RECEIPT ITEM EXTRACTION")
    print("="*70 + "\n")
    
    # Step 1: Extract text from PDF
    text = extract_text_from_pdf(pdf_path)
    
    # Step 2: Extract items and receipt metadata
    items = extract_items(text)
    metadata = extract_receipt_metadata(text)
    
    # Step 3: Create DataFrame
    df = create_dataframe(items, metadata=metadata)
    
    # Step 4: Validate data
    if validate and not df.empty:
        validate_dataframe(df)
    
    # Step 5: Save to CSV
    if not df.empty:
        save_to_csv(df, output_file)
    
    print("\n" + "="*70)
    print("EXTRACTION COMPLETED")
    print("="*70 + "\n")
    
    return df


def _format_verification_section(verification: Optional[VerificationResult], errors: List[str]) -> str:
    """Format a human-readable verification block for the per-receipt .txt report."""
    lines = [
        "=" * 70,
        "VERIFICATION REPORT",
        "=" * 70,
    ]
    if verification is None:
        lines.append("Status: FAILED")
    else:
        status = "PASSED" if verification.passed else "FAILED"
        pdf_count = str(verification.pdf_item_count) if verification.pdf_item_count is not None else "N/A"
        pdf_total = (
            f"R$ {verification.pdf_total_value:.2f}"
            if verification.pdf_total_value is not None
            else "N/A"
        )
        lines.append(f"Status: {status}")
        lines.append(f"Items:  CSV={verification.csv_item_count}, PDF={pdf_count}")
        lines.append(f"Total:  CSV=R$ {verification.csv_total_value:.2f}, PDF={pdf_total}")
        if verification.value_difference is not None:
            lines.append(f"Diff:   R$ {verification.value_difference:+.2f}")

    if errors:
        lines.append("Errors:")
        for err in errors:
            lines.append(f"  - {err}")

    lines.append("=" * 70)
    return "\n".join(lines) + "\n"


def process_receipt_with_report(
    pdf_path: Union[str, Path],
    csv_path: Union[str, Path],
    txt_path: Union[str, Path],
    validate: bool = True,
    value_tolerance: float = 0.02,
) -> FileProcessingResult:
    """
    Process a single PDF receipt, write its CSV and detailed TXT report,
    and verify the extracted CSV against the PDF's summary totals.
    """
    pdf_file = Path(pdf_path)
    csv_file = Path(csv_path)
    txt_file = Path(txt_path)

    csv_file.parent.mkdir(parents=True, exist_ok=True)
    txt_file.parent.mkdir(parents=True, exist_ok=True)

    log_buffer = io.StringIO()
    errors: List[str] = []
    verification: Optional[VerificationResult] = None
    df = pd.DataFrame()

    try:
        with contextlib.redirect_stdout(log_buffer):
            print("[INFO] Starting receipt extraction script")
            print(f"[INFO] Input file: {pdf_file}")
            print(f"[INFO] Output CSV: {csv_file}")
            print(f"[INFO] Output TXT: {txt_file}")

            df = process_receipt(
                pdf_path=str(pdf_file),
                output_file=str(csv_file),
                validate=validate,
            )

            if not df.empty:
                print("\n" + "=" * 70)
                print("ALL EXTRACTED ITEMS")
                print("=" * 70)
                print(df.to_string(index=False))

                verification = verify_csv_against_pdf(
                    csv_file,
                    pdf_file,
                    value_tolerance=value_tolerance,
                )
                errors.extend(verification.errors)
            else:
                pdf_text = extract_text_from_pdf(str(pdf_file))
                summary = extract_receipt_summary(pdf_text)
                pdf_item_count = summary["total_items"]
                pdf_total_value = summary["total_value"]
                errors.append("No items were extracted from the receipt")
                if pdf_item_count is not None:
                    errors.append(
                        f"Item count mismatch: CSV has 0, PDF reports {pdf_item_count}"
                    )
                value_difference = (
                    round(0.0 - pdf_total_value, 2)
                    if pdf_total_value is not None
                    else None
                )
                verification = VerificationResult(
                    passed=False,
                    pdf_item_count=pdf_item_count,
                    csv_item_count=0,
                    item_count_match=(pdf_item_count == 0),
                    pdf_total_value=pdf_total_value,
                    csv_total_value=0.0,
                    total_value_match=False,
                    value_difference=value_difference,
                    errors=list(errors),
                )
    except Exception as exc:
        errors.append(f"Failed to process receipt: {exc}")

    passed = verification is not None and verification.passed and len(errors) == 0

    report_parts = [
        _format_verification_section(verification, errors),
        log_buffer.getvalue(),
    ]
    txt_file.write_text("\n".join(report_parts), encoding="utf-8")

    return FileProcessingResult(
        pdf_path=pdf_file,
        csv_path=csv_file,
        txt_path=txt_file,
        item_count=len(df),
        verification=verification,
        passed=passed,
        errors=errors,
    )


def resolve_pdf_inputs(inputs: Sequence[str], cwd: Optional[Path] = None) -> List[Path]:
    """
    Resolve CLI input paths into a deduplicated list of PDF files.

    - Empty inputs: all *.pdf files in cwd (sorted by name).
    - Directory input: all *.pdf files directly inside that directory (sorted by name).
    - File input: validated to exist and have a .pdf suffix.
    """
    base_dir = cwd if cwd is not None else Path.cwd()
    pdf_files: List[Path] = []
    seen: set[Path] = set()

    def _add_pdf(path: Path) -> None:
        resolved = path.resolve()
        if resolved not in seen:
            seen.add(resolved)
            pdf_files.append(path)

    if not inputs:
        candidates = sorted(
            (p for p in base_dir.iterdir() if p.is_file() and p.suffix.lower() == ".pdf"),
            key=lambda p: p.name.lower(),
        )
        if not candidates:
            raise FileNotFoundError(f"No PDF files found in current directory: {base_dir}")
        for candidate in candidates:
            _add_pdf(candidate)
        return pdf_files

    for raw in inputs:
        path = Path(raw)
        if not path.exists():
            raise FileNotFoundError(f"Input file not found: {raw}")
        if path.is_dir():
            candidates = sorted(
                (p for p in path.iterdir() if p.is_file() and p.suffix.lower() == ".pdf"),
                key=lambda p: p.name.lower(),
            )
            if not candidates:
                raise FileNotFoundError(f"No PDF files found in directory: {raw}")
            for candidate in candidates:
                _add_pdf(candidate)
        else:
            if path.suffix.lower() != ".pdf":
                raise ValueError(f"Input file must be a PDF file: {raw}")
            _add_pdf(path)

    return pdf_files


def format_file_status(result: FileProcessingResult) -> str:
    """Format a concise per-file terminal status line (plus indented errors if failed)."""
    tag = "[OK]  " if result.passed else "[FAIL]"
    v = result.verification
    if v is not None:
        pdf_count = str(v.pdf_item_count) if v.pdf_item_count is not None else "?"
        pdf_total = f"R$ {v.pdf_total_value:.2f}" if v.pdf_total_value is not None else "N/A"
        diff_part = ""
        if v.value_difference is not None and not v.total_value_match:
            diff_part = f" (diff: R$ {v.value_difference:+.2f})"
        metrics = f"items: {v.csv_item_count}/{pdf_count} | total: R$ {v.csv_total_value:.2f} / {pdf_total}{diff_part}"
    else:
        metrics = "processing error"

    lines = [f"{tag} {result.pdf_path.name} -> {metrics}"]
    if not result.passed:
        for err in result.errors:
            lines.append(f"       - {err}")
    return "\n".join(lines)


def format_batch_summary(results: Sequence[FileProcessingResult]) -> str:
    """Format an end-of-run summary highlighting all failed/problematic files."""
    total = len(results)
    failed = [r for r in results if not r.passed]
    ok_count = total - len(failed)

    lines = [
        "",
        "=" * 70,
        f"SUMMARY: {ok_count} OK, {len(failed)} FAILED ({total} total)",
        "=" * 70,
    ]
    if failed:
        lines.append("Issues detected:")
        for res in failed:
            reason = "; ".join(res.errors) if res.errors else "Unknown failure"
            lines.append(f"  - {res.pdf_path.name}: {reason}")
    return "\n".join(lines)


def parse_arguments(argv: Optional[Sequence[str]] = None):
    """
    Parse command line arguments.
    
    Returns:
        Parsed arguments namespace
    """
    parser = argparse.ArgumentParser(
        description=(
            'Extract item data from Brazilian supermarket receipts (NFCe) in PDF format, '
            'writing .csv and .txt report files and verifying extracted counts and totals.'
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  %(prog)s                                # process all *.pdf in current directory
  %(prog)s receipts_dir/                  # process all *.pdf in a directory
  %(prog)s receipt.pdf                    # writes receipt.csv and receipt.txt
  %(prog)s receipt.pdf -o custom.csv      # writes custom.csv and custom.txt
  %(prog)s --output-dir out/              # save all .csv and .txt files into out/
  %(prog)s --quiet                        # only show failures and summary
        """
    )
    
    parser.add_argument(
        'inputs',
        nargs='*',
        help='Input PDF file(s) or directory(ies). Defaults to all *.pdf files in the current directory.'
    )
    
    parser.add_argument(
        '-o', '--output',
        type=str,
        default=None,
        help='Output CSV filename (single input PDF only; writes matching .txt report alongside)'
    )
    
    parser.add_argument(
        '--output-dir',
        type=str,
        default=None,
        help='Directory where generated .csv and .txt files are written (default: alongside each PDF)'
    )
    
    parser.add_argument(
        '-q', '--quiet',
        action='store_true',
        help='Suppress per-file [OK] lines (only show failures and final summary)'
    )
    
    parser.add_argument(
        '--no-validation',
        action='store_true',
        help='Skip data validation report inside the .txt output'
    )
    
    parser.add_argument(
        '--version',
        action='version',
        version='%(prog)s 1.0.0'
    )
    
    return parser.parse_args(argv)


def main(argv: Optional[Sequence[str]] = None):
    """
    Main function for CLI execution.
    """
    args = parse_arguments(argv)

    if args.output and args.output_dir:
        print("[ERROR] Cannot use --output (-o) and --output-dir together", file=sys.stderr)
        sys.exit(1)

    try:
        pdf_files = resolve_pdf_inputs(args.inputs)
    except (FileNotFoundError, ValueError) as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        sys.exit(1)

    if args.output and len(pdf_files) != 1:
        print(
            "[ERROR] --output (-o) can only be used with a single input PDF; use --output-dir for multiple files",
            file=sys.stderr,
        )
        sys.exit(1)

    output_dir = Path(args.output_dir) if args.output_dir else None

    if not args.quiet:
        print(f"[INFO] Processing {len(pdf_files)} PDF file(s)...")

    results: List[FileProcessingResult] = []
    for pdf_path in pdf_files:
        if args.output:
            csv_path = Path(args.output)
            txt_path = csv_path.with_suffix(".txt")
        elif output_dir is not None:
            csv_path = output_dir / pdf_path.with_suffix(".csv").name
            txt_path = output_dir / pdf_path.with_suffix(".txt").name
        else:
            csv_path = pdf_path.with_suffix(".csv")
            txt_path = pdf_path.with_suffix(".txt")

        res = process_receipt_with_report(
            pdf_path=pdf_path,
            csv_path=csv_path,
            txt_path=txt_path,
            validate=not args.no_validation,
        )
        results.append(res)

        if not res.passed or not args.quiet:
            print(format_file_status(res))

    print(format_batch_summary(results))

    all_passed = all(r.passed for r in results)
    sys.exit(0 if all_passed else 1)


# ============================================================================
# EXECUTION ROUTINE
# ============================================================================

if __name__ == "__main__":
    main()