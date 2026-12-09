import io

import pandas as pd

from custody_report_service.formats import CANONICAL_FIELDS, CustodianFormat


def _clean_number(s: pd.Series, fmt: CustodianFormat) -> pd.Series:
    s = s.str.strip()
    if fmt.thousands_sep:
        s = s.str.replace(fmt.thousands_sep, "", regex=False)
    if fmt.decimal_sep != ".":
        s = s.str.replace(fmt.decimal_sep, ".", regex=False)
    return s


def normalize(text: str, fmt: CustodianFormat) -> list[dict[str, str]]:
    df = pd.read_csv(io.StringIO(text), dtype=str, keep_default_na=False)
    df = df.rename(columns=fmt.columns)[list(CANONICAL_FIELDS)]

    for col in ("quantity", "price"):
        df[col] = _clean_number(df[col], fmt)

    dates = pd.to_datetime(
        df["valuation_date"], format=fmt.date_format, errors="coerce"
    )
    df["valuation_date"] = dates.dt.strftime("%Y-%m-%d").fillna("")

    df.insert(0, "custodian", fmt.custodian)
    return df.to_dict(orient="records")
