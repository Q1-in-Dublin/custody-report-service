import io
from decimal import Decimal

import pandas as pd

from custody_report_service.errors import InvalidFileFormatError
from custody_report_service.formats import CANONICAL_FIELDS, CustodianFormat
from custody_report_service.models import Holding


def _clean_number(s: pd.Series, fmt: CustodianFormat) -> pd.Series:
    s = s.str.strip()
    if fmt.thousands_sep:
        s = s.str.replace(fmt.thousands_sep, "", regex=False)
    if fmt.decimal_sep != ".":
        s = s.str.replace(fmt.decimal_sep, ".", regex=False)
    return s


def normalize(text: str, fmt: CustodianFormat) -> list[dict[str, str]]:

    try:
        df = pd.read_csv(io.StringIO(text), dtype=str, keep_default_na=False)

    except pd.errors.EmptyDataError:
        raise InvalidFileFormatError("file is empty") from None

    missing = set(fmt.columns) - set(df.columns)

    if missing:
        raise InvalidFileFormatError(
            f"{fmt.custodian} file is missing columns: {sorted(missing)}"
        )
    df = df.rename(columns=fmt.columns)[list(CANONICAL_FIELDS)]

    for col in ("quantity", "price"):
        df[col] = _clean_number(df[col], fmt)

    dates = pd.to_datetime(
        df["valuation_date"], format=fmt.date_format, errors="coerce"
    )
    df["valuation_date"] = dates.dt.strftime("%Y-%m-%d").fillna("")

    df.insert(0, "custodian", fmt.custodian)
    return df.to_dict(orient="records")


def _format_number(value: Decimal, fmt: CustodianFormat) -> str:
    s = f"{value:,f}"
    s = s.replace(",", "\0")
    s = s.replace(".", fmt.decimal_sep)
    return s.replace("\0", fmt.thousands_sep or "")


def denormalize(holding: Holding, fmt: CustodianFormat) -> dict[str, str]:
    canonical = {
        "isin": holding.isin,
        "valuation_date": holding.valuation_date.strftime(fmt.date_format),
        "quantity": _format_number(holding.quantity, fmt),
        "price": _format_number(holding.price, fmt),
        "currency": holding.currency,
    }
    reverse = {v: k for k, v in fmt.columns.items()}  # 공통 → 원본
    return {reverse[field]: value for field, value in canonical.items()}
