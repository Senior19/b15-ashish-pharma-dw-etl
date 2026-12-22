###############################################################################
# Script Name: cleansing.py
# Objective: Applies reusable cleansing rules to HCP and product source records.
# Created by: Ashish Kumar Jha
# Created date: 2026-12-19
# Modified date: 2026-12-21
# Modified by: Ashish Kumar Jha
# Comments: Normalizes text and assigns specification-approved defaults.
###############################################################################
# Pseudocode:
# 1. Collapse repeated whitespace and trim source text values.
# 2. Standardize HCP identifiers, names, NPI, specialty, city, territory, and tier.
# 3. Validate and lowercase email addresses; use the unknown email default if invalid.
# 4. Parse source timestamps into database-ready date-time values.
# 5. Standardize product ID, brand, therapeutic area, price, rebate, and launch date.
###############################################################################
###############################################################################
# Step 1: Import regular-expression and date utilities used by cleansing functions.
###############################################################################
import re
from datetime import datetime, date
from decimal import Decimal, InvalidOperation
###############################################################################
# Step 2: Define the email syntax rule used to validate HCP email values.
###############################################################################
EMAIL_RE = re.compile(r"^[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+$")
###############################################################################
# Step 3: Trim and collapse whitespace consistently across source strings.
###############################################################################
def text(v): return re.sub(r"\s+"," ",str(v or "")).strip()
###############################################################################
# Step 4: Apply title casing and a supplied default for empty values.
###############################################################################
def title(v,default):
    v=text(v)
    return re.sub(r"[.,;:]+$","",v.title()).strip() if v else default
###############################################################################
# Step 5: Lowercase and validate email; substitute the approved default when invalid.
###############################################################################
def email(v):
    v=text(v).lower()
    return v if EMAIL_RE.fullmatch(v) else "not_provided@unknown.com"
###############################################################################
# Step 6: Map one raw HCP row to the cleansed dimension attributes and parsed timestamps.
###############################################################################
def hcp(r):
    hcp_id = text(r.get('hcp_id')).upper()
    if not hcp_id:
        raise ValueError("hcp_id must not be empty")

    created_date = datetime.strptime(
        text(r["created_date"]), "%Y-%m-%d %H:%M:%S"
    )
    modified_date = datetime.strptime(
        text(r["modified_date"]), "%Y-%m-%d %H:%M:%S"
    )
    if modified_date < created_date:
        raise ValueError(f"modified_date precedes created_date for {hcp_id}")

    return dict(
        hcp_id=hcp_id,
        npi=text(r.get("npi")).upper() or "UNKNOWN",
        full_name=title(r.get("full_name"), "Unknown"),
        specialty=text(r.get("specialty")).upper() or "GENERAL PRACTICE",
        clinic_city=title(r.get("clinic_city"), "Unknown"),
        territory_code=text(r.get("territory_code")).upper() or "UNASSIGNED",
        tier=title(r.get("tier"), "Standard"),
        email=email(r.get("email")),
        created_date=created_date,
        modified_date=modified_date,
    )
###############################################################################
# Step 7: Map one raw product row, validate price, default rebate, and derive launch year.
###############################################################################
def product(r):
    product_id = text(r.get("product_id")).upper()
    if not product_id:
        raise ValueError("product_id must not be empty")

    try:
        launch_date = date.fromisoformat(text(r["launch_date"]))
        price = Decimal(text(r["unit_price"]))
        rebate = Decimal(text(r.get("rebate_pct")) or "0")
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise ValueError(f"Invalid numeric or date value for product {product_id}") from exc

    if not price.is_finite() or price <= 0:
        raise ValueError(f"unit_price must be a positive finite number for {product_id}")
    if not rebate.is_finite() or not Decimal("0") <= rebate <= Decimal("100"):
        raise ValueError(f"rebate_pct must be between 0 and 100 for {product_id}")

    return dict(
        product_id=product_id,
        brand_name=title(r.get("brand_name"), "Unknown"),
        therapeutic_area=text(r.get("therapeutic_area")).upper() or "UNKNOWN",
        unit_price=price,
        rebate_pct=rebate,
        launch_date=launch_date,
        launch_year=launch_date.year,
    )








