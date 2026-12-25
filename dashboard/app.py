
from pathlib import Path
from datetime import timedelta
import json

import numpy as np
import pandas as pd
import plotly.express as px
import streamlit as st


# ============================================================
# 1. PAGE CONFIGURATION
# ============================================================

st.set_page_config(
    page_title="Zippto | Night Owl Analytics",
    page_icon="🌙",
    layout="wide",
    initial_sidebar_state="expanded"
)

LAUNCH_DATE = pd.Timestamp("2026-09-28").date()

CITY_ALIASES = {
    "mumbai": "Mumbai",
    "bombay": "Mumbai",
    "bengaluru": "Bengaluru",
    "bangalore": "Bengaluru",
    "blr": "Bengaluru",
    "gurugram": "Gurugram",
    "gurgaon": "Gurugram",
    "hyderabad": "Hyderabad",
    "hyd": "Hyderabad"
}


# ============================================================
# 2. PROJECT PATHS
# ============================================================

PROJECT_DIR = Path(__file__).resolve().parents[1]

RAW_DIR = PROJECT_DIR / "data" / "raw"
PROCESSED_DIR = PROJECT_DIR / "data" / "processed"
REPORTS_DIR = PROJECT_DIR / "reports"

ORDERS_FILE = PROCESSED_DIR / "orders_delivered.csv"
ALL_ORDERS_FILE = PROCESSED_DIR / "orders_stage1.csv"

ASSIGNMENT_FILE = RAW_DIR / "experiment_assignment.csv"
RIDER_COST_FILE = RAW_DIR / "cost_rider_by_hour.csv"
COST_FILE = RAW_DIR / "cost_sheet.json"
STORE_FILE = RAW_DIR / "stores.csv"
CUSTOMER_FILE = RAW_DIR / "customers.csv"


# ============================================================
# 3. HELPER FUNCTIONS
# ============================================================

def clean_city(value):

    if pd.isna(value):
        return None

    value = str(value).strip()

    return CITY_ALIASES.get(
        value.lower(),
        value.title()
    )


def prepare_timestamps(df):

    df = df.copy()

    df["created_at_ist"] = pd.to_datetime(
        df["created_at_ist"],
        errors="coerce",
        utc=True
    ).dt.tz_convert("Asia/Kolkata")

    if df["created_at_ist"].isna().any():
        raise ValueError(
            "Some timestamps could not be converted to IST."
        )

    df["order_date"] = (
        df["created_at_ist"].dt.date
    )

    df["order_hour"] = (
        df["created_at_ist"].dt.hour
    )

    df["week_start"] = (
        df["created_at_ist"].dt.normalize()
        - pd.to_timedelta(
            df["created_at_ist"].dt.day_of_week,
            unit="D"
        )
    ).dt.date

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
# 4. LOAD DATA
# ============================================================

@st.cache_data(show_spinner="Loading Zippto data...")

def load_data():

    required_files = [
        ORDERS_FILE,
        ALL_ORDERS_FILE,
        ASSIGNMENT_FILE,
        RIDER_COST_FILE,
        COST_FILE,
        STORE_FILE,
        CUSTOMER_FILE
    ]

    missing_files = [
        str(path)
        for path in required_files
        if not path.exists()
    ]

    if missing_files:
        raise FileNotFoundError(
            "Missing files:\n" + "\n".join(missing_files)
        )

    # Load delivered orders
    orders = pd.read_csv(
        ORDERS_FILE,
        low_memory=False
    )

    # Load all cleaned orders, including refunds and cancellations
    all_orders = pd.read_csv(
        ALL_ORDERS_FILE,
        low_memory=False
    )

    # Load master data
    assignments = pd.read_csv(ASSIGNMENT_FILE)

    rider_costs = pd.read_csv(RIDER_COST_FILE)

    stores = pd.read_csv(STORE_FILE)

    customers = pd.read_csv(CUSTOMER_FILE)

    with open(COST_FILE, "r", encoding="utf-8") as file:
        cost_sheet = json.load(file)

    # --------------------------------------------------------
    # ORDER DATA
    # --------------------------------------------------------

    orders = prepare_timestamps(orders)
    all_orders = prepare_timestamps(all_orders)

    if "city_clean" not in orders.columns:
        orders["city_clean"] = orders["city"].apply(clean_city)
    else:
        orders["city_clean"] = orders["city_clean"].apply(clean_city)

    if "city_clean" not in all_orders.columns:
        all_orders["city_clean"] = (
            all_orders["city"].apply(clean_city)
        )
    else:
        all_orders["city_clean"] = (
            all_orders["city_clean"].apply(clean_city)
        )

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

    # --------------------------------------------------------
    # EXPERIMENT ASSIGNMENTS
    # --------------------------------------------------------

    assignments["assigned_at"] = pd.to_datetime(
        assignments["assigned_at"],
        errors="coerce"
    ).dt.date

    if assignments["customer_id"].duplicated().any():
        raise ValueError(
            "Duplicate customer experiment assignments found."
        )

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
        orders["experiment_group"].fillna("not_assigned")
    )

    # Historical orders cannot be attributed to experiment groups.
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
            "Missing rider cost for one or more order hours."
        )

    # --------------------------------------------------------
    # COST CALCULATIONS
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

    orders.loc[valid_delivery, "on_time"] = (
        orders.loc[
            valid_delivery, "delivered_minutes"
        ]
        <=
        orders.loc[
            valid_delivery, "promised_minutes"
        ]
    )

    # --------------------------------------------------------
    # STORE MASTER
    # --------------------------------------------------------

    stores["city_clean"] = (
        stores["city"].apply(clean_city)
    )

    stores["night_enabled"] = (
        stores["night_enabled"]
        .astype(str)
        .str.strip()
        .str.lower()
        .isin(["true", "1", "yes", "y"])
    )

    # --------------------------------------------------------
    # CUSTOMER MASTER
    # --------------------------------------------------------

    customers["city_clean"] = (
        customers["city"].apply(clean_city)
    )

    return (
        orders,
        all_orders,
        assignments,
        rider_costs,
        stores,
        customers,
        cost_sheet
    )


# ============================================================
# 5. LOAD APPLICATION DATA
# ============================================================

try:

    (
        orders,
        all_orders,
        assignments,
        rider_costs,
        stores,
        customers,
        cost_sheet
    ) = load_data()

except Exception as error:

    st.error(f"Unable to load data: {error}")
    st.stop()


# ============================================================
# 6. HEADER
# ============================================================

st.title("🌙 Zippto Night Owl Analytics")

st.caption(
    "Late-night delivery performance, customer behaviour "
    "and unit economics"
)

st.caption(
    "Data period: August–November 2026 | "
    "Night service launch: 28 September 2026"
)

st.divider()


# ============================================================
# 7. SIDEBAR FILTERS
# ============================================================

st.sidebar.title("Dashboard Filters")

city_options = sorted(
    orders["city_clean"].dropna().unique()
)

hour_options = [
    "Night (00-03)",
    "Shoulder (04-05, 22-23)",
    "Day (06-21)"
]

week_options = sorted(
    all_orders["week_start"].dropna().unique()
)

preferred_groups = [
    "pre_experiment",
    "control",
    "free_delivery",
    "not_assigned"
]

group_options = [
    group
    for group in preferred_groups
    if group in orders["experiment_group"].unique()
]

selected_cities = st.sidebar.multiselect(
    "Select City",
    city_options,
    default=city_options
)

selected_hours = st.sidebar.multiselect(
    "Select Hour Band",
    hour_options,
    default=hour_options
)

selected_weeks = st.sidebar.multiselect(
    "Select Week",
    week_options,
    default=week_options,
    format_func=lambda x: pd.Timestamp(x).strftime("%d %b %Y")
)

selected_groups = st.sidebar.multiselect(
    "Select Experiment Group",
    group_options,
    default=group_options
)

if (
    not selected_cities
    or not selected_hours
    or not selected_weeks
    or not selected_groups
):

    st.warning(
        "Please select at least one value in every filter."
    )

    st.stop()


# ============================================================
# 8. APPLY FILTERS
# ============================================================

filtered = orders[
    orders["city_clean"].isin(selected_cities)
    & orders["hour_band"].isin(selected_hours)
    & orders["week_start"].isin(selected_weeks)
    & orders["experiment_group"].isin(selected_groups)
].copy()

if filtered.empty:

    st.warning(
        "No orders found for the selected filters."
    )

    st.stop()


# ============================================================
# 9. SELECTED OPERATING DATES
# ============================================================

maximum_date = all_orders["order_date"].max()

selected_operating_dates = set()

for week in selected_weeks:

    week_start = pd.Timestamp(week).date()

    for offset in range(7):

        current_date = week_start + timedelta(days=offset)

        if (
            LAUNCH_DATE
            <= current_date
            <= maximum_date
        ):

            selected_operating_dates.add(current_date)

selected_operating_dates = sorted(
    selected_operating_dates
)


# ============================================================
# 10. NIGHT STORE COST CALCULATION
# ============================================================

night_cost_per_store = float(
    cost_sheet[
        "night_store_cost_per_store_per_night_inr"
    ]
)

night_stores = stores[
    stores["night_enabled"]
    & stores["city_clean"].isin(selected_cities)
].copy()

calendar = pd.DataFrame({
    "order_date": selected_operating_dates
})

store_night_calendar = night_stores[
    ["store_id", "city_clean"]
].merge(
    calendar,
    how="cross"
)

# Count actual night orders of every status.
# This is used to identify zero-order store-nights.

actual_night_activity = all_orders[
    all_orders["is_night"]
    & all_orders["order_date"].isin(
        selected_operating_dates
    )
    & all_orders["city_clean"].isin(
        selected_cities
    )
].copy()

store_night_activity = (
    actual_night_activity
    .groupby(["store_id", "order_date"])
    .size()
    .reset_index(name="orders_placed")
)

store_night_calendar = store_night_calendar.merge(
    store_night_activity,
    on=["store_id", "order_date"],
    how="left"
)

store_night_calendar["orders_placed"] = (
    store_night_calendar["orders_placed"]
    .fillna(0)
    .astype(int)
)

zero_order_store_nights = int(
    (store_night_calendar["orders_placed"] == 0).sum()
)

# Every enabled store incurs the operating cost every night.
store_cost_summary = (
    store_night_calendar
    .groupby("city_clean")
    .agg(
        night_enabled_stores=("store_id", "nunique"),
        store_nights=("store_id", "count"),
        zero_order_nights=(
            "orders_placed",
            lambda x: (x == 0).sum()
        )
    )
    .reset_index()
)
# Compare store-nights with no orders versus
# store-nights with no delivered orders.

delivered_activity = (
    orders[
        orders["is_night"]
        & orders["order_date"].isin(selected_operating_dates)
    ]
    .groupby(["store_id", "order_date"])
    .size()
    .reset_index(name="delivered_orders")
)

calendar_check = store_night_calendar.merge(
    delivered_activity,
    on=["store_id", "order_date"],
    how="left"
)

calendar_check["delivered_orders"] = (
    calendar_check["delivered_orders"].fillna(0)
)

print(
    "Store-nights with zero orders:",
    (calendar_check["orders_placed"] == 0).sum()
)

print(
    "Store-nights with zero delivered orders:",
    (calendar_check["delivered_orders"] == 0).sum()
)

store_cost_summary["night_store_cost"] = (
    store_cost_summary["store_nights"]
    * night_cost_per_store
)

# Delivered night orders are the denominator for allocating
# fixed store costs to the delivered-order economics.

company_night_orders = orders[
    orders["is_night"]
    & orders["order_date"].isin(
        selected_operating_dates
    )
    & orders["city_clean"].isin(
        selected_cities
    )
].copy()

company_order_counts = (
    company_night_orders
    .groupby("city_clean")["order_id"]
    .nunique()
)

store_cost_summary["company_night_orders"] = (
    store_cost_summary["city_clean"]
    .map(company_order_counts)
    .fillna(0)
    .astype(int)
)

store_cost_summary["fixed_cost_per_night_order"] = np.where(
    store_cost_summary["company_night_orders"] > 0,
    store_cost_summary["night_store_cost"]
    / store_cost_summary["company_night_orders"],
    0
)

store_cost_summary["unallocated_store_cost"] = np.where(
    store_cost_summary["company_night_orders"] == 0,
    store_cost_summary["night_store_cost"],
    0
)
# Cost allocation validation

with st.expander("Cost Allocation Validation"):

    st.write("Launch date:", LAUNCH_DATE)

    st.write(
        "Last date in cleaned dataset:",
        maximum_date
    )

    st.write(
        "Selected operating dates:",
        len(selected_operating_dates)
    )

    st.write(
        "First operating date:",
        min(selected_operating_dates)
        if selected_operating_dates else None
    )

    st.write(
        "Last operating date:",
        max(selected_operating_dates)
        if selected_operating_dates else None
    )

    st.write(
        "Night-enabled stores:",
        len(night_stores)
    )

    st.write(
        "Total store-night records:",
        len(store_night_calendar)
    )

    st.write(
        "Dashboard night-store cost:",
        store_cost_summary["night_store_cost"].sum()
    )

    st.dataframe(
        store_cost_summary,
        width="stretch",
        hide_index=True
    )
fixed_cost_lookup = dict(
    zip(
        store_cost_summary["city_clean"],
        store_cost_summary["fixed_cost_per_night_order"]
    )
)

# Add allocated fixed costs to the complete delivered dataset.
# This is the shared cost allocation used by all later sections.

orders["allocated_night_store_cost"] = 0.0

night_mask = (
    orders["is_night"]
    & orders["order_date"].isin(selected_operating_dates)
    & orders["city_clean"].isin(selected_cities)
)

orders.loc[
    night_mask,
    "allocated_night_store_cost"
] = (
    orders.loc[night_mask, "city_clean"]
    .map(fixed_cost_lookup)
    .fillna(0)
)

orders["fully_loaded_contribution"] = (
    orders["variable_contribution"]
    - orders["allocated_night_store_cost"]
)

# Update filtered data after cost allocation
filtered = orders[
    orders["city_clean"].isin(selected_cities)
    & orders["hour_band"].isin(selected_hours)
    & orders["week_start"].isin(selected_weeks)
    & orders["experiment_group"].isin(selected_groups)
].copy()

if filtered.empty:
    st.warning("No records found after applying the filters.")
    st.stop()


# ============================================================
# 11. KPI CALCULATIONS
# ============================================================

total_orders = filtered["order_id"].nunique()

total_gmv = filtered["gmv"].sum()

average_order_value = (
    total_gmv / total_orders
    if total_orders else 0
)

variable_contribution_per_order = (
    filtered["variable_contribution"].sum()
    / total_orders
    if total_orders else 0
)

fully_loaded_contribution_per_order = (
    filtered["fully_loaded_contribution"].sum()
    / total_orders
    if total_orders else 0
)

customer_orders = (
    filtered.groupby("customer_id")["order_id"]
    .nunique()
)

repeat_rate = (
    (customer_orders >= 2).mean() * 100
    if len(customer_orders) else 0
)

valid_delivery = filtered.dropna(
    subset=["delivered_minutes", "promised_minutes"]
)

on_time_percentage = (
    (
        valid_delivery["delivered_minutes"]
        <= valid_delivery["promised_minutes"]
    ).mean() * 100
    if len(valid_delivery) else 0
)

total_store_cost = store_cost_summary[
    "night_store_cost"
].sum()

allocated_store_cost = filtered[
    "allocated_night_store_cost"
].sum()

unallocated_store_cost = store_cost_summary[
    "unallocated_store_cost"
].sum()


# ============================================================
# 12. KPI DISPLAY
# ============================================================

st.subheader("Business Performance")

kpi_row1 = st.columns(3)

kpi_row1[0].metric(
    "Delivered Orders",
    f"{total_orders:,}"
)

kpi_row1[1].metric(
    "Total GMV",
    f"₹{total_gmv / 10_000_000:.2f} Cr"
)

kpi_row1[2].metric(
    "Average Order Value",
    f"₹{average_order_value:,.2f}"
)

kpi_row2 = st.columns(3)

kpi_row2[0].metric(
    "Fully Loaded Contribution / Order",
    f"₹{fully_loaded_contribution_per_order:,.2f}"
)

kpi_row2[1].metric(
    "Repeat Rate",
    f"{repeat_rate:.2f}%"
)

kpi_row2[2].metric(
    "On-time Delivery",
    f"{on_time_percentage:.2f}%"
)

st.caption(
    f"Variable contribution per order: ₹{variable_contribution_per_order:,.2f}"
)

st.caption(
    f"Total night-store cost: ₹{total_store_cost:,.2f} | "
    f"Cost allocated to filtered orders: ₹{allocated_store_cost:,.2f}"
)

st.caption(
    f"Zero-order store-nights included: "
    f"{zero_order_store_nights:,}"
)

if unallocated_store_cost > 0:

    st.warning(
        f"₹{unallocated_store_cost:,.2f} could not be allocated "
        "because no delivered night orders existed in the "
        "corresponding city and period."
    )

st.divider()


# ============================================================
# 13. WEEKLY ORDER TREND
# ============================================================

st.subheader("Weekly Order Trend")

weekly_data = (
    filtered
    .groupby("week_start")
    .agg(
        total_orders=("order_id", "nunique"),
        total_gmv=("gmv", "sum")
    )
    .reset_index()
    .sort_values("week_start")
)

fig_weekly = px.line(
    weekly_data,
    x="week_start",
    y="total_orders",
    markers=True,
    title="Delivered Orders by Week",
    labels={
        "week_start": "Week Starting",
        "total_orders": "Delivered Orders"
    }
)

fig_weekly.update_layout(
    hovermode="x unified"
)

st.plotly_chart(
    fig_weekly,
    width="stretch"
)


# ============================================================
# 14. CITY PERFORMANCE
# ============================================================

st.subheader("City Performance")

city_data = (
    filtered
    .groupby("city_clean")
    .agg(
        total_orders=("order_id", "nunique"),
        total_gmv=("gmv", "sum"),
        contribution=(
            "fully_loaded_contribution",
            "sum"
        )
    )
    .reset_index()
)

city_data["contribution_per_order"] = (
    city_data["contribution"]
    / city_data["total_orders"]
)

city_data = city_data.sort_values(
    "total_orders",
    ascending=False
)

fig_city = px.bar(
    city_data,
    x="city_clean",
    y="total_orders",
    color="city_clean",
    title="Delivered Orders by City",
    labels={
        "city_clean": "City",
        "total_orders": "Delivered Orders"
    }
)

st.plotly_chart(
    fig_city,
    width="stretch"
)

st.dataframe(
    city_data.round(2),
    width="stretch",
    hide_index=True
)


# ============================================================
# 15. CONTRIBUTION BY HOUR BAND
# ============================================================

st.subheader("Contribution Margin by Hour Band")

hour_order = [
    "Night (00-03)",
    "Shoulder (04-05, 22-23)",
    "Day (06-21)"
]

hour_data = (
    filtered
    .groupby("hour_band")
    .agg(
        total_orders=("order_id", "nunique"),
        total_variable_contribution=(
            "variable_contribution",
            "sum"
        ),
        allocated_store_cost=(
            "allocated_night_store_cost",
            "sum"
        ),
        total_contribution=(
            "fully_loaded_contribution",
            "sum"
        )
    )
    .reset_index()
)

hour_data["hour_band"] = pd.Categorical(
    hour_data["hour_band"],
    categories=hour_order,
    ordered=True
)

hour_data = hour_data.sort_values("hour_band")

hour_data["contribution_per_order"] = (
    hour_data["total_contribution"]
    / hour_data["total_orders"]
)

fig_hour = px.bar(
    hour_data,
    x="hour_band",
    y="contribution_per_order",
    color="hour_band",
    title="Fully Loaded Contribution per Order",
    labels={
        "hour_band": "Hour Band",
        "contribution_per_order": "Contribution (INR)"
    }
)

fig_hour.add_hline(
    y=0,
    line_dash="dash"
)

st.plotly_chart(
    fig_hour,
    width="stretch"
)

st.dataframe(
    hour_data.round(2),
    width="stretch",
    hide_index=True
)


# ============================================================
# 16. NIGHT STORE COST BREAKDOWN
# ============================================================

st.subheader("Night Store Operating Costs")

st.caption(
    "Every night-enabled store is charged ₹2,300 per operating night, "
    "including store-nights with no orders."
)

st.metric(
    "Total Night Store Cost",
    f"₹{total_store_cost:,.2f}"
)

st.dataframe(
    store_cost_summary.round(2),
    width="stretch",
    hide_index=True
)


# ============================================================
# 17. EXPERIMENT GROUP PERFORMANCE
# ============================================================

st.subheader("Night Experiment Performance")

if "Night (00-03)" not in selected_hours:

    st.info(
        "Select Night (00-03) in the hour-band filter "
        "to view experiment performance."
    )

else:

    # Customer-level assignment population.
    # Non-buyers remain in the denominator.

    assigned_population = assignments.merge(
        customers[
            ["customer_id", "city_clean"]
        ],
        on="customer_id",
        how="left",
        validate="one_to_one"
    )

    assigned_population = assigned_population[
        assigned_population["assigned_at"].notna()
        & (assigned_population["assigned_at"] >= LAUNCH_DATE)
        & assigned_population["city_clean"].isin(selected_cities)
        & assigned_population["experiment_group"].isin(
            ["control", "free_delivery"]
        )
        & assigned_population["experiment_group"].isin(
            selected_groups
        )
    ].copy()

    assigned_counts = (
        assigned_population
        .groupby("experiment_group")
        ["customer_id"]
        .nunique()
        .reset_index(name="assigned_users")
    )

    # Only post-assignment night orders are experiment outcomes.

    experiment_orders = orders[
        orders["is_night"]
        & (orders["order_date"] >= LAUNCH_DATE)
        & orders["assigned_at"].notna()
        & (orders["order_date"] >= orders["assigned_at"])
        & orders["experiment_group"].isin(
            ["control", "free_delivery"]
        )
        & orders["experiment_group"].isin(selected_groups)
        & orders["city_clean"].isin(selected_cities)
        & orders["week_start"].isin(selected_weeks)
    ].copy()

    if not assigned_counts.empty:

        # IMPORTANT:
        # fully_loaded_contribution was created on the main
        # orders DataFrame before this subset was created.
        # It therefore exists in experiment_orders.

        experiment_metrics = (
            experiment_orders
            .groupby("experiment_group")
            .agg(
                night_orders=("order_id", "nunique"),
                night_buyers=("customer_id", "nunique"),
                total_gmv=("gmv", "sum"),
                total_variable_contribution=(
                    "variable_contribution",
                    "sum"
                ),
                total_fully_loaded_contribution=(
                    "fully_loaded_contribution",
                    "sum"
                )
            )
            .reset_index()
        )

        experiment_data = assigned_counts.merge(
            experiment_metrics,
            on="experiment_group",
            how="left"
        )

        numeric_columns = [
            "night_orders",
            "night_buyers",
            "total_gmv",
            "total_variable_contribution",
            "total_fully_loaded_contribution"
        ]

        experiment_data[numeric_columns] = (
            experiment_data[numeric_columns].fillna(0)
        )

        experiment_data["conversion_rate_pct"] = (
            100.0
            * experiment_data["night_buyers"]
            / experiment_data["assigned_users"]
        )

        experiment_data["orders_per_assigned_user"] = (
            experiment_data["night_orders"]
            / experiment_data["assigned_users"]
        )

        experiment_data["night_aov"] = np.where(
            experiment_data["night_orders"] > 0,
            experiment_data["total_gmv"]
            / experiment_data["night_orders"],
            np.nan
        )

        experiment_data["variable_contribution_per_user"] = (
            experiment_data["total_variable_contribution"]
            / experiment_data["assigned_users"]
        )

        experiment_data["fully_loaded_contribution_per_user"] = (
            experiment_data["total_fully_loaded_contribution"]
            / experiment_data["assigned_users"]
        )

        st.dataframe(
            experiment_data.round(4),
            width="stretch",
            hide_index=True
        )

        st.caption(
            "Assigned-user denominators include non-buyers. "
            "Historical orders are excluded. Store costs are "
            "allocated using the full company night-order pool, "
            "not just the selected experiment group."
        )

    else:

        st.info(
            "No assigned customers match the selected filters."
        )


# ============================================================
# 18. ORDER-LEVEL DRILL-DOWN
# ============================================================

st.divider()

st.subheader("Order-Level Details")

detail_columns = [
    "order_id",
    "customer_id",
    "store_id",
    "rider_id",
    "city_clean",
    "created_at_ist",
    "order_date",
    "order_hour",
    "hour_band",
    "experiment_group",
    "gmv",
    "discount",
    "delivery_fee",
    "net_revenue",
    "rider_cost_per_order",
    "variable_contribution",
    "allocated_night_store_cost",
    "fully_loaded_contribution",
    "delivered_minutes",
    "promised_minutes"
]

detail_columns = [
    column
    for column in detail_columns
    if column in filtered.columns
]

with st.expander("View filtered order records"):

    search_term = st.text_input(
        "Search by Order ID or Customer ID"
    )

    display_limit = st.selectbox(
        "Maximum rows",
        [100, 250, 500, 1000, 5000],
        index=1
    )

    detail_data = filtered.copy()

    if search_term.strip():

        term = search_term.strip()

        matches_order = (
            detail_data["order_id"]
            .astype(str)
            .str.contains(term, case=False, na=False)
        )

        matches_customer = (
            detail_data["customer_id"]
            .astype(str)
            .str.contains(term, case=False, na=False)
        )

        detail_data = detail_data[
            matches_order | matches_customer
        ]

    st.write(
        f"Matching orders: {len(detail_data):,}"
    )

    st.dataframe(
        detail_data[detail_columns].head(display_limit),
        width="stretch",
        hide_index=True
    )

    csv_data = detail_data[detail_columns].to_csv(
        index=False
    ).encode("utf-8")

    st.download_button(
        "Download filtered orders CSV",
        data=csv_data,
        file_name="zippto_filtered_orders.csv",
        mime="text/csv"
    )


# ============================================================
# 19. FOOTER
# ============================================================

st.divider()

st.caption(
    "Zippto Night Owl Analytics | Data Analyst (Gen AI) Project"
)

st.caption(
    "Financial calculations follow the supplied cost sheet. "
    "Night-store costs include all operating store-nights, "
    "including zero-order store-nights."
)
