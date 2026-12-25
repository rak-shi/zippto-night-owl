
from pathlib import Path
from io import BytesIO
from urllib.request import Request, urlopen
from zipfile import ZipFile
import json

import numpy as np
import pandas as pd


# ============================================================
# CONFIGURATION
# ============================================================

DATASET_URL = (
    "https://d2ufls9ug2ki79.cloudfront.net/uploaded/"
    "1797833337810-zippto_night_owl_v1.1.zip"
)

ZIP_NAME = "1797833337810-zippto_night_owl_v1.1.zip"

LAUNCH_DATE = pd.Timestamp("2026-09-28").date()


# ============================================================
# DOWNLOAD OFFICIAL DATASET
# ============================================================

def get_dataset_bytes():

    project_dir = Path(__file__).resolve().parents[1]

    local_zip = (
        project_dir / "data" / "raw" / ZIP_NAME
    )

    # Use the local assessment ZIP when available
    if local_zip.exists():

        print("Using local assessment ZIP.")

        return local_zip.read_bytes()

    # Otherwise download the official assessment dataset
    print("Downloading official Zippto dataset...")

    request = Request(
        DATASET_URL,
        headers={
            "User-Agent": "Mozilla/5.0"
        }
    )

    with urlopen(request, timeout=120) as response:

        data = response.read()

    if not data:
        raise ValueError("Downloaded dataset is empty.")

    print("Dataset downloaded successfully.")

    return data


# ============================================================
# READ ZIP FILES
# ============================================================

def read_dataset():

    dataset_bytes = get_dataset_bytes()

    with ZipFile(BytesIO(dataset_bytes)) as archive:

        required_files = [
            "orders.csv",
            "customers.csv",
            "stores.csv",
            "riders.csv",
            "experiment_assignment.csv",
            "cost_rider_by_hour.csv",
            "cost_sheet.json"
        ]

        missing = [
            name
            for name in required_files
            if name not in archive.namelist()
        ]

        if missing:
            raise FileNotFoundError(
                f"Missing dataset files: {missing}"
            )

        tables = {}

        for filename in required_files:

            if filename.endswith(".json"):

                tables[filename] = json.loads(
                    archive.read(filename).decode("utf-8")
                )

            else:

                tables[filename] = pd.read_csv(
                    BytesIO(archive.read(filename)),
                    low_memory=False
                )

    return tables


# ============================================================
# CITY STANDARDISATION
# ============================================================

def standardise_city_using_store_master(
    orders,
    stores
):

    store_lookup = (
        stores.drop_duplicates(
            subset="store_id"
        )
        .set_index("store_id")["city"]
    )

    orders = orders.copy()

    orders["city_clean"] = (
        orders["store_id"].map(store_lookup)
    )

    return orders


# ============================================================
# UTC AND IST TIMESTAMP CLEANING
# ============================================================

def convert_timestamps(orders):

    orders = orders.copy()

    source = (
        orders["source_system"]
        .astype("string")
        .str.strip()
        .str.lower()
    )

    legacy_mask = source.eq("legacy_pos").fillna(False)

    app_mask = source.eq("app").fillna(False)

    unknown_mask = ~(legacy_mask | app_mask)

    if unknown_mask.any():

        raise ValueError(
            "Unexpected source_system values found: "
            f"{source[unknown_mask].unique().tolist()}"
        )

    orders["created_at_ist"] = pd.Series(
        pd.NaT,
        index=orders.index,
        dtype="datetime64[ns, Asia/Kolkata]"
    )

    # Legacy POS timestamps are UTC
    legacy_utc = pd.to_datetime(
        orders.loc[
            legacy_mask,
            "created_at"
        ],
        errors="coerce",
        utc=True
    )

    orders.loc[
        legacy_mask,
        "created_at_ist"
    ] = (
        legacy_utc.dt.tz_convert(
            "Asia/Kolkata"
        ).array
    )

    # App timestamps are already local IST
    app_local = pd.to_datetime(
        orders.loc[
            app_mask,
            "created_at"
        ],
        format="%Y-%m-%d %H:%M:%S",
        errors="coerce"
    )

    orders.loc[
        app_mask,
        "created_at_ist"
    ] = (
        app_local.dt.tz_localize(
            "Asia/Kolkata"
        ).array
    )

    invalid = (
        orders["created_at"].notna()
        & orders["created_at_ist"].isna()
    )

    if invalid.any():

        raise ValueError(
            f"{invalid.sum()} timestamps failed conversion."
        )

    return orders


# ============================================================
# ORDER DEDUPLICATION AND TEST ORDER REMOVAL
# ============================================================

def clean_orders(orders, stores):

    orders = orders.copy()

    raw_rows = len(orders)

    exact_duplicates = int(
        orders.duplicated().sum()
    )

    # Convert timestamps
    orders = convert_timestamps(orders)

    # Standardise cities using store master
    orders = standardise_city_using_store_master(
        orders,
        stores
    )

    # Deduplicate by order_id, keeping first occurrence
    orders_deduplicated = (
        orders.drop_duplicates(
            subset="order_id",
            keep="first"
        ).copy()
    )

    duplicates_removed = (
        raw_rows - len(orders_deduplicated)
    )

    # Remove test orders
    test_mask = (
        orders_deduplicated["is_test"]
        .astype("string")
        .str.strip()
        .str.lower()
        .isin(["true", "1", "yes", "y"])
    )

    orders_no_test = (
        orders_deduplicated.loc[
            ~test_mask
        ].copy()
    )

    # Keep only delivered orders for delivered-order analysis
    orders_delivered = (
        orders_no_test.loc[
            orders_no_test["status"]
            .astype(str)
            .str.upper()
            .eq("DELIVERED")
        ].copy()
    )

    # Data integrity validation
    if not orders_no_test["order_id"].is_unique:

        raise ValueError(
            "Duplicate order IDs remain after cleaning."
        )

    audit = {
        "raw_rows": raw_rows,
        "exact_duplicate_rows": exact_duplicates,
        "duplicate_order_rows_removed": duplicates_removed,
        "test_orders_removed": int(test_mask.sum()),
        "cleaned_rows": len(orders_no_test),
        "delivered_orders": len(orders_delivered),
        "refund_rows_preserved": int(
            (
                pd.to_numeric(
                    orders_no_test["gmv"],
                    errors="coerce"
                ) < 0
            ).sum()
        ),
        "unmapped_cities": int(
            orders_no_test["city_clean"].isna().sum()
        )
    }

    return (
        orders_no_test,
        orders_delivered,
        audit
    )


# ============================================================
# ADD DATE AND HOUR DIMENSIONS
# ============================================================

def add_time_dimensions(df):

    df = df.copy()

    local_time = df["created_at_ist"]

    df["order_date"] = local_time.dt.date

    df["order_hour"] = local_time.dt.hour

    df["week_start"] = (
        local_time.dt.normalize()
        - pd.to_timedelta(
            local_time.dt.day_of_week,
            unit="D"
        )
    ).dt.date

    # Night = 00:00 to before 04:00 IST
    df["is_night"] = (
        df["order_hour"].between(0, 3)
    )

    conditions = [
        df["order_hour"].between(0, 3),
        df["order_hour"].isin([4, 5, 22, 23])
    ]

    choices = [
        "Night (00-03)",
        "Shoulder (04-05, 22-23)"
    ]

    df["hour_band"] = np.select(
        conditions,
        choices,
        default="Day (06-21)"
    )

    return df


# ============================================================
# COMPLETE DASHBOARD DATA PIPELINE
# ============================================================

def load_assessment_data():

    tables = read_dataset()

    orders_raw = tables["orders.csv"]

    customers = tables["customers.csv"]

    stores = tables["stores.csv"]

    riders = tables["riders.csv"]

    assignments = tables[
        "experiment_assignment.csv"
    ]

    rider_costs = tables[
        "cost_rider_by_hour.csv"
    ]

    cost_sheet = tables["cost_sheet.json"]

    # --------------------------------------------------------
    # CLEAN ORDERS
    # --------------------------------------------------------

    orders_stage1, orders_delivered, audit = (
        clean_orders(
            orders_raw,
            stores
        )
    )

    # --------------------------------------------------------
    # DERIVE TIME DIMENSIONS
    # --------------------------------------------------------

    orders_stage1 = add_time_dimensions(
        orders_stage1
    )

    orders = add_time_dimensions(
        orders_delivered
    )

    # --------------------------------------------------------
    # CLEAN ASSIGNMENT DATA
    # --------------------------------------------------------

    assignments = assignments.copy()

    assignments["assigned_at"] = pd.to_datetime(
        assignments["assigned_at"],
        errors="coerce"
    ).dt.date

    if assignments["customer_id"].duplicated().any():

        raise ValueError(
            "Duplicate customer experiment assignments found."
        )

    # --------------------------------------------------------
    # ATTACH EXPERIMENT GROUPS
    # --------------------------------------------------------

    orders = orders.merge(
        assignments[
            [
                "customer_id",
                "experiment_group",
                "assigned_at"
            ]
        ],
        on="customer_id",
        how="left",
        validate="many_to_one"
    )

    orders["experiment_group"] = (
        orders["experiment_group"]
        .fillna("not_assigned")
    )

    pre_experiment = (
        orders["order_date"] < LAUNCH_DATE
    )

    before_assignment = (
        orders["assigned_at"].notna()
        & (
            orders["order_date"]
            < orders["assigned_at"]
        )
    )

    orders.loc[
        pre_experiment | before_assignment,
        "experiment_group"
    ] = "pre_experiment"

    # --------------------------------------------------------
    # NUMERIC COLUMNS
    # --------------------------------------------------------

    financial_columns = [
        "gmv",
        "discount",
        "delivery_fee",
        "promised_minutes",
        "delivered_minutes"
    ]

    for column in financial_columns:

        orders[column] = pd.to_numeric(
            orders[column],
            errors="coerce"
        )

        orders_stage1[column] = pd.to_numeric(
            orders_stage1[column],
            errors="coerce"
        )

    # --------------------------------------------------------
    # RIDER COSTS
    # --------------------------------------------------------

    rider_costs["hour"] = pd.to_numeric(
        rider_costs["hour"],
        errors="coerce"
    )

    rider_costs["rider_cost_per_order"] = pd.to_numeric(
        rider_costs["rider_cost_per_order"],
        errors="coerce"
    )

    orders = orders.merge(
        rider_costs[
            ["hour", "rider_cost_per_order"]
        ],
        left_on="order_hour",
        right_on="hour",
        how="left",
        validate="many_to_one"
    )

    if orders["rider_cost_per_order"].isna().any():

        raise ValueError(
            "Some delivered orders have missing rider costs."
        )

    # --------------------------------------------------------
    # UNIT ECONOMICS
    # --------------------------------------------------------

    gross_margin = float(
        cost_sheet["gross_margin_on_goods"]
    )

    packaging_cost = float(
        cost_sheet["packaging_cost_per_order"]
    )

    orders["net_revenue"] = (
        gross_margin
        * (orders["gmv"] - orders["discount"])
        + orders["delivery_fee"]
    )

    orders["variable_contribution"] = (
        orders["net_revenue"]
        - orders["rider_cost_per_order"]
        - packaging_cost
    )

    # --------------------------------------------------------
    # ON-TIME DELIVERY
    # --------------------------------------------------------

    valid_delivery = (
        orders["delivered_minutes"].notna()
        & orders["promised_minutes"].notna()
    )

    orders["on_time"] = pd.Series(
        pd.NA,
        index=orders.index,
        dtype="boolean"
    )

    orders.loc[
        valid_delivery,
        "on_time"
    ] = (
        orders.loc[
            valid_delivery,
            "delivered_minutes"
        ]
        <= orders.loc[
            valid_delivery,
            "promised_minutes"
        ]
    )

    # --------------------------------------------------------
    # CLEAN STORE AND CUSTOMER DIMENSIONS
    # --------------------------------------------------------

    stores = stores.copy()

    stores["city_clean"] = (
        stores["city"]
        .astype("string")
        .str.strip()
        .str.title()
    )

    stores["night_enabled"] = (
        stores["night_enabled"]
        .astype(str)
        .str.strip()
        .str.lower()
        .isin(["true", "1", "yes", "y"])
    )

    customers = customers.copy()

    customers["city_clean"] = (
        customers["city"]
        .astype("string")
        .str.strip()
        .str.title()
    )

    print("Zippto data pipeline completed.")
    print("Raw rows:", audit["raw_rows"])
    print("Duplicate rows removed:",
          audit["duplicate_order_rows_removed"])
    print("Test orders removed:",
          audit["test_orders_removed"])
    print("Cleaned rows:", audit["cleaned_rows"])
    print("Delivered orders:", audit["delivered_orders"])

    return (
        orders,
        orders_stage1,
        assignments,
        rider_costs,
        stores,
        customers,
        cost_sheet
    )
