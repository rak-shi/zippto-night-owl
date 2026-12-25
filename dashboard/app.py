
from pathlib import Path
from datetime import timedelta

import numpy as np
import pandas as pd
import plotly.express as px
import streamlit as st



import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))
from src.data_pipeline import load_assessment_data
# ============================================================
# 1. APPLICATION CONFIGURATION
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


def clean_city(value):
    if pd.isna(value):
        return None

    value = str(value).strip()

    return CITY_ALIASES.get(
        value.lower(),
        value.title()
    )


# ============================================================
# 2. LOAD OFFICIAL ASSESSMENT DATA
# ============================================================

@st.cache_data(
    ttl=86400,
    show_spinner="Loading and preparing Zippto dataset..."
)
def load_data():

    return load_assessment_data()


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

    st.error("Unable to load the Zippto assessment dataset.")

    st.exception(error)

    st.stop()


# Work on copies so that Streamlit reruns do not mutate
# the cached source data.

orders = orders.copy()
all_orders = all_orders.copy()
assignments = assignments.copy()
stores = stores.copy()
customers = customers.copy()


# ============================================================
# 3. VALIDATE DATA
# ============================================================

required_order_columns = [
    "order_id",
    "customer_id",
    "store_id",
    "city_clean",
    "created_at_ist",
    "order_date",
    "order_hour",
    "week_start",
    "hour_band",
    "is_night",
    "gmv",
    "discount",
    "delivery_fee",
    "rider_cost_per_order",
    "variable_contribution",
    "experiment_group",
    "assigned_at"
]

missing_columns = [
    column
    for column in required_order_columns
    if column not in orders.columns
]

if missing_columns:

    st.error(
        f"Missing required order columns: {missing_columns}"
    )

    st.stop()


if not orders["order_id"].is_unique:

    st.error("Duplicate order IDs exist in the delivered dataset.")

    st.stop()


if "night_enabled" not in stores.columns:

    st.error("Night-enabled store information is missing.")

    st.stop()


# Standardise customer and store city names

customers["city_clean"] = (
    customers["city"].apply(clean_city)
)

stores["city_clean"] = (
    stores["city"].apply(clean_city)
)


# ============================================================
# 4. HEADER
# ============================================================

st.title("🌙 Zippto Night Owl Analytics")

st.markdown(
    "Late-night delivery performance, customer behaviour "
    "and unit economics."
)

st.caption(
    "Data period: August–November 2026 | "
    "Night service launched: 28 September 2026"
)

st.divider()


# ============================================================
# 5. SIDEBAR FILTERS
# ============================================================

st.sidebar.title("Dashboard Filters")

st.sidebar.caption(
    "Choose the city, time period and experiment group "
    "to explore performance."
)

city_options = sorted(
    orders["city_clean"].dropna().unique().tolist()
)

hour_options = [
    "Night (00-03)",
    "Shoulder (04-05, 22-23)",
    "Day (06-21)"
]

# Use the complete cleaned dataset for week options.
# This retains the final partial week even when it has
# no delivered orders.

week_options = sorted(
    all_orders["week_start"].dropna().unique().tolist()
)

group_priority = [
    "pre_experiment",
    "control",
    "free_delivery",
    "not_assigned"
]

group_options = [
    group
    for group in group_priority
    if group in orders["experiment_group"].unique()
]

selected_cities = st.sidebar.multiselect(
    "Select City",
    options=city_options,
    default=city_options
)

selected_hours = st.sidebar.multiselect(
    "Select Hour Band",
    options=hour_options,
    default=hour_options
)

selected_weeks = st.sidebar.multiselect(
    "Select Week",
    options=week_options,
    default=week_options,
    format_func=lambda value: pd.Timestamp(
        value
    ).strftime("%d %b %Y")
)

selected_groups = st.sidebar.multiselect(
    "Select Experiment Group",
    options=group_options,
    default=group_options
)

if (
    not selected_cities
    or not selected_hours
    or not selected_weeks
    or not selected_groups
):

    st.warning(
        "Please select at least one option in each filter."
    )

    st.stop()


# ============================================================
# 6. CREATE SELECTED OPERATING DATE RANGE
# ============================================================

maximum_data_date = max(
    all_orders["order_date"].dropna()
)

selected_operating_dates = set()

for week in selected_weeks:

    week_start = pd.Timestamp(week).date()

    for offset in range(7):

        current_date = (
            week_start + timedelta(days=offset)
        )

        if (
            LAUNCH_DATE
            <= current_date
            <= maximum_data_date
        ):

            selected_operating_dates.add(
                current_date
            )

selected_operating_dates = sorted(
    selected_operating_dates
)

if not selected_operating_dates:

    st.warning(
        "The selected weeks do not contain any "
        "night-service operating dates."
    )

    st.stop()


# ============================================================
# 7. PREPARE NIGHT-ENABLED STORES
# ============================================================

night_store_cost_per_night = float(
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


# Every enabled store is paired with every selected
# operating night, even when there were no orders.

store_night_calendar = night_stores[
    ["store_id", "city_clean"]
].merge(
    calendar,
    how="cross"
)


# ============================================================
# 8. VALIDATE STORE-NIGHT ACTIVITY
# ============================================================

actual_night_activity = all_orders[
    all_orders["is_night"]
    & all_orders["order_date"].isin(
        selected_operating_dates
    )
    & all_orders["city_clean"].isin(
        selected_cities
    )
    & (
        all_orders["status"]
        .astype(str)
        .str.upper()
        != "REFUNDED"
    )
].copy()

# Refund rows are not separate order placements.
# Cancelled orders still represent an order attempt.

order_activity = (
    actual_night_activity
    .groupby(["store_id", "order_date"])
    .size()
    .reset_index(name="orders_placed")
)

delivered_activity = (
    orders[
        orders["is_night"]
        & orders["order_date"].isin(
            selected_operating_dates
        )
        & orders["city_clean"].isin(
            selected_cities
        )
    ]
    .groupby(["store_id", "order_date"])
    .size()
    .reset_index(name="delivered_orders")
)

store_night_calendar = store_night_calendar.merge(
    order_activity,
    on=["store_id", "order_date"],
    how="left"
)

store_night_calendar = store_night_calendar.merge(
    delivered_activity,
    on=["store_id", "order_date"],
    how="left"
)

store_night_calendar["orders_placed"] = (
    store_night_calendar["orders_placed"]
    .fillna(0)
    .astype(int)
)

store_night_calendar["delivered_orders"] = (
    store_night_calendar["delivered_orders"]
    .fillna(0)
    .astype(int)
)

zero_order_store_nights = int(
    (
        store_night_calendar["orders_placed"] == 0
    ).sum()
)

zero_delivered_store_nights = int(
    (
        store_night_calendar["delivered_orders"] == 0
    ).sum()
)


# ============================================================
# 9. CALCULATE FIXED NIGHT-STORE COSTS
# ============================================================

store_cost_summary = (
    store_night_calendar
    .groupby("city_clean")
    .agg(
        night_enabled_stores=("store_id", "nunique"),
        store_nights=("store_id", "count"),
        zero_order_nights=(
            "orders_placed",
            lambda values: (values == 0).sum()
        ),
        zero_delivered_nights=(
            "delivered_orders",
            lambda values: (values == 0).sum()
        )
    )
    .reset_index()
)

store_cost_summary["night_store_cost"] = (
    store_cost_summary["store_nights"]
    * night_store_cost_per_night
)


# Count delivered night orders across the complete company
# population, not only the currently selected experiment group.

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


# Allocate fixed city costs across all delivered night orders
# within the selected city and operating-date scope.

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


fixed_cost_lookup = dict(
    zip(
        store_cost_summary["city_clean"],
        store_cost_summary["fixed_cost_per_night_order"]
    )
)


# ============================================================
# 10. CALCULATE FULLY LOADED CONTRIBUTION
# ============================================================

# Calculate the cost allocation on a fresh copy of the
# full delivered dataset.

orders["allocated_night_store_cost"] = 0.0

allocation_mask = (
    orders["is_night"]
    & orders["order_date"].isin(
        selected_operating_dates
    )
    & orders["city_clean"].isin(
        selected_cities
    )
)

orders.loc[
    allocation_mask,
    "allocated_night_store_cost"
] = (
    orders.loc[
        allocation_mask,
        "city_clean"
    ]
    .map(fixed_cost_lookup)
    .fillna(0)
)

orders["fully_loaded_contribution"] = (
    orders["variable_contribution"]
    - orders["allocated_night_store_cost"]
)


# ============================================================
# 11. APPLY DASHBOARD FILTERS
# ============================================================

filtered = orders[
    orders["city_clean"].isin(selected_cities)
    & orders["hour_band"].isin(selected_hours)
    & orders["week_start"].isin(selected_weeks)
    & orders["experiment_group"].isin(selected_groups)
].copy()

if filtered.empty:

    st.warning(
        "No delivered orders match the selected filters."
    )

    st.stop()


# ============================================================
# 12. KPI CALCULATIONS
# ============================================================

total_orders = filtered["order_id"].nunique()

total_gmv = filtered["gmv"].sum()

average_order_value = (
    total_gmv / total_orders
    if total_orders > 0 else 0
)

variable_contribution_per_order = (
    filtered["variable_contribution"].sum()
    / total_orders
    if total_orders > 0 else 0
)

fully_loaded_contribution_per_order = (
    filtered["fully_loaded_contribution"].sum()
    / total_orders
    if total_orders > 0 else 0
)

customer_order_counts = (
    filtered.groupby("customer_id")["order_id"]
    .nunique()
)

repeat_rate = (
    (customer_order_counts >= 2).mean() * 100
    if len(customer_order_counts) > 0 else 0
)

valid_delivery = filtered.dropna(
    subset=[
        "delivered_minutes",
        "promised_minutes"
    ]
)

on_time_percentage = (
    (
        valid_delivery["delivered_minutes"]
        <= valid_delivery["promised_minutes"]
    ).mean() * 100
    if len(valid_delivery) > 0 else 0
)

total_night_store_cost = (
    store_cost_summary["night_store_cost"].sum()
)

allocated_store_cost = (
    filtered["allocated_night_store_cost"].sum()
)

unallocated_store_cost = (
    store_cost_summary["unallocated_store_cost"].sum()
)


# ============================================================
# 13. KPI DISPLAY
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
    f"Variable contribution per order: "
    f"₹{variable_contribution_per_order:,.2f}"
)

st.caption(
    f"Night-store cost pool: ₹{total_night_store_cost:,.2f} | "
    f"Allocated to filtered orders: "
    f"₹{allocated_store_cost:,.2f}"
)

st.caption(
    f"Zero-order store-nights: {zero_order_store_nights:,} | "
    f"Zero-delivered store-nights: "
    f"{zero_delivered_store_nights:,}"
)

if unallocated_store_cost > 0:

    st.warning(
        f"₹{unallocated_store_cost:,.2f} of night-store costs "
        "could not be allocated because there were no "
        "delivered night orders in the relevant city."
    )

st.divider()


# ============================================================
# 14. WEEKLY ORDER TREND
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
# 15. CITY PERFORMANCE
# ============================================================

st.subheader("City Performance")

city_data = (
    filtered
    .groupby("city_clean")
    .agg(
        total_orders=("order_id", "nunique"),
        total_gmv=("gmv", "sum"),
        total_contribution=(
            "fully_loaded_contribution",
            "sum"
        )
    )
    .reset_index()
)

city_data["contribution_per_order"] = (
    city_data["total_contribution"]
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
# 16. CONTRIBUTION BY HOUR BAND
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
        variable_contribution=(
            "variable_contribution",
            "sum"
        ),
        store_cost=(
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
# 17. NIGHT STORE COST BREAKDOWN
# ============================================================

st.subheader("Night Store Operating Costs")

st.caption(
    "Each night-enabled store incurs ₹2,300 per operating night. "
    "Costs are included even when a store receives no orders."
)

st.metric(
    "Total Night Store Cost",
    f"₹{total_night_store_cost:,.2f}"
)

st.dataframe(
    store_cost_summary.round(2),
    width="stretch",
    hide_index=True
)


# ============================================================
# 18. EXPERIMENT PERFORMANCE
# ============================================================

st.subheader("Night Experiment Performance")

if "Night (00-03)" not in selected_hours:

    st.info(
        "Select Night (00-03) in the hour-band filter "
        "to display experiment results."
    )

else:

    # --------------------------------------------------------
    # Assigned-user population
    # --------------------------------------------------------

    assigned_population = assignments.merge(
        customers[
            [
                "customer_id",
                "city_clean"
            ]
        ],
        on="customer_id",
        how="left",
        validate="one_to_one"
    )

    assigned_population = assigned_population[
        assigned_population["assigned_at"].notna()
        & (
            assigned_population["assigned_at"]
            >= LAUNCH_DATE
        )
        & assigned_population["city_clean"].isin(
            selected_cities
        )
        & assigned_population["experiment_group"].isin(
            ["control", "free_delivery"]
        )
    ].copy()

    assigned_counts = (
        assigned_population
        .groupby("experiment_group")
        .agg(
            assigned_users=("customer_id", "nunique")
        )
        .reset_index()
    )

    # --------------------------------------------------------
    # Experiment orders after assignment
    # --------------------------------------------------------

    experiment_orders = orders[
        orders["is_night"]
        & (
            orders["order_date"]
            >= LAUNCH_DATE
        )
        & orders["assigned_at"].notna()
        & (
            orders["order_date"]
            >= orders["assigned_at"]
        )
        & orders["experiment_group"].isin(
            ["control", "free_delivery"]
        )
        & orders["experiment_group"].isin(
            selected_groups
        )
        & orders["city_clean"].isin(
            selected_cities
        )
        & orders["week_start"].isin(
            selected_weeks
        )
    ].copy()

    if assigned_counts.empty:

        st.info(
            "No experiment customers match the selected cities."
        )

    else:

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

        experiment_data[
            "variable_contribution_per_user"
        ] = (
            experiment_data["total_variable_contribution"]
            / experiment_data["assigned_users"]
        )

        experiment_data[
            "fully_loaded_contribution_per_user"
        ] = (
            experiment_data[
                "total_fully_loaded_contribution"
            ]
            / experiment_data["assigned_users"]
        )

        st.dataframe(
            experiment_data.round(4),
            width="stretch",
            hide_index=True
        )

        st.caption(
            "The denominator includes all assigned customers, "
            "including non-buyers. Historical orders and "
            "pre-assignment orders are excluded."
        )

        st.caption(
            "Store costs are shared costs allocated using the "
            "full company night-order population. They are not "
            "charged entirely to a single experiment group."
        )


# ============================================================
# 19. ORDER-LEVEL DRILL-DOWN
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
        "Maximum rows to display",
        [100, 250, 500, 1000, 5000],
        index=1
    )

    detail_data = filtered.copy()

    if search_term.strip():

        term = search_term.strip()

        order_matches = (
            detail_data["order_id"]
            .astype(str)
            .str.contains(
                term,
                case=False,
                na=False
            )
        )

        customer_matches = (
            detail_data["customer_id"]
            .astype(str)
            .str.contains(
                term,
                case=False,
                na=False
            )
        )

        detail_data = detail_data[
            order_matches | customer_matches
        ]

    st.write(
        f"Matching orders: {len(detail_data):,}"
    )

    st.dataframe(
        detail_data[detail_columns].head(display_limit),
        width="stretch",
        hide_index=True
    )

    download_csv = detail_data[
        detail_columns
    ].to_csv(
        index=False
    ).encode("utf-8")

    st.download_button(
        label="Download filtered orders CSV",
        data=download_csv,
        file_name="zippto_filtered_orders.csv",
        mime="text/csv"
    )


# ============================================================
# 20. FOOTER
# ============================================================

st.divider()

st.caption(
    "Zippto Night Owl Analytics | Data Analyst (Gen AI) Project"
)

st.caption(
    "Source: Supplied Zippto assessment dataset. "
    "Contribution calculations use the provided cost assumptions. "
    "Night-store costs include all operating store-nights, "
    "including those with zero orders."
)
