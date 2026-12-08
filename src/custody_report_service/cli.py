import csv
import logging
from pathlib import Path
from typing import Annotated

import typer

from custody_report_service.errors import InvalidHoldingError
from custody_report_service.excel import write_holdings_excel
from custody_report_service.generator import (
    build_dataset,
    generate_holdings,
    write_dataset,
)
from custody_report_service.models import Holding
from custody_report_service.pdf import write_holdings_pdf

app = typer.Typer()


@app.callback()
def main() -> None:
    """Document pipeline tools."""


logger = logging.getLogger(__name__)


@app.command()
def report(
    csv_path: Annotated[Path, typer.Argument(exists=True)],
    out: Annotated[Path, typer.Option("--out")],
    fmt: Annotated[str, typer.Option("--format")] = "excel",
) -> None:

    holdings: list[Holding] = []

    with open(csv_path, newline="") as f:
        for line_no, row in enumerate(csv.DictReader(f), start=2):
            try:
                h = Holding.from_row(row)

            except InvalidHoldingError as e:
                logger.warning("line %d skipped: %s", line_no, e)
                continue
            holdings.append(h)

    if fmt == "excel":
        write_holdings_excel(holdings, out)
    elif fmt == "pdf":
        write_holdings_pdf(holdings, out)
    else:
        raise typer.BadParameter(f"{fmt} is wrong, choose between excel and pdf")
    typer.echo(f"Wrote {len(holdings)} holdings to {out}")


@app.command()
def generate(
    out_dir: Annotated[Path, typer.Option("--out-dir")] = Path("out"),
    rows: Annotated[int, typer.Option(min=1)] = 50,
    seed: Annotated[int, typer.Option()] = 42,
    errors: Annotated[float, typer.Option(min=0.0, max=1.0)] = 0.1,
):
    """Generate a synthetic holdings dataset with ground truth."""
    csv_rows, truth = build_dataset(rows, seed, errors)
    write_dataset(csv_rows, truth, out_dir)
    # generate_holdings(rows: int, seed: int)
    holdings = [
        h
        for line_no, h in enumerate(generate_holdings(rows, seed), start=2)
        if line_no not in truth["skipped_lines"]
    ]
    write_holdings_excel(holdings, out_dir / "report.xlsx")
    write_holdings_pdf(holdings, out_dir / "report.pdf")
    corrupted = len(truth["skipped_lines"])
    typer.echo(f"Wrote {len(csv_rows)} rows ({corrupted} corrupted) to {out_dir}")
