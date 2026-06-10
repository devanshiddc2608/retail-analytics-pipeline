"""
Retail Analytics Pipeline — ETL Script
=======================================
Purpose : Extract raw Superstore CSV, transform into star schema 
          dimension and fact tables, load into PostgreSQL data warehouse.
Author  : Devanshi
Dataset : Sample Superstore (Kaggle)
"""

import pandas as pd
import numpy as np
from sqlalchemy import create_engine, text
from dotenv import load_dotenv
import os
import logging
from datetime import datetime

# ── Logging setup ──────────────────────────────────────────────────────────────
# Logging writes timestamped progress messages to the console so you can see
# exactly what the pipeline is doing at every step — and where it fails if 
# something goes wrong.
logging.basicConfig(
    level    = logging.INFO,
    format   = "%(asctime)s | %(levelname)s | %(message)s",
    datefmt  = "%Y-%m-%d %H:%M:%S"
)
logger = logging.getLogger(__name__)

# ── Load environment variables from .env file ──────────────────────────────────
load_dotenv()

# ── File path configuration ────────────────────────────────────────────────────
RAW_DATA_PATH = "data/superstore.csv"
# ══════════════════════════════════════════════════════════════════════════════
# DATABASE CONNECTION
# ══════════════════════════════════════════════════════════════════════════════

def get_db_engine():
    """
    Creates and returns a SQLAlchemy engine connected to the retail_dw 
    PostgreSQL database. Credentials are loaded from the .env file.
    
    SQLAlchemy engine = the bridge between pandas and PostgreSQL.
    pandas DataFrames can be written directly to PostgreSQL tables 
    using engine.connect().
    """
    db_url = (
        f"postgresql+psycopg2://"
        f"{os.getenv('DB_USER')}:{os.getenv('DB_PASSWORD')}"
        f"@{os.getenv('DB_HOST')}:{os.getenv('DB_PORT')}"
        f"/{os.getenv('DB_NAME')}"
    )
    
    engine = create_engine(db_url, echo=False)
    logger.info("Database engine created successfully.")
    return engine
# ══════════════════════════════════════════════════════════════════════════════
# EXTRACT
# ══════════════════════════════════════════════════════════════════════════════

def extract_raw_data(filepath: str) -> pd.DataFrame:
    """
    Loads the raw Superstore CSV into a pandas DataFrame.
    Performs an initial data audit — shape, data types, missing values,
    duplicates, and value distributions — and logs findings.
    
    Returns the raw DataFrame unchanged. Transformation happens separately.
    """
    logger.info(f"Loading raw data from: {filepath}")
    
    # encoding='latin-1' handles special characters in product names
    df = pd.read_csv(filepath, encoding='latin-1')
    
    logger.info(f"Raw data loaded. Shape: {df.shape[0]:,} rows × {df.shape[1]} columns")
    
    # ── Data Audit ─────────────────────────────────────────────────────────────
    print("\n" + "="*60)
    print("DATA AUDIT REPORT")
    print("="*60)
    
    # 1. Shape
    print(f"\n📦 Dataset shape: {df.shape[0]:,} rows, {df.shape[1]} columns")
    
    # 2. Column names and data types
    print("\n📋 Columns and data types:")
    print(df.dtypes.to_string())
    
    # 3. Missing values — count and percentage
    missing = df.isnull().sum()
    missing_pct = (missing / len(df) * 100).round(2)
    missing_report = pd.DataFrame({
        'missing_count' : missing,
        'missing_pct'   : missing_pct
    })
    missing_report = missing_report[missing_report['missing_count'] > 0]
    
    if missing_report.empty:
        print("\n✅ No missing values detected.")
    else:
        print("\n⚠️  Missing values found:")
        print(missing_report.to_string())
    
    # 4. Duplicate rows
    duplicate_count = df.duplicated().sum()
    print(f"\n🔁 Duplicate rows: {duplicate_count}")
    
    # 5. Key column value distributions — business-critical columns
    print("\n📊 Segment distribution:")
    print(df['Segment'].value_counts().to_string())
    
    print("\n📊 Category distribution:")
    print(df['Category'].value_counts().to_string())
    
    print("\n📊 Region distribution:")
    print(df['Region'].value_counts().to_string())
    
    print("\n📊 Ship Mode distribution:")
    print(df['Ship Mode'].value_counts().to_string())
    
    # 6. Key numeric column statistics
    print("\n📊 Numeric column summary:")
    print(df[['Sales', 'Quantity', 'Discount', 'Profit']].describe().round(2).to_string())
    
    # 7. Profit range check — flag negative profits
    negative_profit_count = (df['Profit'] < 0).sum()
    negative_profit_pct   = (negative_profit_count / len(df) * 100).round(1)
    print(f"\n⚠️  Rows with negative profit: {negative_profit_count:,} ({negative_profit_pct}%)")
    
    # 8. Discount range check
    high_discount = (df['Discount'] > 0.3).sum()
    print(f"⚠️  Rows with discount > 30%: {high_discount:,}")
    
    # 9. Date range
    df['Order Date'] = pd.to_datetime(df['Order Date'])
    df['Ship Date']  = pd.to_datetime(df['Ship Date'])
    print(f"\n📅 Order date range: {df['Order Date'].min().date()} → {df['Order Date'].max().date()}")
    
    print("\n" + "="*60 + "\n")
    
    return df
# ══════════════════════════════════════════════════════════════════════════════
# TRANSFORM — STEP 1: CLEAN THE RAW DATA
# ══════════════════════════════════════════════════════════════════════════════

def clean_data(df: pd.DataFrame) -> pd.DataFrame:
    """
    Cleans the raw DataFrame:
    - Standardises column names
    - Fixes data types
    - Handles missing values
    - Removes true duplicates
    - Standardises string formatting
    
    Returns a clean DataFrame ready for dimension/fact building.
    """
    logger.info("Starting data cleaning...")
    df = df.copy()  # never mutate the original extract
    
    # ── 1. Standardise column names ────────────────────────────────────────────
    # Lowercase, replace spaces with underscores — Python-friendly names
    df.columns = (
        df.columns
          .str.strip()
          .str.lower()
          .str.replace(' ', '_', regex=False)
          .str.replace('-', '_', regex=False)
    )
    logger.info("Column names standardised.")
    
    # ── 2. Fix data types ──────────────────────────────────────────────────────
    df['order_date'] = pd.to_datetime(df['order_date'])
    df['ship_date']  = pd.to_datetime(df['ship_date'])
    
    # Postal code → string, zero-padded to 5 digits (fixes leading zero issue)
    df['postal_code'] = df['postal_code'].astype(str).str.zfill(5)
    
    # Ensure numeric columns are correct types
    df['sales']    = pd.to_numeric(df['sales'],    errors='coerce')
    df['quantity'] = pd.to_numeric(df['quantity'], errors='coerce').astype('Int64')
    df['discount'] = pd.to_numeric(df['discount'], errors='coerce')
    df['profit']   = pd.to_numeric(df['profit'],   errors='coerce')
    
    logger.info("Data types fixed.")
    
    # ── 3. Handle missing values ───────────────────────────────────────────────
    # Postal code: the Superstore dataset has ~11 missing postal codes
    # These are Burlington, Vermont entries — fill with known ZIP
    df['postal_code'] = df['postal_code'].fillna('05401')
    
    # Drop rows where core business metrics are null — these are unrecoverable
    rows_before = len(df)
    df.dropna(subset=['sales', 'profit', 'quantity'], inplace=True)
    rows_dropped = rows_before - len(df)
    if rows_dropped > 0:
        logger.warning(f"Dropped {rows_dropped} rows with null sales/profit/quantity.")
    else:
        logger.info("No rows dropped for null core metrics.")
    
    # ── 4. Remove true duplicates ──────────────────────────────────────────────
    # A true duplicate = identical order_id + product_id combination
    # (same product appearing twice in same order is a data entry error)
    rows_before = len(df)
    df.drop_duplicates(subset=['order_id', 'product_id'], inplace=True)
    rows_dropped = rows_before - len(df)
    logger.info(f"Removed {rows_dropped} duplicate order-product rows.")
    
    # ── 5. Standardise string formatting ──────────────────────────────────────
    string_cols = ['segment', 'category', 'sub_category', 'region', 
                   'ship_mode', 'country', 'state', 'city']
    for col in string_cols:
        df[col] = df[col].str.strip().str.title()
    
    logger.info(f"Data cleaning complete. Final shape: {df.shape[0]:,} rows × {df.shape[1]} columns")
    return df
# ══════════════════════════════════════════════════════════════════════════════
# TRANSFORM — STEP 2: BUILD DIMENSION DATAFRAMES
# ══════════════════════════════════════════════════════════════════════════════

def build_dim_customer(df: pd.DataFrame) -> pd.DataFrame:
    """
    Builds the customer dimension from the cleaned DataFrame.
    Deduplicates by customer_id and assigns surrogate keys.
    """
    logger.info("Building dim_customer...")
    
    dim_customer = (
        df[['customer_id', 'customer_name', 'segment']]
        .drop_duplicates(subset=['customer_id'])
        .reset_index(drop=True)
    )
    
    # Assign surrogate key — simple integer sequence starting at 1
    dim_customer.insert(0, 'customer_sk', range(1, len(dim_customer) + 1))
    
    logger.info(f"dim_customer built: {len(dim_customer):,} unique customers.")
    return dim_customer


def build_dim_product(df: pd.DataFrame) -> pd.DataFrame:
    """
    Builds the product dimension from the cleaned DataFrame.
    Deduplicates by product_id and assigns surrogate keys.
    """
    logger.info("Building dim_product...")
    
    dim_product = (
        df[['product_id', 'product_name', 'category', 'sub_category']]
        .drop_duplicates(subset=['product_id'])
        .reset_index(drop=True)
    )
    
    dim_product.insert(0, 'product_sk', range(1, len(dim_product) + 1))
    
    logger.info(f"dim_product built: {len(dim_product):,} unique products.")
    return dim_product


def build_dim_location(df: pd.DataFrame) -> pd.DataFrame:
    """
    Builds the location dimension from the cleaned DataFrame.
    Deduplicates by postal_code + city combination and assigns surrogate keys.
    """
    logger.info("Building dim_location...")
    
    dim_location = (
        df[['postal_code', 'city', 'state', 'region', 'country']]
        .drop_duplicates(subset=['postal_code', 'city'])
        .reset_index(drop=True)
    )
    
    dim_location.insert(0, 'location_sk', range(1, len(dim_location) + 1))
    
    logger.info(f"dim_location built: {len(dim_location):,} unique locations.")
    return dim_location


def build_dim_date(df: pd.DataFrame) -> pd.DataFrame:
    """
    Builds the date dimension covering EVERY calendar date in the 
    full range — from the earliest order date to the latest ship date.
    No gaps allowed — Power BI requires a continuous date sequence
    when marking a table as a Date Table.
    """
    logger.info("Building dim_date with continuous date range...")
    
    # Find the absolute min and max dates across both date columns
    min_date = min(df['order_date'].min(), df['ship_date'].min())
    max_date = max(df['order_date'].max(), df['ship_date'].max())
    
    # Generate EVERY calendar date in that range — no gaps
    all_dates = pd.date_range(start=min_date, end=max_date, freq='D')
    
    dim_date = pd.DataFrame({'full_date': all_dates})
    
    # Surrogate key as YYYYMMDD integer
    dim_date['date_sk'] = dim_date['full_date'].dt.strftime('%Y%m%d').astype(int)
    
    # Pre-compute all time attributes
    dim_date['day_of_week']       = dim_date['full_date'].dt.dayofweek + 1
    dim_date['day_name']          = dim_date['full_date'].dt.day_name()
    dim_date['day_of_month']      = dim_date['full_date'].dt.day
    dim_date['week_of_year']      = dim_date['full_date'].dt.isocalendar().week.astype(int)
    dim_date['month_num']         = dim_date['full_date'].dt.month
    dim_date['month_name']        = dim_date['full_date'].dt.month_name()
    dim_date['quarter']           = dim_date['full_date'].dt.quarter
    dim_date['year']              = dim_date['full_date'].dt.year
    dim_date['is_weekend']        = dim_date['day_of_week'].isin([6, 7])
    dim_date['is_holiday_season'] = dim_date['month_num'].isin([11, 12])
    
    # Reorder to match PostgreSQL table definition
    dim_date = dim_date[[
        'date_sk', 'full_date', 'day_of_week', 'day_name',
        'day_of_month', 'week_of_year', 'month_num', 'month_name',
        'quarter', 'year', 'is_weekend', 'is_holiday_season'
    ]]
    
    logger.info(f"dim_date built: {len(dim_date):,} continuous calendar dates "
                f"({min_date.date()} → {max_date.date()})")
    return dim_date
# ══════════════════════════════════════════════════════════════════════════════
# TRANSFORM — STEP 3: BUILD FACT TABLE
# ══════════════════════════════════════════════════════════════════════════════

def build_fact_sales(
    df          : pd.DataFrame,
    dim_customer: pd.DataFrame,
    dim_product : pd.DataFrame,
    dim_location: pd.DataFrame,
    dim_date    : pd.DataFrame
) -> pd.DataFrame:
    """
    Builds the fact_sales table by joining the cleaned transactional data
    with surrogate keys from each dimension table.
    
    This is the lookup process: replace natural keys (customer_id, product_id) 
    with surrogate keys (customer_sk, product_sk) from the dimension tables.
    """
    logger.info("Building fact_sales...")
    
    fact = df.copy()
    
    # ── Join surrogate keys from each dimension ────────────────────────────────
    
    # Customer surrogate key
    fact = fact.merge(
        dim_customer[['customer_sk', 'customer_id']],
        on='customer_id', how='left'
    )
    
    # Product surrogate key
    fact = fact.merge(
        dim_product[['product_sk', 'product_id']],
        on='product_id', how='left'
    )
    
    # Location surrogate key
    fact = fact.merge(
        dim_location[['location_sk', 'postal_code', 'city']],
        on=['postal_code', 'city'], how='left'
    )
    
    # Order date surrogate key — convert date to YYYYMMDD integer first
    dim_date_lookup = dim_date[['date_sk', 'full_date']].copy()
    
    fact['order_date_int'] = fact['order_date'].dt.strftime('%Y%m%d').astype(int)
    fact['ship_date_int']  = fact['ship_date'].dt.strftime('%Y%m%d').astype(int)
    
    fact = fact.merge(
        dim_date_lookup.rename(columns={'date_sk': 'order_date_sk', 'full_date': 'order_date_match'}),
        left_on='order_date_int', right_on='order_date_sk', how='left'
    )
    
    fact = fact.merge(
        dim_date_lookup.rename(columns={'date_sk': 'ship_date_sk', 'full_date': 'ship_date_match'}),
        left_on='ship_date_int', right_on='ship_date_sk', how='left'
    )
    
    # ── Select only the columns the fact table needs ───────────────────────────
    fact_sales = fact[[
        'order_id',
        'order_date_sk',
        'ship_date_sk',
        'customer_sk',
        'product_sk',
        'location_sk',
        'ship_mode',
        'quantity',
        'sales',
        'discount',
        'profit'
    ]].copy()
    
    # Rename sales → sales_amount to match the PostgreSQL column name
    fact_sales = fact_sales.rename(columns={'sales': 'sales_amount'})
    
    logger.info(f"fact_sales built: {len(fact_sales):,} rows.")
    return fact_sales


# ══════════════════════════════════════════════════════════════════════════════
# TRANSFORM — STEP 4: VALIDATE BEFORE LOADING
# ══════════════════════════════════════════════════════════════════════════════

def validate_transformed_data(
    dim_customer: pd.DataFrame,
    dim_product : pd.DataFrame,
    dim_location: pd.DataFrame,
    dim_date    : pd.DataFrame,
    fact_sales  : pd.DataFrame
) -> bool:
    """
    Runs a suite of data quality checks before loading into PostgreSQL.
    Returns True if all checks pass, raises an error if any fail.
    
    Think of this as your quality gate — nothing loads until it passes.
    """
    logger.info("Running pre-load validation checks...")
    passed = True
    
    print("\n" + "="*60)
    print("PRE-LOAD VALIDATION REPORT")
    print("="*60)
    
    # Check 1: No nulls in surrogate keys in fact table
    sk_columns = ['order_date_sk', 'ship_date_sk', 'customer_sk', 
                  'product_sk', 'location_sk']
    for col in sk_columns:
        null_count = fact_sales[col].isnull().sum()
        if null_count > 0:
            logger.error(f"❌ FAIL: {null_count} null values in fact_sales.{col}")
            passed = False
        else:
            print(f"✅ {col}: no nulls")
    
    # Check 2: Row counts are reasonable
    print(f"\n📊 Row counts:")
    print(f"   dim_customer : {len(dim_customer):>6,} rows")
    print(f"   dim_product  : {len(dim_product):>6,} rows")
    print(f"   dim_location : {len(dim_location):>6,} rows")
    print(f"   dim_date     : {len(dim_date):>6,} rows")
    print(f"   fact_sales   : {len(fact_sales):>6,} rows")
    
    # Check 3: No negative quantities
    neg_qty = (fact_sales['quantity'] < 0).sum()
    if neg_qty > 0:
        logger.error(f"❌ FAIL: {neg_qty} rows with negative quantity in fact_sales")
        passed = False
    else:
        print(f"\n✅ quantity: no negative values")
    
    # Check 4: Discount values between 0 and 1
    bad_discount = ((fact_sales['discount'] < 0) | (fact_sales['discount'] > 1)).sum()
    if bad_discount > 0:
        logger.error(f"❌ FAIL: {bad_discount} rows with discount outside [0,1]")
        passed = False
    else:
        print(f"✅ discount: all values within [0, 1]")
    
    # Check 5: No duplicate surrogate keys in dimensions
    for name, dim, sk_col in [
        ('dim_customer', dim_customer, 'customer_sk'),
        ('dim_product',  dim_product,  'product_sk'),
        ('dim_location', dim_location, 'location_sk'),
        ('dim_date',     dim_date,     'date_sk'),
    ]:
        dupes = dim[sk_col].duplicated().sum()
        if dupes > 0:
            logger.error(f"❌ FAIL: {dupes} duplicate surrogate keys in {name}")
            passed = False
        else:
            print(f"✅ {name}.{sk_col}: no duplicate surrogate keys")
    
    # Check 6: Business metric sanity — total revenue should be positive
    total_revenue = fact_sales['sales_amount'].sum()
    print(f"\n💰 Total revenue in dataset : ${total_revenue:>12,.2f}")
    print(f"💰 Total profit in dataset  : ${fact_sales['profit'].sum():>12,.2f}")
    print(f"💰 Overall profit margin    : {(fact_sales['profit'].sum() / total_revenue * 100):.1f}%")
    
    print("\n" + "="*60)
    
    if passed:
        logger.info("✅ All validation checks passed. Ready to load.")
    else:
        logger.error("❌ Validation failed. Fix errors before loading.")
    
    return passed
# ══════════════════════════════════════════════════════════════════════════════
# LOAD
# ══════════════════════════════════════════════════════════════════════════════

def load_table(
    df        : pd.DataFrame,
    table_name: str,
    engine,
    if_exists : str = 'append'
) -> None:
    """
    Loads a single DataFrame into a PostgreSQL table.
    
    if_exists='append' adds rows without dropping the table.
    if_exists='replace' would DROP and recreate the table — avoid this
    because it would also drop your foreign key constraints.
    
    We load dimensions first, then the fact table. Order matters because
    PostgreSQL will reject fact rows that reference non-existent dimension keys.
    """
    logger.info(f"Loading {len(df):,} rows into {table_name}...")
    
    df.to_sql(
        name      = table_name,
        con       = engine,
        if_exists = if_exists,
        index     = False,      # don't write pandas index as a column
        method    = 'multi',    # batch insert — much faster than row-by-row
        chunksize = 1000        # insert 1,000 rows at a time
    )
    
    logger.info(f"✅ {table_name} loaded successfully.")


def load_all_tables(
    engine      ,
    dim_customer: pd.DataFrame,
    dim_product : pd.DataFrame,
    dim_location: pd.DataFrame,
    dim_date    : pd.DataFrame,
    fact_sales  : pd.DataFrame
) -> None:
    """
    Loads all dimension tables first, then the fact table.
    Truncates existing data before loading to allow clean re-runs.
    """
    logger.info("Starting load phase...")
    
    with engine.connect() as conn:
        # Truncate in reverse dependency order (fact first, then dims)
        # CASCADE handles FK dependencies automatically
        logger.info("Truncating existing tables for clean reload...")
        conn.execute(text("TRUNCATE TABLE fact_sales CASCADE;"))
        conn.execute(text("TRUNCATE TABLE dim_customer, dim_product, dim_location, dim_date CASCADE;"))
        conn.commit()
    
    # Load dimensions first (fact table FKs depend on these existing)
    load_table(dim_date,     'dim_date',     engine)
    load_table(dim_customer, 'dim_customer', engine)
    load_table(dim_product,  'dim_product',  engine)
    load_table(dim_location, 'dim_location', engine)
    
    # Load fact table last
    load_table(fact_sales,   'fact_sales',   engine)
    
    logger.info("✅ All tables loaded successfully.")


def verify_load(engine) -> None:
    """
    Post-load verification: queries row counts from PostgreSQL and prints
    a summary. Confirms that what we inserted is what the database received.
    """
    logger.info("Running post-load verification...")
    
    tables = ['dim_date', 'dim_customer', 'dim_product', 'dim_location', 'fact_sales']
    
    print("\n" + "="*60)
    print("POST-LOAD VERIFICATION")
    print("="*60)
    
    with engine.connect() as conn:
        for table in tables:
            result = conn.execute(text(f"SELECT COUNT(*) FROM {table}"))
            count  = result.scalar()
            print(f"   {table:<20}: {count:>6,} rows in PostgreSQL")
        
        # Spot check: sample 3 rows from fact_sales with joined dimension labels
        print("\n📋 Sample fact_sales rows (with dimension labels):")
        sample_query = text("""
            SELECT 
                fs.order_id,
                dd.full_date        AS order_date,
                dc.customer_name,
                dp.product_name,
                dl.state,
                fs.sales_amount,
                fs.profit
            FROM fact_sales fs
            JOIN dim_date     dd ON fs.order_date_sk = dd.date_sk
            JOIN dim_customer dc ON fs.customer_sk   = dc.customer_sk
            JOIN dim_product  dp ON fs.product_sk    = dp.product_sk
            JOIN dim_location dl ON fs.location_sk   = dl.location_sk
            LIMIT 3;
        """)
        sample = pd.read_sql(sample_query, conn)
        print(sample.to_string(index=False))
    
    print("="*60 + "\n")
# ══════════════════════════════════════════════════════════════════════════════
# MAIN — ORCHESTRATES THE FULL PIPELINE
# ══════════════════════════════════════════════════════════════════════════════

def main():
    """
    Runs the full ETL pipeline in sequence:
    1. Extract  → load and audit raw CSV
    2. Transform → clean, build dimensions and fact table, validate
    3. Load      → push to PostgreSQL, verify row counts
    """
    start_time = datetime.now()
    logger.info("="*50)
    logger.info("RETAIL ANALYTICS ETL PIPELINE STARTING")
    logger.info("="*50)
    
    # ── 1. EXTRACT ─────────────────────────────────────────────────────────────
    raw_df = extract_raw_data(RAW_DATA_PATH)
    
    # ── 2. TRANSFORM ───────────────────────────────────────────────────────────
    clean_df     = clean_data(raw_df)
    
    dim_customer = build_dim_customer(clean_df)
    dim_product  = build_dim_product(clean_df)
    dim_location = build_dim_location(clean_df)
    dim_date     = build_dim_date(clean_df)
    fact_sales   = build_fact_sales(
                       clean_df, dim_customer, 
                       dim_product, dim_location, dim_date
                   )
    
    # Quality gate — stop here if validation fails
    is_valid = validate_transformed_data(
        dim_customer, dim_product, dim_location, dim_date, fact_sales
    )
    if not is_valid:
        logger.error("Pipeline halted. Fix validation errors before loading.")
        return
    
    # ── 3. LOAD ────────────────────────────────────────────────────────────────
    engine = get_db_engine()
    load_all_tables(engine, dim_customer, dim_product, dim_location, 
                    dim_date, fact_sales)
    verify_load(engine)
    
    # ── Pipeline complete ──────────────────────────────────────────────────────
    elapsed = (datetime.now() - start_time).seconds
    logger.info(f"Pipeline completed successfully in {elapsed}s.")
    logger.info("="*50)


if __name__ == "__main__":
    main()
