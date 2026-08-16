"""Metadata for the user interface.

The UI populates its filter and form controls from here rather than carrying
its own copies of the taxonomies, so the two cannot drift apart.
"""

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db import get_session
from app.enums import Department, Level, SalaryChangeReason
from app.models import Currency, Employee
from app.schemas import CurrencyOut, Meta

router = APIRouter(prefix="/api/meta", tags=["meta"])


@router.get("", response_model=Meta)
def meta(session: Session = Depends(get_session)) -> Meta:
    """Taxonomies and configured currencies.

    Departments, levels and reasons come from the enums; countries are derived
    from the data, because listing every country an organisation does not
    operate in would make the filter useless.
    """
    currencies = session.scalars(select(Currency).order_by(Currency.code)).all()
    countries = session.scalars(
        select(func.distinct(Employee.country_code)).order_by(Employee.country_code)
    ).all()

    return Meta(
        departments=[member.value for member in Department],
        levels=[member.value for member in Level],
        reasons=[member.value for member in SalaryChangeReason],
        countries=list(countries),
        currencies=[
            CurrencyOut(
                code=currency.code,
                name=currency.name,
                minor_unit_exponent=currency.minor_unit_exponent,
            )
            for currency in currencies
        ],
    )
