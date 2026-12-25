import csv
import logging
import time
from pathlib import Path
from typing import Annotated

import typer
from rq import Worker
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from custody_report_service.config import get_settings
from custody_report_service.database import get_engine
from custody_report_service.errors import InvalidHoldingError
from custody_report_service.excel import write_holdings_excel
from custody_report_service.generator import (
    build_dataset,
    generate_holdings,
    write_dataset,
)
from custody_report_service.models import Holding
from custody_report_service.pdf import write_holdings_pdf
from custody_report_service.queue import get_queue, get_redis
from custody_report_service.services import api_keys as api_keys_service
from custody_report_service.services import deliveries as deliveries_service
from custody_report_service.services import uploads as uploads_service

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


@app.command("create-key")
def create_key(
    name: Annotated[str, typer.Option("--name")],
    scopes: Annotated[list[str], typer.Option("--scope")],
    webhook_url: Annotated[str | None, typer.Option("--webhook-url")] = None,
) -> None:
    with Session(get_engine()) as session:
        try:
            key_id, raw_key, secret = api_keys_service.issue_api_key(
                session, name, scopes, webhook_url
            )
        except ValueError as exc:
            typer.echo(str(exc), err=True)
            raise typer.Exit(code=1) from None

    typer.echo(f"Created API key {key_id} ({name})")
    typer.echo(raw_key)
    if secret:
        typer.echo(f"Webhook secret: {secret}")
    typer.echo("Store them now. They cannot be shown again.")


@app.command()
def worker() -> None:
    """Run an RQ worker that processes the uploads queue."""
    logging.basicConfig(level=get_settings().log_level)
    w = Worker([get_queue()], connection=get_redis())
    w.work()


@app.command()
def sweep(
    interval: Annotated[int, typer.Option(help="Seconds between sweeps")] = 30,
    once: Annotated[bool, typer.Option(help="Run one sweep and exit")] = False,
) -> None:
    """Re-enqueue jobs that are stuck or due for retry."""
    logging.basicConfig(level=get_settings().log_level)
    while True:
        with Session(get_engine()) as session:
            uploads_service.sweep_stuck_jobs(session)
        if once:
            break
        time.sleep(interval)


@app.command()
def deliver(
    interval: Annotated[int, typer.Option(help="Seconds between rounds")] = 5,
    once: Annotated[bool, typer.Option(help="Run one round and exit")] = False,
) -> None:
    """Send recorded webhooks."""
    logging.basicConfig(level=get_settings().log_level)
    while True:
        try:
            with Session(get_engine()) as session:
                deliveries_service.deliver_due(session)
        except SQLAlchemyError as exc:
            if once:
                raise
            logger.error("delivery round failed: %s", type(exc).__name__)
        if once:
            break
        time.sleep(interval)
