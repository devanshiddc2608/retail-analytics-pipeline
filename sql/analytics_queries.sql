-- ============================================================
-- QUERY 1: Top 10 Products by Revenue and Profit Margin
-- Business use: Identify star products — high revenue AND 
-- high margin. Flag high-revenue but low-margin products 
-- for pricing review.
-- ============================================================

SELECT
    dp.product_name,
    dp.category,
    dp.sub_category,
    COUNT(DISTINCT fs.order_id)             AS total_orders,
    SUM(fs.quantity)                        AS total_units_sold,
    ROUND(SUM(fs.sales_amount)::NUMERIC, 2) AS total_revenue,
    ROUND(SUM(fs.profit)::NUMERIC, 2)       AS total_profit,
    ROUND(
        (SUM(fs.profit) / NULLIF(SUM(fs.sales_amount), 0) * 100)::NUMERIC
    , 1)                                    AS profit_margin_pct,
    ROUND(AVG(fs.discount) * 100, 1)        AS avg_discount_pct

FROM fact_sales fs
JOIN dim_product dp ON fs.product_sk = dp.product_sk
GROUP BY
    dp.product_name,
    dp.category,
    dp.sub_category

ORDER BY total_revenue DESC
LIMIT 10;
-- Same query, sorted by profit margin instead
-- to find the most profitable products regardless of volume

SELECT
    dp.product_name,
    dp.category,
    ROUND(SUM(fs.sales_amount)::NUMERIC, 2)  AS total_revenue,
    ROUND(SUM(fs.profit)::NUMERIC, 2)         AS total_profit,
    ROUND(
        (SUM(fs.profit) / NULLIF(SUM(fs.sales_amount), 0) * 100)::NUMERIC
    , 1)                                       AS profit_margin_pct

FROM fact_sales fs
JOIN dim_product dp ON fs.product_sk = dp.product_sk

GROUP BY dp.product_name, dp.category
HAVING SUM(fs.sales_amount) > 1000   -- minimum revenue threshold to filter noise
ORDER BY profit_margin_pct DESC
LIMIT 10;
-- ============================================================
-- QUERY 2: Monthly Revenue Trend
-- Business use: Identify growth trajectory, seasonal peaks,
-- and months that underperformed. Core input for forecasting.
-- ============================================================

SELECT
    dd.year,
    dd.month_num,
    dd.month_name,
    -- Combine year and month into a single sortable label
    CONCAT(dd.year, '-', LPAD(dd.month_num::TEXT, 2, '0')) AS year_month,

    COUNT(DISTINCT fs.order_id)             AS total_orders,
    SUM(fs.quantity)                        AS total_units,
    ROUND(SUM(fs.sales_amount)::NUMERIC, 2) AS monthly_revenue,
    ROUND(SUM(fs.profit)::NUMERIC, 2)       AS monthly_profit,
    ROUND(
        (SUM(fs.profit) / NULLIF(SUM(fs.sales_amount), 0) * 100)::NUMERIC
    , 1)                                    AS profit_margin_pct

FROM fact_sales fs
JOIN dim_date dd ON fs.order_date_sk = dd.date_sk

GROUP BY dd.year, dd.month_num, dd.month_name
ORDER BY dd.year, dd.month_num;
-- ============================================================
-- QUERY 3: Revenue and Profit by Region and Category
-- Business use: Regional P&L summary. Helps leadership decide
-- where to invest sales resources or run promotions.
-- ============================================================

SELECT
    dl.region,
    dp.category,
    COUNT(DISTINCT fs.order_id)             AS total_orders,
    ROUND(SUM(fs.sales_amount)::NUMERIC, 2) AS total_revenue,
    ROUND(SUM(fs.profit)::NUMERIC, 2)       AS total_profit,
    ROUND(
        (SUM(fs.profit) / NULLIF(SUM(fs.sales_amount), 0) * 100)::NUMERIC
    , 1)                                    AS profit_margin_pct,
    -- Revenue share within each region
    ROUND(
        SUM(fs.sales_amount) * 100.0 /
        SUM(SUM(fs.sales_amount)) OVER (PARTITION BY dl.region)
    , 1)                                    AS pct_of_region_revenue

FROM fact_sales fs
JOIN dim_location dl ON fs.location_sk   = dl.location_sk
JOIN dim_product  dp ON fs.product_sk    = dp.product_sk

GROUP BY dl.region, dp.category
ORDER BY dl.region, total_revenue DESC;
-- ============================================================
-- QUERY 4: Customer Segmentation — Top 20%, Mid 60%, Bottom 20%
-- Business use: Pareto analysis. Typically the top 20% of 
-- customers generate ~80% of revenue. Confirm or challenge this.
-- ============================================================

WITH customer_revenue AS (
    -- Step 1: Calculate total lifetime revenue per customer
    SELECT
        dc.customer_id,
        dc.customer_name,
        dc.segment,
        ROUND(SUM(fs.sales_amount)::NUMERIC, 2) AS lifetime_revenue,
        ROUND(SUM(fs.profit)::NUMERIC, 2)        AS lifetime_profit,
        COUNT(DISTINCT fs.order_id)              AS total_orders
    FROM fact_sales fs
    JOIN dim_customer dc ON fs.customer_sk = dc.customer_sk
    GROUP BY dc.customer_id, dc.customer_name, dc.segment
),

customer_ranked AS (
    -- Step 2: Rank each customer by revenue and calculate percentile
    SELECT
        *,
        NTILE(100) OVER (ORDER BY lifetime_revenue DESC) AS revenue_percentile
    FROM customer_revenue
)

-- Step 3: Assign value tier and summarise
SELECT
    customer_id,
    customer_name,
    segment,
    lifetime_revenue,
    lifetime_profit,
    total_orders,
    revenue_percentile,
    CASE
        WHEN revenue_percentile <= 20  THEN 'Top 20% — High Value'
        WHEN revenue_percentile <= 80  THEN 'Mid 60% — Core Base'
        ELSE                                'Bottom 20% — Low Value'
    END AS value_tier

FROM customer_ranked
ORDER BY lifetime_revenue DESC;
-- Aggregate the tier analysis into a summary view
WITH customer_revenue AS (
    SELECT
        dc.customer_id,
        SUM(fs.sales_amount) AS lifetime_revenue,
        SUM(fs.profit)       AS lifetime_profit,
        COUNT(DISTINCT fs.order_id) AS total_orders
    FROM fact_sales fs
    JOIN dim_customer dc ON fs.customer_sk = dc.customer_sk
    GROUP BY dc.customer_id
),
customer_tiered AS (
    SELECT *,
        CASE
            WHEN NTILE(100) OVER (ORDER BY lifetime_revenue DESC) <= 20 
                THEN 'Top 20% — High Value'
            WHEN NTILE(100) OVER (ORDER BY lifetime_revenue DESC) <= 80 
                THEN 'Mid 60% — Core Base'
            ELSE 'Bottom 20% — Low Value'
        END AS value_tier
    FROM customer_revenue
)
SELECT
    value_tier,
    COUNT(*)                                        AS customer_count,
    ROUND(SUM(lifetime_revenue)::NUMERIC, 2)        AS total_revenue,
    ROUND(SUM(lifetime_revenue) * 100.0 / 
          SUM(SUM(lifetime_revenue)) OVER ()
    , 1)                                            AS pct_of_total_revenue,
    ROUND(AVG(lifetime_revenue)::NUMERIC, 2)        AS avg_revenue_per_customer
FROM customer_tiered
GROUP BY value_tier
ORDER BY total_revenue DESC;
-- ============================================================
-- QUERY 5: Discount Impact Analysis — Margin Risk by Category
-- Business use: Identifies where discounting policy is 
-- actively destroying profit. Direct input for CFO conversation
-- about discount caps.
-- ============================================================

SELECT
    dp.category,
    dp.sub_category,

    COUNT(*)                                        AS total_line_items,
    ROUND(AVG(fs.discount) * 100, 1)                AS avg_discount_pct,
    ROUND(SUM(fs.sales_amount)::NUMERIC, 2)         AS total_revenue,
    ROUND(SUM(fs.profit)::NUMERIC, 2)               AS total_profit,
    ROUND(
        (SUM(fs.profit) / NULLIF(SUM(fs.sales_amount), 0) * 100)::NUMERIC
    , 1)                                            AS profit_margin_pct,

    -- Count of line items sold at a loss
    SUM(CASE WHEN fs.profit < 0 THEN 1 ELSE 0 END) AS unprofitable_line_items,
    ROUND(
        SUM(CASE WHEN fs.profit < 0 THEN 1 ELSE 0 END) * 100.0 / COUNT(*)
    , 1)                                            AS pct_sold_at_loss,

    -- Risk flag for the dashboard
    CASE
        WHEN SUM(fs.profit) / NULLIF(SUM(fs.sales_amount), 0) < 0    
            THEN '🔴 Critical — Negative Margin'
        WHEN SUM(fs.profit) / NULLIF(SUM(fs.sales_amount), 0) < 0.05 
            THEN '🟡 Warning — Margin Below 5%'
        ELSE '🟢 Healthy'
    END                                             AS margin_risk_flag

FROM fact_sales fs
JOIN dim_product dp ON fs.product_sk = dp.product_sk

GROUP BY dp.category, dp.sub_category
ORDER BY profit_margin_pct ASC;
-- ============================================================
-- QUERY 6: Year Over Year Revenue Growth
-- Business use: The most fundamental growth metric any CFO 
-- tracks. Shows absolute growth and growth rate by category.
-- ============================================================

WITH yearly_revenue AS (
    SELECT
        dd.year,
        dp.category,
        SUM(fs.sales_amount) AS annual_revenue,
        SUM(fs.profit)       AS annual_profit
    FROM fact_sales fs
    JOIN dim_date    dd ON fs.order_date_sk = dd.date_sk
    JOIN dim_product dp ON fs.product_sk    = dp.product_sk
    GROUP BY dd.year, dp.category
)

SELECT
    curr.year,
    curr.category,
    ROUND(curr.annual_revenue::NUMERIC, 2)  AS current_year_revenue,
    ROUND(prev.annual_revenue::NUMERIC, 2)  AS prior_year_revenue,
    ROUND(
        (curr.annual_revenue - prev.annual_revenue)::NUMERIC
    , 2)                                    AS revenue_growth_abs,
    ROUND(
        ((curr.annual_revenue - prev.annual_revenue) 
         / NULLIF(prev.annual_revenue, 0) * 100)::NUMERIC
    , 1)                                    AS yoy_growth_pct

FROM yearly_revenue curr
-- Self-join: join the same table to itself, offset by one year
LEFT JOIN yearly_revenue prev
    ON  curr.category = prev.category
    AND curr.year     = prev.year + 1

WHERE curr.year > (SELECT MIN(year) FROM yearly_revenue)
ORDER BY curr.category, curr.year;
-- ============================================================
-- QUERY 7: Rolling 3-Month Average Revenue
-- Business use: Smooths out spiky monthly data to reveal the
-- true underlying trend. Standard in executive reporting.
-- ============================================================

WITH monthly_revenue AS (
    SELECT
        dd.year,
        dd.month_num,
        CONCAT(dd.year, '-', LPAD(dd.month_num::TEXT, 2, '0')) AS year_month,
        SUM(fs.sales_amount) AS monthly_revenue
    FROM fact_sales fs
    JOIN dim_date dd ON fs.order_date_sk = dd.date_sk
    GROUP BY dd.year, dd.month_num
    ORDER BY dd.year, dd.month_num
)

SELECT
    year,
    month_num,
    year_month,
    ROUND(monthly_revenue::NUMERIC, 2) AS monthly_revenue,

    -- Rolling 3-month average using a window frame
    ROUND(
        AVG(monthly_revenue) OVER (
            ORDER BY year, month_num
            ROWS BETWEEN 2 PRECEDING AND CURRENT ROW
        )::NUMERIC
    , 2)                               AS rolling_3m_avg_revenue

FROM monthly_revenue
ORDER BY year, month_num;
-- ============================================================
-- CREATE VIEW: executive_summary
-- A pre-aggregated view Power BI can query without complex joins
-- ============================================================

CREATE OR REPLACE VIEW executive_summary AS
SELECT
    dd.year,
    dd.quarter,
    dd.month_num,
    dd.month_name,
    dl.region,
    dp.category,
    dp.sub_category,
    dc.segment                                      AS customer_segment,
    fs.ship_mode,

    COUNT(DISTINCT fs.order_id)                     AS total_orders,
    COUNT(DISTINCT fs.customer_sk)                  AS unique_customers,
    SUM(fs.quantity)                                AS total_units,
    ROUND(SUM(fs.sales_amount)::NUMERIC, 2)         AS total_revenue,
    ROUND(SUM(fs.profit)::NUMERIC, 2)               AS total_profit,
    ROUND(
        (SUM(fs.profit) / NULLIF(SUM(fs.sales_amount), 0) * 100)::NUMERIC
    , 2)                                            AS profit_margin_pct,
    ROUND(AVG(fs.discount) * 100, 2)                AS avg_discount_pct,
    ROUND(
        SUM(fs.sales_amount) / NULLIF(COUNT(DISTINCT fs.order_id), 0)::NUMERIC
    , 2)                                            AS avg_order_value

FROM fact_sales fs
JOIN dim_date     dd ON fs.order_date_sk = dd.date_sk
JOIN dim_customer dc ON fs.customer_sk   = dc.customer_sk
JOIN dim_product  dp ON fs.product_sk    = dp.product_sk
JOIN dim_location dl ON fs.location_sk   = dl.location_sk

GROUP BY
    dd.year, dd.quarter, dd.month_num, dd.month_name,
    dl.region, dp.category, dp.sub_category,
    dc.segment, fs.ship_mode;
-- Quick sanity check — all key metrics in one place
SELECT
    COUNT(*)                                        AS total_line_items,
    COUNT(DISTINCT order_id)                        AS total_orders,
    COUNT(DISTINCT customer_sk)                     AS total_customers,
    COUNT(DISTINCT product_sk)                      AS total_products,
    ROUND(SUM(sales_amount)::NUMERIC, 2)            AS total_revenue,
    ROUND(SUM(profit)::NUMERIC, 2)                  AS total_profit,
    ROUND(
        SUM(profit) / NULLIF(SUM(sales_amount), 0) * 100
    , 1)                                            AS overall_margin_pct
FROM fact_sales;