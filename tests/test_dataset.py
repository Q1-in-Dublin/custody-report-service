import json
from decimal import Decimal

from custody_report_service.generator import build_dataset, write_dataset
from custody_report_service.totals import custodian_total


def test_pipeline_matches_truth(tmp_path):
    csv_rows, truth = build_dataset(rows=100, seed=42, error_rate=0.2)
    write_dataset(csv_rows, truth, tmp_path)

    totals, skipped = custodian_total(tmp_path / "holdings.csv")
    saved = json.loads((tmp_path / "truth.json").read_text())

    expected = {c: Decimal(t) for c, t in saved["totals"].items()}
    assert totals == expected
    assert [line for line, _ in skipped] == saved["skipped_lines"]


def test_no_errors_means_nothing_skipped():
    _, truth = build_dataset(rows=50, seed=1, error_rate=0)
    assert truth["skipped_lines"] == []


def test_same_seed_writes_identical_files(tmp_path):
    for name in ["a", "b"]:
        rows, truth = build_dataset(rows=50, seed=7, error_rate=0.2)
        write_dataset(rows, truth, tmp_path / name)

    first = (tmp_path / "a" / "holdings.csv").read_text()
    second = (tmp_path / "b" / "holdings.csv").read_text()
    assert first == second
