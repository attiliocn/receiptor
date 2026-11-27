# Operational Memory (`.robots/MEMORY.md`)

Key architectural, domain, and harness decisions not obvious from `README.md`.

## Domain & Source Strategy
- Target receipts are **SEFAZ-SP NFC-e (model 65, XSLT 2.05)** printed to PDF from the public consultation portal (`nfce.fazenda.sp.gov.br/NFCeConsultaPublica`).
- SEFAZ does **not** expose a free public consumer API for model-65 NFC-e receipts (`SAE-NFC-e` requires the issuing merchant's e-CNPJ; national `DistDFe` covers model-55 NF-e; SERPRO is paid/B2B). Therefore, parsing SEFAZ-SP PDFs paired with mathematical verification (`Qtd. total de itens` + `Valor total R$` / `Valor a pagar R$`) is the intentional architecture.

## Parser Design Decisions
- **Anchor-based extraction over character whitelists:** `extract_items()` must never whitelist product-name characters (real receipts contain lowercase unit suffixes, `+`, `-`, `?` from degree/ordinal encoding, `&`, commas, `%`, etc.) and must handle multi-line wrapped headers where `Vl. Total` appears on line 1 while `(Código: ...)` or trailing name words wrap onto line 2.
- **Upgrade path if column interleaving ever breaks `extract_text()`:** If a future browser print layout shifts `Vl. Total` vertically or collides columns, add dynamic `x`-coordinate column splitting via `pdfplumber`'s `extract_words()` in front of the existing anchor-based `extract_items(text)` parser.
- **Browser print noise in headers:** Printed SEFAZ PDFs frequently prepend a browser header line (`DOCUMENTO AUXILIAR... https://...` or `Consulta Resumida... https://...`) above the store name and wrap long addresses (e.g., `, SP` alone on the next line). `extract_receipt_metadata()` filters print-header noise and joins all address lines between `CNPJ:` and the first `Vl. Total` line before parsing `city` and `state`.

## CSV Schema Decisions
- `item_name` remains the first column for backwards compatibility with existing consumers and tests.
- `total_price_float` uses `Decimal` commercial half-up rounding (`ROUND_HALF_UP`) to 2 decimal places per line to match NFC-e item totals and avoid float drift.
- Receipt-level metadata (`issue_date` ISO `YYYY-MM-DD`, `issue_month` `YYYY-MM`, `store_name`, `cnpj`, `city`, `state`) is repeated on every row specifically to simplify multi-receipt consolidation in Excel/pandas.

## Harness & Environment
- Run tests with `uv run pytest`; reinstall local console script entry points offline with `uv sync --offline --group dev`.
- All 104 real receipts in `/tmp/receipts` (7 distinct supermarkets) passed item extraction, total verification, and metadata extraction with zero missing fields as of `2dd3039`.
