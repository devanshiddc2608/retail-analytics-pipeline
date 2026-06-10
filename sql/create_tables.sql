-- ============================================================
-- Retail Analytics Pipeline — Star Schema DDL
-- Database : retail_dw
-- Author   : Devanshi
-- Phase    : 3 — PostgreSQL Setup
-- Run in pgAdmin with retail_dw selected as active database
-- Run in order: dimensions first, fact table last
-- ============================================================


-- ── DIMENSION TABLE 1: dim_date ────────────────────────────
-- One row per calendar date (continuous — no gaps)
-- date_sk format: YYYYMMDD integer (e.g. 20160112)

CREATE TABLE dim_date (
    date_sk           INT          PRIMARY KEY,
    full_date         DATE         NOT NULL,
    day_of_week       INT          NOT NULL,  -- 1=Monday, 7=Sunday
    day_name          VARCHAR(10)  NOT NULL,
    day_of_month      INT          NOT NULL,
    week_of_year      INT          NOT NULL,
    month_num         INT          NOT NULL,
    month_name        VARCHAR(10)  NOT NULL,
    quarter           INT          NOT NULL,
    year              INT          NOT NULL,
    is_weekend        BOOLEAN      NOT NULL DEFAULT FALSE,
    is_holiday_season BOOLEAN      NOT NULL DEFAULT FALSE
);

COMMENT ON TABLE dim_date IS
'Date dimension. One row per calendar date. date_sk format is YYYYMMDD.
 Must contain every calendar date with no gaps for Power BI time intelligence.';


-- ── DIMENSION TABLE 2: dim_customer ───────────────────────
-- One row per unique customer

CREATE TABLE dim_customer (
    customer_sk   SERIAL        PRIMARY KEY,
    customer_id   VARCHAR(20)   NOT NULL UNIQUE,
    customer_name VARCHAR(100)  NOT NULL,
    segment       VARCHAR(20)   NOT NULL
);

COMMENT ON TABLE dim_customer IS
'Customer dimension. One row per unique customer from the Superstore dataset.';


-- ── DIMENSION TABLE 3: dim_product ────────────────────────
-- One row per unique product

CREATE TABLE dim_product (
    product_sk   SERIAL        PRIMARY KEY,
    product_id   VARCHAR(20)   NOT NULL UNIQUE,
    product_name VARCHAR(200)  NOT NULL,
    category     VARCHAR(50)   NOT NULL,
    sub_category VARCHAR(50)   NOT NULL
);

COMMENT ON TABLE dim_product IS
'Product dimension. One row per unique product in the Superstore catalogue.';


-- ── DIMENSION TABLE 4: dim_location ───────────────────────
-- One row per unique postal code + city combination
-- postal_code stored as VARCHAR to preserve leading zeros

CREATE TABLE dim_location (
    location_sk VARCHAR(10)   PRIMARY KEY,
    postal_code VARCHAR(10)   NOT NULL,
    city        VARCHAR(100)  NOT NULL,
    state       VARCHAR(50)   NOT NULL,
    region      VARCHAR(20)   NOT NULL,
    country     VARCHAR(50)   NOT NULL DEFAULT 'United States',
    UNIQUE (postal_code, city)
);

COMMENT ON TABLE dim_location IS
'Location dimension. One row per unique postal code and city combination.
 postal_code stored as VARCHAR to preserve leading zeros.';


-- ── FACT TABLE: fact_sales ────────────────────────────────
-- Grain: one row per order line item
-- Run AFTER all dimension tables are created (FK dependencies)

CREATE TABLE fact_sales (
    sales_sk       SERIAL        PRIMARY KEY,
    order_id       VARCHAR(20)   NOT NULL,
    order_date_sk  INT           NOT NULL REFERENCES dim_date(date_sk),
    ship_date_sk   INT           NOT NULL REFERENCES dim_date(date_sk),
    customer_sk    INT           NOT NULL REFERENCES dim_customer(customer_sk),
    product_sk     INT           NOT NULL REFERENCES dim_product(product_sk),
    location_sk    INT           NOT NULL REFERENCES dim_location(location_sk),
    ship_mode      VARCHAR(20)   NOT NULL,
    quantity       INT           NOT NULL CHECK (quantity > 0),
    sales_amount   NUMERIC(10,2) NOT NULL,
    discount       NUMERIC(4,2)  NOT NULL DEFAULT 0.00,
    profit         NUMERIC(10,2) NOT NULL
);

COMMENT ON TABLE fact_sales IS
'Sales fact table. Grain = one row per order line item.
 Contains all measurable sales events with FK references to all dimensions.
 ship_mode stored as degenerate dimension (4 values, no additional attributes).
 order_date_sk and ship_date_sk both reference dim_date (role-playing dimension).';


-- ── INDEXES ───────────────────────────────────────────────
-- Index every FK column in fact_sales (join performance)
-- Index frequently filtered/grouped dimension columns

CREATE INDEX idx_fact_sales_order_date  ON fact_sales(order_date_sk);
CREATE INDEX idx_fact_sales_ship_date   ON fact_sales(ship_date_sk);
CREATE INDEX idx_fact_sales_customer    ON fact_sales(customer_sk);
CREATE INDEX idx_fact_sales_product     ON fact_sales(product_sk);
CREATE INDEX idx_fact_sales_location    ON fact_sales(location_sk);
CREATE INDEX idx_fact_sales_order_id    ON fact_sales(order_id);

CREATE INDEX idx_dim_date_full_date     ON dim_date(full_date);
CREATE INDEX idx_dim_date_year_month    ON dim_date(year, month_num);

CREATE INDEX idx_dim_product_category   ON dim_product(category);
CREATE INDEX idx_dim_customer_segment   ON dim_customer(segment);
CREATE INDEX idx_dim_location_region    ON dim_location(region);
CREATE INDEX idx_dim_location_state     ON dim_location(state);


-- ── VERIFICATION QUERIES ──────────────────────────────────
-- Run these after executing the script to confirm setup

-- 1. List all tables
SELECT table_name, table_type
FROM information_schema.tables
WHERE table_schema = 'public'
ORDER BY table_name;

-- 2. Confirm foreign key constraints on fact_sales
SELECT
    tc.constraint_name,
    tc.table_name         AS child_table,
    kcu.column_name       AS child_column,
    ccu.table_name        AS parent_table,
    ccu.column_name       AS parent_column
FROM information_schema.table_constraints AS tc
JOIN information_schema.key_column_usage AS kcu
    ON tc.constraint_name = kcu.constraint_name
JOIN information_schema.constraint_column_usage AS ccu
    ON ccu.constraint_name = tc.constraint_name
WHERE tc.constraint_type = 'FOREIGN KEY'
ORDER BY tc.table_name;

-- 3. Confirm all indexes
SELECT indexname, tablename, indexdef
FROM pg_indexes
WHERE schemaname = 'public'
ORDER BY tablename, indexname;