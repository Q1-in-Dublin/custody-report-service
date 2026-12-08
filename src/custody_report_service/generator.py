import csv
import json
import random
import string
from collections import defaultdict
from datetime import date
from decimal import Decimal
from pathlib import Path

from custody_report_service.models import Holding
from custody_report_service.validation import make_isin

CUSTODIANS = ["Pershing", "Citi", "BNY"]
COUNTRIES = ["US", "IE", "GB", "DE"]
CURRENCIES = ["USD", "EUR", "GBP"]
FIELDS = ["custodian", "isin", "valuation_date", "quantity", "price", "currency"]


def random_isin(rng: random.Random) -> str:
    country = rng.choice(COUNTRIES)
    body = "".join(rng.choice(string.digits) for _ in range(9))

    return make_isin(country + body)


def generate_holdings(
    rows: int, seed: int, valuation_date: date = date(2026, 11, 30)
) -> list[Holding]:
    """Generate deterministic synthetic holdings:
    same seed, same result."""
    rng = random.Random(seed)
    holdings = []

    for _ in range(rows):
        holdings.append(
            Holding(
                custodian=rng.choice(CUSTODIANS),
                isin=random_isin(rng),
                valuation_date=valuation_date,
                quantity=Decimal(rng.randint(1, 1000)),
                price=Decimal(str(round(rng.uniform(1, 500), 2))),
                currency=rng.choice(CURRENCIES),
            )
        )
    return holdings


def to_row(h: Holding) -> dict[str, str]:
    return {
        "custodian": h.custodian,
        "isin": h.isin,
        "valuation_date": h.valuation_date.isoformat(),
        "quantity": str(h.quantity),
        "price": str(h.price),
        "currency": h.currency,
    }


def corrupt(row: dict[str, str], rng: random.Random) -> dict[str, str]:
    bad = dict(row)
    kind = rng.choice(["text", "empty", "comma", "inf", "isin"])

    if kind == "text":
        bad["price"] = "abc"
    elif kind == "empty":
        bad["price"] = ""
    elif kind == "comma":
        bad["price"] = ","
    elif kind == "inf":
        bad["price"] = "inf"
    elif kind == "isin":
        last = int(row["isin"][-1])
        wrong = (last + 1) % 10
        bad["isin"] = row["isin"][:-1] + str(wrong)
    return bad


def build_dataset(
    rows: int, seed: int, error_rate: float
) -> tuple[list[dict[str, str]], dict]:
    rng = random.Random(seed)
    holdings = generate_holdings(rows, seed)

    csv_rows = []
    skipped_lines = []

    totals: defaultdict[str, Decimal] = defaultdict(Decimal)

    for line_no, h in enumerate(holdings, start=2):
        row = to_row(h)

        if rng.random() < error_rate:
            csv_rows.append(corrupt(row, rng))
            skipped_lines.append(line_no)
        else:
            csv_rows.append(row)
            totals[h.custodian] += h.value
    truth = {
        "seed": seed,
        "totals": {c: str(round(t, 2)) for c, t in totals.items()},
        "skipped_lines": skipped_lines,
    }
    return csv_rows, truth


def write_dataset(csv_rows: list[dict[str, str]], truth: dict, out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)

    with open(out_dir / "holdings.csv", "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(csv_rows)

    with open(out_dir / "truth.json", "w") as f:
        json.dump(truth, f, indent=2)
