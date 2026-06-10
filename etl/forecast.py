"""
Retail Revenue Forecast — 90-Day Prophet Model
================================================
Purpose : Build a 90-day revenue forecast using Facebook Prophet,
          export results for Power BI visualisation, and generate
          a forecast summary report.
Author  : Devanshi
Input   : PostgreSQL retail_dw database (fact_sales + dim_date)
Output  : data/forecast_output.csv
"""

import pandas as pd
import numpy as np
from prophet import Prophet
from prophet.diagnostics import cross_validation, performance_metrics
from sqlalchemy import create_engine, text
from dotenv import load_dotenv
import os
import logging
import matplotlib
matplotlib.use('Agg')  # non-interactive backend — prevents plot window popup
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
import warnings
warnings.filterwarnings('ignore')  # suppress Prophet's verbose stan output

# ── Logging setup ──────────────────────────────────────────────────────────────
logging.basicConfig(
    level   = logging.INFO,
    format  = "%(asctime)s | %(levelname)s | %(message)s",
    datefmt = "%Y-%m-%d %H:%M:%S"
)
logger = logging.getLogger(__name__)

load_dotenv()

# ── Constants ──────────────────────────────────────────────────────────────────
FORECAST_HORIZON_DAYS = 90
OUTPUT_PATH           = "data/forecast_output.csv"
PLOT_PATH             = "data/forecast_plot.png"


# ══════════════════════════════════════════════════════════════════════════════
# STEP 1 — EXTRACT DAILY REVENUE FROM WAREHOUSE
# ══════════════════════════════════════════════════════════════════════════════

def load_daily_revenue() -> pd.DataFrame:
    """
    Pulls daily aggregated revenue from the data warehouse.
    
    Prophet requires exactly two columns:
    - 'ds' : the date column (datetime)
    - 'y'  : the value to forecast (revenue)
    
    We aggregate to daily level because that's the finest grain
    that makes sense for a 90-day business forecast.
    """
    logger.info("Loading daily revenue from warehouse...")
    
    db_url = (
        f"postgresql+psycopg2://"
        f"{os.getenv('DB_USER')}:{os.getenv('DB_PASSWORD')}"
        f"@{os.getenv('DB_HOST')}:{os.getenv('DB_PORT')}"
        f"/{os.getenv('DB_NAME')}"
    )
    engine = create_engine(db_url)
    
    query = text("""
        SELECT
            dd.full_date                    AS ds,
            COALESCE(SUM(fs.sales_amount), 0) AS y
        FROM dim_date dd
        LEFT JOIN fact_sales fs 
            ON dd.date_sk = fs.order_date_sk
        WHERE dd.full_date BETWEEN 
            (SELECT MIN(full_date) FROM dim_date) AND
            (SELECT MAX(full_date) FROM dim_date)
        GROUP BY dd.full_date
        ORDER BY dd.full_date
    """)
    
    # LEFT JOIN from dim_date ensures every calendar date appears
    # even days with no orders (revenue = 0 via COALESCE)
    df = pd.read_sql(query, engine)
    df['ds'] = pd.to_datetime(df['ds'])
    
    logger.info(f"Loaded {len(df):,} daily records.")
    logger.info(f"Date range: {df['ds'].min().date()} → {df['ds'].max().date()}")
    logger.info(f"Total revenue in dataset: ${df['y'].sum():,.2f}")
    logger.info(f"Average daily revenue: ${df['y'].mean():,.2f}")
    
    return df


# ══════════════════════════════════════════════════════════════════════════════
# STEP 2 — EXPLORE THE TIME SERIES BEFORE MODELLING
# ══════════════════════════════════════════════════════════════════════════════

def explore_time_series(df: pd.DataFrame) -> None:
    """
    Prints a quick statistical summary of the time series.
    Understanding your data before modelling is non-negotiable —
    you should know if it has trend, seasonality, and outliers
    before asking a model to forecast it.
    """
    print("\n" + "="*60)
    print("TIME SERIES EXPLORATION")
    print("="*60)
    
    # Basic stats
    print(f"\n📅 Date range    : {df['ds'].min().date()} → {df['ds'].max().date()}")
    print(f"📊 Total days    : {len(df):,}")
    print(f"💰 Mean daily rev: ${df['y'].mean():,.2f}")
    print(f"💰 Median daily  : ${df['y'].median():,.2f}")
    print(f"💰 Max daily rev : ${df['y'].max():,.2f} on {df.loc[df['y'].idxmax(), 'ds'].date()}")
    print(f"💰 Zero-rev days : {(df['y'] == 0).sum():,} days")
    
    # Monthly aggregation to spot seasonality
    monthly = df.copy()
    monthly['year_month'] = monthly['ds'].dt.to_period('M')
    monthly_agg = monthly.groupby('year_month')['y'].sum().reset_index()
    
    print(f"\n📈 Monthly revenue summary:")
    print(f"   Highest month : {monthly_agg.loc[monthly_agg['y'].idxmax(), 'year_month']} "
          f"(${monthly_agg['y'].max():,.0f})")
    print(f"   Lowest month  : {monthly_agg.loc[monthly_agg['y'].idxmin(), 'year_month']} "
          f"(${monthly_agg['y'].min():,.0f})")
    
    # Year over year growth
    yearly = df.copy()
    yearly['year'] = yearly['ds'].dt.year
    yearly_agg = yearly.groupby('year')['y'].sum()
    print(f"\n📈 Annual revenue:")
    for year, rev in yearly_agg.items():
        print(f"   {year}: ${rev:,.0f}")
    
    print("="*60 + "\n")


# ══════════════════════════════════════════════════════════════════════════════
# STEP 3 — BUILD AND FIT THE PROPHET MODEL
# ══════════════════════════════════════════════════════════════════════════════

def build_prophet_model(df: pd.DataFrame) -> Prophet:
    """
    Configures and fits a Prophet forecasting model.
    
    Prophet decomposes the time series into three components:
    - Trend      : the overall direction (growing, flat, declining)
    - Seasonality: repeating patterns (weekly, yearly)
    - Holidays   : special calendar events that spike or dip revenue
    
    We configure each component deliberately rather than using defaults.
    """
    logger.info("Configuring Prophet model...")
    
    model = Prophet(
        
        # Trend configuration
        # 'linear' assumes revenue grows/declines at a constant rate
        # 'logistic' assumes growth has a ceiling — not appropriate here
        growth = 'linear',
        
        # Changepoint configuration
        # Prophet automatically detects points where the trend changes
        # (e.g. a sudden growth acceleration). 
        # n_changepoints=25 means it looks for up to 25 trend change points
        # changepoint_prior_scale controls flexibility — higher = more reactive
        # to changes but risks overfitting. 0.05 is a conservative default.
        n_changepoints          = 25,
        changepoint_prior_scale = 0.05,
        
        # Seasonality configuration
        # yearly_seasonality=True captures the November-December revenue spike
        # we saw in the SQL analysis — critical for retail forecasting
        yearly_seasonality  = True,
        weekly_seasonality  = True,   # captures Mon-Sun patterns
        daily_seasonality   = False,  # False — daily granularity is too noisy
        
        # Seasonality mode
        # 'multiplicative' means seasonality scales with the trend level
        # (e.g. if revenue doubles, the holiday spike also doubles in absolute $)
        # This is more realistic for retail than 'additive'
        seasonality_mode = 'multiplicative',
        
        # Uncertainty intervals
        # Prophet generates confidence bands around the forecast
        # interval_width=0.80 means 80% confidence interval
        # (the true value should fall within the band 80% of the time)
        interval_width = 0.80
    )
    
    # Add US public holidays as a special regressor
    # Prophet knows US holidays and will model their revenue impact
    # (e.g. Black Friday, Christmas — huge for retail)
    model.add_country_holidays(country_name='US')
    
    logger.info("Fitting Prophet model to historical data...")
    model.fit(df)
    logger.info("Model fitting complete.")
    
    return model


# ══════════════════════════════════════════════════════════════════════════════
# STEP 4 — GENERATE THE 90-DAY FORECAST
# ══════════════════════════════════════════════════════════════════════════════

def generate_forecast(
    model : Prophet,
    df    : pd.DataFrame
) -> pd.DataFrame:
    """
    Creates a future dataframe and generates forecast values.
    
    Prophet's make_future_dataframe() extends the historical date range
    by the specified number of days. The predict() call then returns
    forecast values for BOTH the historical period and the future period —
    which lets us plot actual vs fitted vs forecast in one chart.
    """
    logger.info(f"Generating {FORECAST_HORIZON_DAYS}-day forecast...")
    
    # Create future date range — historical dates + 90 new days
    future = model.make_future_dataframe(
        periods = FORECAST_HORIZON_DAYS,
        freq    = 'D'
    )
    
    # Generate forecast
    forecast = model.predict(future)
    
    # The forecast dataframe contains many internal Prophet columns
    # We keep only the ones we need for Power BI and reporting
    forecast_clean = forecast[[
        'ds',           # date
        'yhat',         # predicted revenue (the point forecast)
        'yhat_lower',   # lower bound of confidence interval
        'yhat_upper',   # upper bound of confidence interval
        'trend',        # the underlying trend component
        'yearly',       # the yearly seasonality component
        'weekly'        # the weekly seasonality component
    ]].copy()
    
    # Clip negative forecast values to zero
    # Revenue cannot be negative — Prophet sometimes predicts negative
    # values for low-activity periods. We floor at zero.
    forecast_clean['yhat']       = forecast_clean['yhat'].clip(lower=0)
    forecast_clean['yhat_lower'] = forecast_clean['yhat_lower'].clip(lower=0)
    forecast_clean['yhat_upper'] = forecast_clean['yhat_upper'].clip(lower=0)
    
    # Add a flag to distinguish historical fitted values from future forecast
    last_historical_date = df['ds'].max()
    forecast_clean['period_type'] = forecast_clean['ds'].apply(
        lambda d: 'Historical' if d <= last_historical_date else 'Forecast'
    )
    
    # Merge actual revenue onto the forecast dataframe for historical rows
    forecast_clean = forecast_clean.merge(
        df[['ds', 'y']].rename(columns={'y': 'actual_revenue'}),
        on  = 'ds',
        how = 'left'
    )
    
    # Summary stats for the forecast period only
    future_only = forecast_clean[forecast_clean['period_type'] == 'Forecast']
    logger.info(f"90-day forecast summary:")
    logger.info(f"  Period    : {future_only['ds'].min().date()} → {future_only['ds'].max().date()}")
    logger.info(f"  Total rev : ${future_only['yhat'].sum():,.0f}")
    logger.info(f"  Daily avg : ${future_only['yhat'].mean():,.0f}")
    logger.info(f"  Lower 80% : ${future_only['yhat_lower'].sum():,.0f}")
    logger.info(f"  Upper 80% : ${future_only['yhat_upper'].sum():,.0f}")
    
    return forecast_clean


# ══════════════════════════════════════════════════════════════════════════════
# STEP 5 — MODEL VALIDATION (CROSS-VALIDATION)
# ══════════════════════════════════════════════════════════════════════════════

def validate_model(model: Prophet, df: pd.DataFrame) -> None:
    """
    Validates forecast accuracy using Prophet's built-in cross-validation.
    
    Cross-validation works by:
    1. Training the model on the first N days of data
    2. Forecasting the next H days
    3. Comparing forecasts to actuals
    4. Repeating this process at multiple cutoff points
    
    This tells you how accurate the model would have been historically,
    which is your honest answer to "how good is this forecast?"
    
    Parameters:
    - initial: train on first 365 days minimum
    - period : re-train every 90 days
    - horizon: evaluate forecast accuracy at 90-day horizon
    """
    logger.info("Running cross-validation (this may take 30-60 seconds)...")
    
    try:
        cv_results = cross_validation(
            model,
            initial = '365 days',
            period  = '90 days',
            horizon = '90 days',
            parallel = None  # set to 'processes' for faster runs on large datasets
        )
        
        metrics = performance_metrics(cv_results)
        
        print("\n" + "="*60)
        print("MODEL VALIDATION — CROSS-VALIDATION RESULTS")
        print("="*60)
        print(f"\n{'Horizon':<15} {'MAE':>10} {'RMSE':>10} {'MAPE':>10}")
        print("-"*45)
        
        # Show metrics at 30, 60, and 90 day horizons
        for horizon_days in [30, 60, 90]:
            horizon_str = f'{horizon_days} days'
            row = metrics[metrics['horizon'] <= pd.Timedelta(f'{horizon_days} days')].tail(1)
            if not row.empty:
                mae  = row['mae'].values[0]
                rmse = row['rmse'].values[0]
                mape = row['mape'].values[0]
                print(f"{horizon_str:<15} ${mae:>9,.0f} ${rmse:>9,.0f} {mape*100:>9.1f}%")
        
        print("\n📊 Metric definitions:")
        print("   MAE  = Mean Absolute Error (average $ error per day)")
        print("   RMSE = Root Mean Square Error (penalises large errors more)")
        print("   MAPE = Mean Absolute Percentage Error (% error — model-agnostic)")
        print("="*60 + "\n")
        
    except Exception as e:
        logger.warning(f"Cross-validation skipped: {e}")
        logger.info("Proceeding without validation metrics.")


# ══════════════════════════════════════════════════════════════════════════════
# STEP 6 — VISUALISE THE FORECAST
# ══════════════════════════════════════════════════════════════════════════════

def plot_forecast(
    forecast : pd.DataFrame,
    df       : pd.DataFrame
) -> None:
    """
    Creates a professional forecast chart showing:
    - Actual daily revenue (historical)
    - Monthly smoothed actuals (cleaner trend line)
    - Prophet point forecast
    - 80% confidence interval band
    - Vertical line separating historical from forecast
    """
    logger.info("Generating forecast plot...")
    
    fig, ax = plt.subplots(figsize=(14, 6))
    fig.patch.set_facecolor('#F8F9FA')
    ax.set_facecolor('#F8F9FA')
    
    # Split into historical and forecast periods
    historical = forecast[forecast['period_type'] == 'Historical']
    future     = forecast[forecast['period_type'] == 'Forecast']
    last_date  = historical['ds'].max()
    
    # Plot actual daily revenue as faint dots (shows volatility)
    ax.scatter(
        df['ds'], df['y'],
        color='#ADB5BD', s=3, alpha=0.4, label='Actual Daily Revenue', zorder=2
    )
    
    # Plot 30-day rolling average of actuals (cleaner trend)
    rolling_avg = df.set_index('ds')['y'].rolling('30D').mean().reset_index()
    ax.plot(
        rolling_avg['ds'], rolling_avg['y'],
        color='#1E3A5F', linewidth=2, label='30-Day Rolling Average', zorder=3
    )
    
    # Plot forecast confidence interval band
    ax.fill_between(
        future['ds'],
        future['yhat_lower'],
        future['yhat_upper'],
        color='#2E86AB', alpha=0.2, label='80% Confidence Interval', zorder=1
    )
    
    # Plot forecast centre line
    ax.plot(
        future['ds'], future['yhat'],
        color='#2E86AB', linewidth=2.5,
        linestyle='--', label='90-Day Forecast', zorder=4
    )
    
    # Vertical line at forecast start
    ax.axvline(
        x=last_date, color='#C1121F',
        linewidth=1.5, linestyle=':', alpha=0.8, label='Forecast Start'
    )
    ax.text(
        last_date, ax.get_ylim()[1] * 0.95,
        '  Forecast\n  Start',
        color='#C1121F', fontsize=9, va='top'
    )
    
    # Formatting
    ax.set_title(
        'Retail Revenue — Historical Actuals & 90-Day Prophet Forecast',
        fontsize=14, fontweight='bold', color='#1A1A2E', pad=15
    )
    ax.set_xlabel('Date', fontsize=11, color='#6C757D')
    ax.set_ylabel('Daily Revenue (USD)', fontsize=11, color='#6C757D')
    ax.yaxis.set_major_formatter(
        plt.FuncFormatter(lambda x, _: f'${x:,.0f}')
    )
    ax.xaxis.set_major_formatter(mdates.DateFormatter('%b %Y'))
    ax.xaxis.set_major_locator(mdates.MonthLocator(interval=3))
    plt.xticks(rotation=45)
    
    ax.legend(loc='upper left', fontsize=9, framealpha=0.9)
    ax.grid(axis='y', color='#E0E0E0', linestyle='--', alpha=0.7)
    ax.spines[['top', 'right']].set_visible(False)
    
    plt.tight_layout()
    plt.savefig(PLOT_PATH, dpi=150, bbox_inches='tight')
    plt.close()
    
    logger.info(f"Forecast plot saved to: {PLOT_PATH}")


# ══════════════════════════════════════════════════════════════════════════════
# STEP 7 — EXPORT FORECAST OUTPUT FOR POWER BI
# ══════════════════════════════════════════════════════════════════════════════

def export_forecast(forecast: pd.DataFrame) -> None:
    """
    Exports the forecast dataframe to CSV for Power BI consumption.
    
    Power BI will load this CSV and use it to display the actual vs
    forecast line chart with confidence interval shading.
    
    Columns exported:
    - ds             : date
    - actual_revenue : real revenue (historical rows only, blank for future)
    - yhat           : Prophet point forecast
    - yhat_lower     : lower confidence bound
    - yhat_upper     : upper confidence bound
    - period_type    : 'Historical' or 'Forecast'
    """
    logger.info(f"Exporting forecast to {OUTPUT_PATH}...")
    
    export_df = forecast[[
        'ds', 'actual_revenue', 'yhat',
        'yhat_lower', 'yhat_upper', 'period_type'
    ]].copy()
    
    # Round monetary values to 2 decimal places
    for col in ['actual_revenue', 'yhat', 'yhat_lower', 'yhat_upper']:
        export_df[col] = export_df[col].round(2)
    
    export_df.to_csv(OUTPUT_PATH, index=False)
    
    logger.info(f"Forecast exported. {len(export_df):,} rows "
                f"({(export_df['period_type']=='Historical').sum():,} historical + "
                f"{(export_df['period_type']=='Forecast').sum()} forecast days)")


# ══════════════════════════════════════════════════════════════════════════════
# STEP 8 — PRINT FORECAST SUMMARY REPORT
# ══════════════════════════════════════════════════════════════════════════════

def print_forecast_summary(forecast: pd.DataFrame) -> None:
    """
    Prints a plain-English forecast summary — the kind of output
    you'd include in a client email or consulting brief.
    """
    future = forecast[forecast['period_type'] == 'Forecast']
    
    total_forecast   = future['yhat'].sum()
    daily_avg        = future['yhat'].mean()
    lower_total      = future['yhat_lower'].sum()
    upper_total      = future['yhat_upper'].sum()
    peak_day         = future.loc[future['yhat'].idxmax()]
    
    print("\n" + "="*60)
    print("90-DAY REVENUE FORECAST SUMMARY")
    print("="*60)
    print(f"\n📅 Forecast period : {future['ds'].min().date()} → {future['ds'].max().date()}")
    print(f"💰 Point forecast  : ${total_forecast:>12,.0f}")
    print(f"📉 Lower bound 80% : ${lower_total:>12,.0f}")
    print(f"📈 Upper bound 80% : ${upper_total:>12,.0f}")
    print(f"📊 Daily average   : ${daily_avg:>12,.0f}")
    print(f"🔝 Peak day        : {peak_day['ds'].date()} (${peak_day['yhat']:,.0f})")
    print(f"\n⚠️  Forecast limitations:")
    print(f"   • Based on {len(forecast[forecast['period_type']=='Historical']):,} days of historical data")
    print(f"   • Assumes no major business changes (pricing, product mix, market)")
    print(f"   • Confidence interval widens with distance from last known date")
    print(f"   • Holiday effects modelled on US public holidays only")
    print(f"   • Does not account for macroeconomic shocks or promotions")
    print("="*60 + "\n")


# ══════════════════════════════════════════════════════════════════════════════
# MAIN
# ══════════════════════════════════════════════════════════════════════════════

def main():
    logger.info("="*50)
    logger.info("RETAIL REVENUE FORECAST — PROPHET MODEL")
    logger.info("="*50)
    
    # 1. Load data
    df = load_daily_revenue()
    
    # 2. Explore
    explore_time_series(df)
    
    # 3. Build and fit model
    model = build_prophet_model(df)
    
    # 4. Forecast
    forecast = generate_forecast(model, df)
    
    # 5. Validate
    validate_model(model, df)
    
    # 6. Plot
    plot_forecast(forecast, df)
    
    # 7. Export
    export_forecast(forecast)
    
    # 8. Summary
    print_forecast_summary(forecast)
    
    logger.info("Forecast pipeline complete.")
    logger.info(f"Outputs: {OUTPUT_PATH}, {PLOT_PATH}")


if __name__ == "__main__":
    main()