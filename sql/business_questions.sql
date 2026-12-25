-- ==================================================
-- QUESTION 1
-- Total delivered orders after cleaning
-- Period: All 16 weeks
-- ==================================================

SELECT
    COUNT(DISTINCT order_id) AS total_delivered_orders
FROM orders_delivered
WHERE status = 'DELIVERED';
-- ==================================================
-- QUESTION 2
-- Net GMV by city since launch
-- Refunds are linked using the original order ID
-- ==================================================

WITH delivered_since_launch AS (
    SELECT
        order_id,
        city_clean,
        gmv
    FROM orders_clean_all
    WHERE status = 'DELIVERED'
      AND is_test = FALSE
      AND created_at_ist >=
          TIMESTAMPTZ '2026-09-28 00:00:00+05:30'
),

refunds_by_order AS (
    SELECT
        REGEXP_REPLACE(order_id, '-R$', '') AS original_order_id,
        SUM(ABS(gmv)) AS refunded_gmv
    FROM orders_clean_all
    WHERE status = 'REFUNDED'
    GROUP BY 1
),

city_gmv AS (
    SELECT
        d.city_clean AS city,
        SUM(d.gmv) AS gross_gmv,
        SUM(COALESCE(r.refunded_gmv, 0)) AS refunded_gmv,
        SUM(d.gmv) -
        SUM(COALESCE(r.refunded_gmv, 0)) AS net_gmv
    FROM delivered_since_launch d
    LEFT JOIN refunds_by_order r
        ON d.order_id = r.original_order_id
    GROUP BY d.city_clean
)

SELECT
    RANK() OVER (ORDER BY net_gmv DESC) AS city_rank,
    city,
    gross_gmv,
    refunded_gmv,
    net_gmv
FROM city_gmv
ORDER BY net_gmv DESC;
-- ==================================================
-- QUESTION 3
-- Night orders as a percentage of total orders
-- Since launch: 28 September 2026
-- ==================================================

SELECT
    COUNT(DISTINCT order_id) AS total_delivered_orders,

    COUNT(DISTINCT CASE
        WHEN EXTRACT(HOUR FROM created_at_ist) BETWEEN 0 AND 3
        THEN order_id
    END) AS night_orders,

    ROUND(
        100.0 *
        COUNT(DISTINCT CASE
            WHEN EXTRACT(HOUR FROM created_at_ist) BETWEEN 0 AND 3
            THEN order_id
        END)
        / NULLIF(COUNT(DISTINCT order_id), 0),
        2
    ) AS night_order_share_pct

FROM orders_delivered

WHERE created_at_ist >=
    TIMESTAMPTZ '2026-09-28 00:00:00+05:30';
-- ==================================================
-- QUESTION 4
-- Average order value of night and day orders
-- Since launch
-- ==================================================

SELECT
    CASE
        WHEN EXTRACT(HOUR FROM created_at_ist) BETWEEN 0 AND 3
        THEN 'Night'
        ELSE 'Day'
    END AS order_period,

    COUNT(DISTINCT order_id) AS total_orders,

    ROUND(SUM(gmv), 2) AS total_gmv,

    ROUND(AVG(gmv), 2) AS average_order_value

FROM orders_delivered

WHERE created_at_ist >=
    TIMESTAMPTZ '2026-09-28 00:00:00+05:30'

GROUP BY order_period

ORDER BY order_period;
-- ==================================================
-- QUESTION 5
-- On-time delivery percentage: Night vs Day
-- Since launch
-- ==================================================

SELECT
    CASE
        WHEN EXTRACT(HOUR FROM created_at_ist) BETWEEN 0 AND 3
        THEN 'Night'
        ELSE 'Day'
    END AS order_period,

    COUNT(*) AS total_orders,

    COUNT(*) FILTER (
        WHERE delivered_minutes IS NOT NULL
          AND promised_minutes IS NOT NULL
    ) AS eligible_orders,

    COUNT(*) FILTER (
        WHERE delivered_minutes <= promised_minutes
    ) AS on_time_orders,

    ROUND(
        100.0 *
        COUNT(*) FILTER (
            WHERE delivered_minutes <= promised_minutes
        )
        / NULLIF(
            COUNT(*) FILTER (
                WHERE delivered_minutes IS NOT NULL
                  AND promised_minutes IS NOT NULL
            ),
            0
        ),
        2
    ) AS on_time_percentage

FROM orders_delivered

WHERE created_at_ist >=
    TIMESTAMPTZ '2026-09-28 00:00:00+05:30'

GROUP BY order_period
ORDER BY order_period;
-- ==================================================
-- QUESTION 6
-- Contribution margin per order: Night vs Day
-- Includes all night-enabled store operating costs
-- ==================================================

WITH analysis_dates AS (
    SELECT
        DATE '2026-09-28' AS start_date,
        CAST(
            timezone(
                'Asia/Kolkata',
                MAX(created_at_ist)
            ) AS DATE
        ) AS end_date
    FROM orders_clean_all
    WHERE created_at_ist >=
        TIMESTAMPTZ '2026-09-28 00:00:00+05:30'
),

calendar_dates AS (
    SELECT CAST(d AS DATE) AS operating_date
    FROM analysis_dates,
    generate_series(
        start_date,
        end_date,
        INTERVAL 1 DAY
    ) AS dates(d)
),

store_nights AS (
    SELECT
        s.store_id,
        d.operating_date
    FROM store_master s
    CROSS JOIN calendar_dates d
    WHERE s.night_enabled = TRUE
),

fixed_cost AS (
    SELECT
        COUNT(*) * 2300.0 AS total_night_store_cost
    FROM store_nights
),

order_contribution AS (
    SELECT
        o.order_id,

        CASE
            WHEN EXTRACT(
                HOUR FROM timezone(
                    'Asia/Kolkata',
                    o.created_at_ist
                )
            ) BETWEEN 0 AND 3
            THEN 'Night'
            ELSE 'Day'
        END AS order_period,

        (
            0.22 * (o.gmv - o.discount)
            + o.delivery_fee
            - r.rider_cost_per_order
            - 7.0
        ) AS base_contribution

    FROM orders_delivered o

    JOIN rider_cost_lookup r
        ON EXTRACT(
            HOUR FROM timezone(
                'Asia/Kolkata',
                o.created_at_ist
            )
        ) = r.hour

    WHERE o.created_at_ist >=
        TIMESTAMPTZ '2026-09-28 00:00:00+05:30'
),

period_summary AS (
    SELECT
        order_period,
        COUNT(DISTINCT order_id) AS total_orders,
        SUM(base_contribution) AS base_contribution

    FROM order_contribution

    GROUP BY order_period
)

SELECT
    p.order_period,
    p.total_orders,
    ROUND(p.base_contribution, 2) AS base_contribution,

    ROUND(
        CASE
            WHEN p.order_period = 'Night'
            THEN f.total_night_store_cost
            ELSE 0
        END,
        2
    ) AS night_store_cost,

    ROUND(
        p.base_contribution
        - CASE
            WHEN p.order_period = 'Night'
            THEN f.total_night_store_cost
            ELSE 0
          END,
        2
    ) AS final_contribution,

    ROUND(
        (
            p.base_contribution
            - CASE
                WHEN p.order_period = 'Night'
                THEN f.total_night_store_cost
                ELSE 0
              END
        ) / NULLIF(p.total_orders, 0),
        2
    ) AS contribution_margin_per_order

FROM period_summary p
CROSS JOIN fixed_cost f

ORDER BY p.order_period;
-- ==================================================
-- QUESTION 7
-- Which city has the most negative contribution
-- margin per night order since launch?
-- ==================================================

WITH analysis_dates AS (
    SELECT
        DATE '2026-09-28' AS start_date,
        CAST(
            timezone(
                'Asia/Kolkata',
                MAX(created_at_ist)
            ) AS DATE
        ) AS end_date
    FROM orders_clean_all
    WHERE created_at_ist >=
        TIMESTAMPTZ '2026-09-28 00:00:00+05:30'
),

calendar AS (
    SELECT CAST(d AS DATE) AS operating_date
    FROM analysis_dates,
    generate_series(
        start_date,
        end_date,
        INTERVAL 1 DAY
    ) AS dates(d)
),

-- Each row represents exactly one store operating
-- on one night, including nights with zero orders.
store_costs AS (
    SELECT
        s.city,
        COUNT(*) AS store_nights,
        SUM(2300.0) AS total_store_cost
    FROM store_master s
    CROSS JOIN calendar c
    WHERE s.night_enabled = TRUE
    GROUP BY s.city
),

night_order_contribution AS (
    SELECT
        o.city_clean AS city,

        COUNT(DISTINCT o.order_id) AS night_orders,

        SUM(
            0.22 * (o.gmv - o.discount)
            + o.delivery_fee
            - r.rider_cost_per_order
            - 7.0
        ) AS base_contribution

    FROM orders_delivered o

    INNER JOIN rider_cost_lookup r
        ON EXTRACT(
            HOUR FROM timezone(
                'Asia/Kolkata',
                o.created_at_ist
            )
        ) = r.hour

    WHERE o.created_at_ist >=
        TIMESTAMPTZ '2026-09-28 00:00:00+05:30'

      AND EXTRACT(
          HOUR FROM timezone(
              'Asia/Kolkata',
              o.created_at_ist
          )
      ) BETWEEN 0 AND 3

    GROUP BY o.city_clean
)

SELECT
    n.city,
    n.night_orders,

    s.store_nights,

    ROUND(n.base_contribution, 2)
        AS base_contribution,

    ROUND(s.total_store_cost, 2)
        AS night_store_cost,

    ROUND(
        n.base_contribution - s.total_store_cost,
        2
    ) AS final_contribution,

    ROUND(
        (
            n.base_contribution - s.total_store_cost
        ) / NULLIF(n.night_orders, 0),
        2
    ) AS contribution_margin_per_night_order

FROM night_order_contribution n

INNER JOIN store_costs s
    ON n.city = s.city

ORDER BY contribution_margin_per_night_order ASC;
-- ==================================================
-- QUESTION 8
-- Night repeat rate since launch
-- ==================================================

WITH customer_night_orders AS (
    SELECT
        customer_id,
        COUNT(DISTINCT order_id) AS night_order_count
    FROM orders_delivered
    WHERE created_at_ist >=
        TIMESTAMPTZ '2026-09-28 00:00:00+05:30'

      AND EXTRACT(
          HOUR FROM timezone(
              'Asia/Kolkata',
              created_at_ist
          )
      ) BETWEEN 0 AND 3

    GROUP BY customer_id
),

repeat_summary AS (
    SELECT
        COUNT(*) AS customers_with_night_orders,

        COUNT(*) FILTER (
            WHERE night_order_count >= 2
        ) AS repeat_night_customers

    FROM customer_night_orders
)

SELECT
    customers_with_night_orders,
    repeat_night_customers,

    ROUND(
        100.0 * repeat_night_customers
        / NULLIF(customers_with_night_orders, 0),
        2
    ) AS night_repeat_rate_pct

FROM repeat_summary;
-- ==================================================
-- QUESTION 9
-- Refund rate: Night vs Day
-- Refunds linked to original delivered orders
-- ==================================================

WITH delivered_orders AS (
    SELECT
        order_id,
        gmv,

        CASE
            WHEN EXTRACT(
                HOUR FROM timezone(
                    'Asia/Kolkata',
                    created_at_ist
                )
            ) BETWEEN 0 AND 3
            THEN 'Night'
            ELSE 'Day'
        END AS order_period

    FROM orders_delivered

    WHERE created_at_ist >=
        TIMESTAMPTZ '2026-09-28 00:00:00+05:30'
),

refunds_by_order AS (
    SELECT
        REGEXP_REPLACE(order_id, '-R$', '') AS original_order_id,
        SUM(ABS(gmv)) AS refunded_gmv

    FROM orders_clean_all

    WHERE status = 'REFUNDED'

    GROUP BY 1
),

refund_summary AS (
    SELECT
        d.order_period,

        COUNT(DISTINCT d.order_id) AS total_orders,

        SUM(d.gmv) AS total_gmv,

        SUM(
            COALESCE(r.refunded_gmv, 0)
        ) AS refunded_gmv

    FROM delivered_orders d

    LEFT JOIN refunds_by_order r
        ON d.order_id = r.original_order_id

    GROUP BY d.order_period
)

SELECT
    order_period,
    total_orders,

    ROUND(total_gmv, 2) AS total_gmv,

    ROUND(refunded_gmv, 2) AS refunded_gmv,

    ROUND(
        100.0 * refunded_gmv
        / NULLIF(total_gmv, 0),
        2
    ) AS refund_rate_pct

FROM refund_summary

ORDER BY order_period;
-- ==================================================
-- QUESTION 10
-- Number of duplicate order rows removed
-- ==================================================

WITH raw_stats AS (
    SELECT
        COUNT(*) AS raw_rows,
        COUNT(order_id) AS non_null_order_ids,
        COUNT(DISTINCT order_id) AS unique_order_ids
    FROM raw_orders
)

SELECT
    raw_rows,
    unique_order_ids,
    non_null_order_ids - unique_order_ids
        AS duplicate_order_rows_removed
FROM raw_stats;
-- ==================================================
-- QUESTION 11
-- Count raw rows with UTC timestamps
-- ==================================================

SELECT
    COUNT(*) AS total_raw_rows,

    COUNT(*) FILTER (
        WHERE ENDS_WITH(created_at, 'Z')
    ) AS utc_timestamp_rows,

    COUNT(*) FILTER (
        WHERE NOT ENDS_WITH(created_at, 'Z')
          AND created_at IS NOT NULL
    ) AS non_utc_timestamp_rows

FROM raw_orders_text;
-- ==================================================
-- QUESTION 12
-- Night orders per assigned user
-- Free delivery vs Control
-- ==================================================

WITH assigned_users AS (
    SELECT
        customer_id,
        experiment_group
    FROM experiment_assignment
    WHERE assigned_at >= DATE '2026-09-28'
),

night_orders_by_customer AS (
    SELECT
        customer_id,
        COUNT(DISTINCT order_id) AS night_orders
    FROM orders_delivered
    WHERE created_at_ist >=
        TIMESTAMPTZ '2026-09-28 00:00:00+05:30'

      AND EXTRACT(
          HOUR FROM timezone(
              'Asia/Kolkata',
              created_at_ist
          )
      ) BETWEEN 0 AND 3

    GROUP BY customer_id
),

group_metrics AS (
    SELECT
        a.experiment_group,

        COUNT(DISTINCT a.customer_id) AS assigned_users,

        SUM(
            COALESCE(n.night_orders, 0)
        ) AS total_night_orders,

        ROUND(
            SUM(COALESCE(n.night_orders, 0))::DOUBLE
            / NULLIF(COUNT(DISTINCT a.customer_id), 0),
            4
        ) AS night_orders_per_assigned_user

    FROM assigned_users a

    LEFT JOIN night_orders_by_customer n
        ON a.customer_id = n.customer_id

    GROUP BY a.experiment_group
),

experiment_lift AS (
    SELECT
        MAX(
            CASE WHEN experiment_group = 'free_delivery'
            THEN night_orders_per_assigned_user END
        ) AS free_delivery_rate,

        MAX(
            CASE WHEN experiment_group = 'control'
            THEN night_orders_per_assigned_user END
        ) AS control_rate

    FROM group_metrics
)

SELECT
    g.experiment_group,
    g.assigned_users,
    g.total_night_orders,
    g.night_orders_per_assigned_user,

    ROUND(
        100.0 *
        (l.free_delivery_rate - l.control_rate)
        / NULLIF(l.control_rate, 0),
        2
    ) AS lift_percentage

FROM group_metrics g
CROSS JOIN experiment_lift l

ORDER BY g.experiment_group;
