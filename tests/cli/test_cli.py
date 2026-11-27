from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

import pytest


@pytest.mark.cli
def test_cli_success_creates_csv(repo_root: Path, fixtures_dir: Path, tmp_path: Path) -> None:
    script_path = repo_root / "receiptor" / "receiptor.py"
    pdf_path = fixtures_dir / "pdfs" / "paraiso_baseline.pdf"
    output_path = tmp_path / "cli-output.csv"
    txt_path = tmp_path / "cli-output.txt"

    result = subprocess.run(
        [sys.executable, str(script_path), str(pdf_path), "-o", str(output_path)],
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0
    assert output_path.exists()
    assert txt_path.exists()
    txt_content = txt_path.read_text(encoding="utf-8")
    assert "VERIFICATION REPORT" in txt_content
    assert "Status: PASSED" in txt_content
    assert "[OK]" in result.stdout
    assert "SUMMARY: 1 OK, 0 FAILED (1 total)" in result.stdout


@pytest.mark.cli
def test_cli_missing_input_file(repo_root: Path, tmp_path: Path) -> None:
    script_path = repo_root / "receiptor" / "receiptor.py"
    missing_pdf = tmp_path / "missing.pdf"

    result = subprocess.run(
        [sys.executable, str(script_path), str(missing_pdf)],
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 1
    assert "Input file not found" in result.stderr


@pytest.mark.cli
def test_cli_rejects_non_pdf_input(repo_root: Path, tmp_path: Path) -> None:
    script_path = repo_root / "receiptor" / "receiptor.py"
    txt_input = tmp_path / "receipt.txt"
    txt_input.write_text("not a pdf", encoding="utf-8")

    result = subprocess.run(
        [sys.executable, str(script_path), str(txt_input)],
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 1
    assert "must be a PDF file" in result.stderr


@pytest.mark.cli
def test_cli_quiet_hides_startup_banner(repo_root: Path, fixtures_dir: Path, tmp_path: Path) -> None:
    script_path = repo_root / "receiptor" / "receiptor.py"
    pdf_path = fixtures_dir / "pdfs" / "paraiso_baseline.pdf"
    output_path = tmp_path / "quiet-output.csv"

    result = subprocess.run(
        [sys.executable, str(script_path), str(pdf_path), "-o", str(output_path), "--quiet"],
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0
    assert "Starting receipt extraction script" not in result.stdout
    assert "[OK]" not in result.stdout
    assert "SUMMARY: 1 OK, 0 FAILED (1 total)" in result.stdout


@pytest.mark.cli
def test_cli_defaults_to_all_pdfs_in_cwd(repo_root: Path, fixtures_dir: Path, tmp_path: Path) -> None:
    script_path = repo_root / "receiptor" / "receiptor.py"
    shutil.copy(fixtures_dir / "pdfs" / "paraiso_baseline.pdf", tmp_path / "paraiso_baseline.pdf")
    shutil.copy(fixtures_dir / "pdfs" / "rede_krill.pdf", tmp_path / "rede_krill.pdf")

    result = subprocess.run(
        [sys.executable, str(script_path)],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0
    for stem in ("paraiso_baseline", "rede_krill"):
        assert (tmp_path / f"{stem}.csv").exists()
        assert (tmp_path / f"{stem}.txt").exists()
    assert "items: 6/6" in result.stdout
    assert "items: 43/43" in result.stdout
    assert "SUMMARY: 2 OK, 0 FAILED (2 total)" in result.stdout


@pytest.mark.cli
def test_cli_batch_reports_faulty_pdf_and_continues(
    repo_root: Path, fixtures_dir: Path, tmp_path: Path
) -> None:
    script_path = repo_root / "receiptor" / "receiptor.py"
    shutil.copy(fixtures_dir / "pdfs" / "paraiso_baseline.pdf", tmp_path / "good.pdf")
    (tmp_path / "broken.pdf").write_bytes(b"not a valid pdf")

    result = subprocess.run(
        [sys.executable, str(script_path)],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 1
    assert (tmp_path / "good.csv").exists()
    assert (tmp_path / "good.txt").exists()
    assert (tmp_path / "broken.txt").exists()
    assert "[OK]" in result.stdout
    assert "[FAIL] broken.pdf" in result.stdout
    assert "SUMMARY: 1 OK, 1 FAILED (2 total)" in result.stdout
    assert "Issues detected:" in result.stdout
    assert "broken.pdf" in result.stdout


@pytest.mark.cli
def test_cli_no_pdfs_in_empty_cwd(repo_root: Path, tmp_path: Path) -> None:
    script_path = repo_root / "receiptor" / "receiptor.py"

    result = subprocess.run(
        [sys.executable, str(script_path)],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 1
    assert "No PDF files found in current directory" in result.stderr


@pytest.mark.cli
def test_cli_output_dir_writes_csv_and_txt_into_target_dir(
    repo_root: Path, fixtures_dir: Path, tmp_path: Path
) -> None:
    script_path = repo_root / "receiptor" / "receiptor.py"
    in_dir = tmp_path / "in"
    out_dir = tmp_path / "out"
    in_dir.mkdir()
    shutil.copy(fixtures_dir / "pdfs" / "paraiso_baseline.pdf", in_dir / "my_pdf_receipt.pdf")

    result = subprocess.run(
        [sys.executable, str(script_path), str(in_dir), "--output-dir", str(out_dir)],
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0
    assert (out_dir / "my_pdf_receipt.csv").exists()
    assert (out_dir / "my_pdf_receipt.txt").exists()
    assert not (in_dir / "my_pdf_receipt.csv").exists()


@pytest.mark.cli
def test_cli_rejects_output_flag_with_multiple_pdfs(
    repo_root: Path, fixtures_dir: Path, tmp_path: Path
) -> None:
    script_path = repo_root / "receiptor" / "receiptor.py"
    pdf_a = fixtures_dir / "pdfs" / "paraiso_baseline.pdf"
    pdf_b = fixtures_dir / "pdfs" / "rede_krill.pdf"

    result = subprocess.run(
        [sys.executable, str(script_path), str(pdf_a), str(pdf_b), "-o", str(tmp_path / "out.csv")],
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 1
    assert "single input PDF" in result.stderr


@pytest.mark.cli
def test_process_receipt_with_report_flags_faulty_count(
    fixtures_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import receiptor.receiptor as mod

    pdf_path = fixtures_dir / "pdfs" / "paraiso_baseline.pdf"
    csv_path = tmp_path / "paraiso.csv"
    txt_path = tmp_path / "paraiso.txt"

    original_extract = mod.extract_items
    monkeypatch.setattr(mod, "extract_items", lambda text: original_extract(text)[:-1])

    res = mod.process_receipt_with_report(pdf_path, csv_path, txt_path)

    assert res.passed is False
    assert res.item_count == 5
    assert res.verification is not None
    assert res.verification.pdf_item_count == 6
    assert res.verification.csv_item_count == 5
    assert any("Item count mismatch" in err for err in res.errors)

    status_line = mod.format_file_status(res)
    summary_block = mod.format_batch_summary([res])
    txt_content = txt_path.read_text(encoding="utf-8")

    assert "[FAIL] paraiso_baseline.pdf -> items: 5/6" in status_line
    assert "Item count mismatch: CSV has 5, PDF reports 6" in status_line
    assert "SUMMARY: 0 OK, 1 FAILED (1 total)" in summary_block
    assert "Issues detected:" in summary_block
    assert "Status: FAILED" in txt_content
