"""Compensation analytics endpoints.

These are the questions the product exists to answer: what does the
organisation spend on pay, how is pay distributed, and who sits outside their
band. Every figure is reported in USD minor units so countries can be compared.

All aggregation happens in SQL. The router divides the scaled comparison
values back to USD minor units once, here, at the boundary.
"""

from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app import queries
from app.db import get_session
from app.enums import GroupDimension
from app.schemas import (
    BandOutlier,
    BandOutliers,
    Distribution,
    DistributionGroup,
    OrganisationOverview,
)

router = APIRouter(prefix="/api/analytics", tags=["analytics"])

DEFAULT_OUTLIER_LIMIT = 50


def _to_usd_minor(scaled: float | int | None) -> int:
    """Bring a scaled SQL comparison value back to USD minor units.

    Rounding happens here and only here - once, at the end of the calculation,
    rather than per row.
    """
    if not scaled:
        return 0
    return round(scaled / queries.USD_COMPARISON_SCALE)


@router.get("/overview", response_model=OrganisationOverview)
def overview(
    as_of: date | None = None,
    session: Session = Depends(get_session),
) -> OrganisationOverview:
    """Headline pay figures for the whole organisation."""
    effective_date = as_of or date.today()
    result = queries.organisation_overview(session, effective_date)

    return OrganisationOverview(
        as_of=effective_date,
        employee_count=result["employee_count"],
        total_payroll_usd_minor=_to_usd_minor(result["total_scaled"]),
        median_salary_usd_minor=_to_usd_minor(result["median_scaled"]),
        average_salary_usd_minor=_to_usd_minor(result["average_scaled"]),
        country_count=result["country_count"],
        currency_count=result["currency_count"],
    )


@router.get("/distribution", response_model=Distribution)
def distribution(
    dimension: GroupDimension = GroupDimension.DEPARTMENT,
    as_of: date | None = None,
    session: Session = Depends(get_session),
) -> Distribution:
    """Headcount, payroll and pay percentiles grouped by one dimension.

    Percentiles use the nearest-rank definition, so every figure reported is a
    salary somebody is actually paid rather than an interpolated value.
    """
    effective_date = as_of or date.today()
    rows = queries.distribution(session, effective_date, dimension.value)

    return Distribution(
        as_of=effective_date,
        dimension=dimension,
        groups=[
            DistributionGroup(
                key=row.group_key,
                headcount=row.headcount,
                total_usd_minor=_to_usd_minor(row.total),
                p25_usd_minor=_to_usd_minor(row.p25),
                median_usd_minor=_to_usd_minor(row.p50),
                p75_usd_minor=_to_usd_minor(row.p75),
            )
            for row in rows
        ],
    )


@router.get("/outliers", response_model=BandOutliers)
def outliers(
    limit: int = Query(default=DEFAULT_OUTLIER_LIMIT, ge=1, le=500),
    as_of: date | None = None,
    session: Session = Depends(get_session),
) -> BandOutliers:
    """Employees paid outside the P10-P90 band for their department and level.

    Ordered by distance from the band, so the cases worth acting on come first.
    """
    effective_date = as_of or date.today()
    rows = queries.band_outliers(session, effective_date, limit)

    return BandOutliers(
        as_of=effective_date,
        items=[
            BandOutlier(
                employee_code=row.employee_code,
                full_name=f"{row.first_name} {row.last_name}",
                department=row.department,
                level=row.level,
                amount_minor=row.amount_minor,
                currency_code=row.currency_code,
                usd_amount_minor=_to_usd_minor(row.usd_value),
                band_low_usd_minor=_to_usd_minor(row.band_low),
                band_high_usd_minor=_to_usd_minor(row.band_high),
                position=row.position,
                deviation_usd_minor=_to_usd_minor(row.deviation),
            )
            for row in rows
        ],
    )
