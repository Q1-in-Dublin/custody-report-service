from typer.testing import CliRunner

from custody_report_service.cli import app

runner = CliRunner()

CSV = (
    "custodian,isin,valuation_date,quantity,price,currency\n"
    "Pershing,US0378331005,2026-11-30,100,189.50,USD\n"
    "Citi,IE00B4L5Y983,2026-11-30,10,100.00,EUR\n"
)


def test_report_writes_excel(tmp_path):
    csv_path = tmp_path / "holding.csv"
    csv_path.write_text(CSV)
    out = tmp_path / "report.xlsx"

    result = runner.invoke(app, ["report", str(csv_path), "--out", str(out)])

    assert result.exit_code == 0
    assert out.exists()
    assert "Wrote 2 holdings" in result.output


def test_report_writes_pdf(tmp_path):
    csv_path = tmp_path / "holdings.csv"
    csv_path.write_text(CSV)
    out = tmp_path / "report.pdf"

    result = runner.invoke(
        app, ["report", str(csv_path), "--out", str(out), "--format", "pdf"]
    )

    assert result.exit_code == 0
    assert out.exists()


def test_report_rejects_unknown_format(tmp_path):
    csv_path = tmp_path / "holdings.csv"
    csv_path.write_text(CSV)
    out = tmp_path / "report.csv"

    result = runner.invoke(
        app, ["report", str(csv_path), "--out", str(out), "--format", "csv"]
    )

    assert result.exit_code != 0
    assert not out.exists()


def test_generate_writes_all_files(tmp_path):
    out_dir = tmp_path / "out"
    result = runner.invoke(
        app, ["generate", "--rows", "20", "--seed", "1", "--out-dir", str(out_dir)]
    )

    assert result.exit_code == 0
    for name in ["holdings.csv", "truth.json", "report.xlsx", "report.pdf"]:
        assert (out_dir / name).exists()


def test_generate_rejects_error_rate_above_one(tmp_path):
    result = runner.invoke(
        app, ["generate", "--errors", "1.5", "--out-dir", str(tmp_path)]
    )
    assert result.exit_code != 0
