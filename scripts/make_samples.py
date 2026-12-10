# scripts/make_samples.py
import csv
from collections import defaultdict
from pathlib import Path

from custody_report_service.formats import FORMATS
from custody_report_service.normalize import denormalize
from custody_report_service.services.holdings import parse_holdings

SOURCE = Path("out/holdings.csv")
OUT_DIR = Path("out")


def main() -> None:
    holdings, _ = parse_holdings(SOURCE.read_text(encoding="utf-8"))

    by_custodian = defaultdict(list)
    for h in holdings:
        by_custodian[h.custodian].append(h)

    for custodian, items in by_custodian.items():
        fmt = FORMATS[custodian]
        rows = [denormalize(h, fmt) for h in items]
        path = OUT_DIR / f"{custodian.lower()}.csv"
        with path.open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
        print(f"{path}: {len(rows)} rows")


if __name__ == "__main__":
    main()
