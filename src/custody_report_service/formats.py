from pydantic import BaseModel, field_validator

CANONICAL_FIELDS = ("isin", "valuation_date", "quantity", "price", "currency")


class CustodianFormat(BaseModel):
    custodian: str
    columns: dict[str, str]
    date_format: str
    decimal_sep: str = "."
    thousands_sep: str | None = None

    @field_validator("columns")
    @classmethod
    def must_map_all_field(cls, v: dict[str, str]) -> dict[str, str]:
        missing = set(CANONICAL_FIELDS) - set(v.values())
        if missing:
            raise ValueError(f"missing mappings for: {sorted(missing)}")
        return v


FORMATS: dict[str, CustodianFormat] = {
    "Pershing": CustodianFormat(
        custodian="Pershing",
        columns={
            "ISIN": "isin",
            "Valuation Date": "valuation_date",
            "Quantity": "quantity",
            "Price": "price",
            "Currency": "currency",
        },
        date_format="%Y-%m-%d",
        thousands_sep=",",
    ),
    "Citi": CustodianFormat(
        custodian="Citi",
        columns={
            "Security ID": "isin",
            "Value Date": "valuation_date",
            "Qty": "quantity",
            "Unit Price": "price",
            "CCY": "currency",
        },
        date_format="%d/%m/%Y",
        decimal_sep=",",
        thousands_sep=".",
    ),
    "BNY": CustodianFormat(
        custodian="BNY",
        columns={
            "isin_code": "isin",
            "as_of": "valuation_date",
            "shares": "quantity",
            "px": "price",
            "ccy": "currency",
        },
        date_format="%Y%m%d",
    ),
}
