"""Fixed taxonomies.

Held as enums validated at the API boundary rather than as lookup tables,
because these sets are defined by the organisation and do not change through
the product. Adding a department is a code change, which is the honest
representation of how it actually happens.
"""

from enum import StrEnum


class Department(StrEnum):
    ENGINEERING = "Engineering"
    PRODUCT = "Product"
    DESIGN = "Design"
    SALES = "Sales"
    MARKETING = "Marketing"
    FINANCE = "Finance"
    PEOPLE = "People"
    SUPPORT = "Support"
    OPERATIONS = "Operations"
    LEGAL = "Legal"


class Level(StrEnum):
    L1 = "L1"
    L2 = "L2"
    L3 = "L3"
    L4 = "L4"
    L5 = "L5"
    L6 = "L6"


class SalaryChangeReason(StrEnum):
    INITIAL = "initial"
    ANNUAL_REVIEW = "annual_review"
    PROMOTION = "promotion"
    MARKET_ADJUSTMENT = "market_adjustment"
    RELOCATION = "relocation"
