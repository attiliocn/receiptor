# receiptor

A Python parser and verifier for Brazilian NFC-e (SEFAZ-SP) supermarket receipts exported as PDF.

## Repository Map

- `receiptor/receiptor.py` — core PDF text extraction, anchor-based item parser, receipt metadata & summary extraction, CSV/TXT report generation, verification against PDF totals, and batch CLI (`main()`).
- `receiptor/__init__.py` — public package exports.
- `tests/unit/` — isolated unit tests (`convert_to_float`, `extract_items`, `extract_receipt_metadata`, `create_dataframe`, `validate_dataframe`, `verify_csv_against_pdf`).
- `tests/integration/` — end-to-end pipeline and verification tests using real PDF fixtures.
- `tests/cli/` — command-line interface tests (single file, batch cwd/directory, `--output-dir`, `--quiet`, error handling).
- `tests/fixtures/` — real PDF and text fixtures registered in `tests/fixtures/manifest.json`.
- `pyproject.toml` — package metadata, dependencies (`pdfplumber`, `pandas`, `numpy`), `receiptor` console script entry point, and `pytest` configuration.

## Usage

Run `receiptor` (or `receiptor.py`) directly in a folder of PDF receipts—no shell loop required:

```bash
# Process all *.pdf files in the current directory (generates <name>.csv and <name>.txt)
receiptor

# Process all *.pdf files in a specific directory or explicit list of PDFs
receiptor path/to/receipts/
receiptor nota1.pdf nota2.pdf

# Write all outputs into a dedicated folder
receiptor --output-dir output/

# Single PDF with a custom CSV path (writes custom.csv and custom.txt)
receiptor nota.pdf -o custom.csv

# Quiet mode: show only failures and the final summary
receiptor --quiet
```

For each PDF, `receiptor` writes:
- `<name>.csv` — semicolon-delimited (`;`), UTF-8 with BOM (`utf-8-sig`) for Excel compatibility, with columns in order:
  1. `item_name`
  2. `quantity`
  3. `unit`
  4. `unit_price`
  5. `quantity_float`
  6. `unit_price_float`
  7. `total_price_float` (`quantity_float * unit_price_float`, rounded to 2 decimal places via `ROUND_HALF_UP`)
  8. `issue_date` (`YYYY-MM-DD`, extracted from `Emissão:`)
  9. `issue_month` (`YYYY-MM`)
  10. `store_name`
  11. `cnpj`
  12. `city`
  13. `state`
- `<name>.txt` — verification report, extraction/validation log, and full item table.

## Parsing & Verification Rules

- **Anchor-based item extraction:** `extract_items()` anchors each item block on the fixed SEFAZ NFC-e template markers—starting on lines ending with `Vl. Total`, joining any wrapped continuation lines (long names or split `(Código: ...)` blocks), and closing on `Qtde.: <qty> UN: <unit> Vl. Unit.: <price>`. Everything before `(Código:` becomes `item_name` without character whitelisting.
- **Metadata extraction:** `extract_receipt_metadata()` reads `store_name` above `CNPJ:` (filtering browser print headers/URLs), joins wrapped address lines below `CNPJ:` to extract `city` and 2-letter `state`, and parses `Emissão: DD/MM/YYYY` into `issue_date` and `issue_month`.
- **Automatic verification:** After writing each CSV, the CLI runs `verify_csv_against_pdf()` to compare CSV row count against `Qtd. total de itens` and the rounded sum of line totals against `Valor total R$` (falling back to `Valor a pagar R$` when no discount line exists, within `R$ 0.02` tolerance). The CLI prints a `[OK]` / `[FAIL]` line per receipt plus an end-of-run summary listing all failures, exiting with status `1` if any receipt fails.

## Testing

This project uses `pytest` — a popular Python testing library. Tests live in the `tests/` folder and are split into three groups:

- `tests/unit/` — test individual functions in isolation (e.g. does `convert_to_float` handle `"1,07"` correctly?)
- `tests/integration/` — test the full pipeline end-to-end using real PDF files
- `tests/cli/` — test the command-line interface

Real PDF files used by tests are stored in `tests/fixtures/pdfs/`. A `manifest.json` file in that same `fixtures/` folder keeps a written record of what each fixture is and why it exists.

### Install dev dependencies

```bash
uv sync --group dev
```

### Run all tests

```bash
uv run pytest
```

### Run only one group

```bash
uv run pytest tests/unit
uv run pytest -m integration
uv run pytest -m cli
```

### Run a single test by name

```bash
uv run pytest tests/integration/test_pdf_pipeline.py::test_your_test_name -v
```

The `-v` flag makes the output more detailed, which is useful while debugging.

---

## How to add a test for a new problematic PDF

Use this workflow whenever you find a PDF that the parser handles incorrectly.

### Step 1 — Copy the PDF into the fixtures folder

```
tests/fixtures/pdfs/your_new_receipt.pdf
```

Pick a short, descriptive filename (no spaces). For example: `antonelli_march.pdf`.

### Step 2 — Register it in `manifest.json`

Open `tests/fixtures/manifest.json` and add an entry inside the `"fixtures"` array:

```json
{
  "id": "antonelli_march",
  "path": "tests/fixtures/pdfs/antonelli_march.pdf",
  "type": "pdf",
  "expected": {
    "status": "known_issue",
    "minimum_items": 0
  },
  "notes": "Describe what is wrong — e.g. items not extracted because layout differs"
}
```

The `"status": "known_issue"` just means you are documenting a bug, not that the test will automatically skip.

### Step 3 — Write the test

Open `tests/integration/test_pdf_pipeline.py` and add a new function at the bottom.

```python
@pytest.mark.integration
@pytest.mark.known_issue
def test_antonelli_march_extracts_items(fixtures_dir: Path, temp_output_csv: Path) -> None:
    pdf_path = fixtures_dir / "pdfs" / "antonelli_march.pdf"

    df = process_receipt(str(pdf_path), str(temp_output_csv))

    assert not df.empty
```

**What the lines mean:**

- `def test_...` — pytest automatically finds and runs any function whose name starts with `test_`. That is all you need to define a test.
- `@pytest.mark.integration` and `@pytest.mark.known_issue` — these lines starting with `@` are called *decorators*. They attach labels (called *markers*) to your test. Think of them as sticky notes. `integration` means "this test uses a real file", and `known_issue` means "this test is expected to fail right now because there is a known bug". The labels are used when you run `uv run pytest -m integration` to select only labelled tests. You do not need to understand the decorator mechanism deeply — just copy the pattern.
- `fixtures_dir` and `temp_output_csv` — these are *fixtures* (pytest's word for reusable helpers). They are defined in `tests/conftest.py` and pytest injects them automatically when a test function declares them as parameters. `fixtures_dir` gives you the path to `tests/fixtures/`, and `temp_output_csv` gives you a throwaway file path for the output CSV.
- `assert not df.empty` — `assert` is how you tell pytest what the correct result should be. If the condition after `assert` is false, the test fails. This particular line says: "I expect the parser to return at least one item."

### Step 4 — Run your new test and confirm it fails

```bash
uv run pytest tests/integration/test_pdf_pipeline.py::test_antonelli_march_extracts_items -v
```

You should see it fail. That confirms the test is actually catching the bug. Now you can work on fixing the parser.

### Step 5 — Fix the parser, then confirm the test passes

Once the bug is fixed, run the test again. When it passes, remove the `@pytest.mark.known_issue` line (the bug is no longer a known issue) and optionally tighten the assertion:

```python
assert len(df) == 12  # exact number of items expected in this receipt
```
