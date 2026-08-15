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


class GroupDimension(StrEnum):
    """Dimensions a pay distribution can be grouped by."""

    DEPARTMENT = "department"
    LEVEL = "level"
    COUNTRY = "country"


class SortKey(StrEnum):
    """Permitted sort orders for the employee list.

    An enum rather than a free-text parameter: sort keys map to column
    expressions through a lookup, so a user-supplied string never reaches SQL.
    """

    NAME_ASC = "name_asc"
    NAME_DESC = "name_desc"
    CODE_ASC = "code_asc"
    CODE_DESC = "code_desc"
    DEPARTMENT_ASC = "department_asc"
    DEPARTMENT_DESC = "department_desc"
    HIRE_DATE_ASC = "hire_date_asc"
    HIRE_DATE_DESC = "hire_date_desc"
    SALARY_ASC = "salary_asc"
    SALARY_DESC = "salary_desc"


class SalaryChangeReason(StrEnum):
    INITIAL = "initial"
    ANNUAL_REVIEW = "annual_review"
    PROMOTION = "promotion"
    MARKET_ADJUSTMENT = "market_adjustment"
    RELOCATION = "relocation"
