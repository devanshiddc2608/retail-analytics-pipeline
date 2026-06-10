# Retail Analytics Pipeline
### From Data Warehouse to Executive Dashboard

![Python](https://img.shields.io/badge/Python-3.11-blue?logo=python)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-blue?logo=postgresql)
![Power BI](https://img.shields.io/badge/Power%20BI-Dashboard-yellow?logo=powerbi)
![Prophet](https://img.shields.io/badge/Forecast-Prophet-green)
![Status](https://img.shields.io/badge/Status-Complete-brightgreen)

---

## Business Problem

A US retail business operating across four regions was generating 
$2.3M in annual revenue with no analytical infrastructure to answer 
strategic questions: which products are profitable, which customers 
drive growth, and where is the business headed?

This project delivers a complete BI solution — from raw transactional 
data to executive dashboard — the way a Big 4 consulting analyst would 
approach it.

---

## Key Insights Discovered

- 🔴 **Furniture Tables sub-category operates at negative profit margin** 
  driven by discounts exceeding 40% — direct P&L risk
- 👥 **Top 20% of customers generate ~60% of revenue** — 
  no current retention mechanism exists for this cohort  
- 📈 **Q4 seasonal revenue spike is consistent and predictable** — 
  underutilised for inventory and promotional planning
- 💡 **Technology delivers 17% margin vs Furniture's 2%** — 
  product mix shift is the highest-leverage profitability lever

---

## Solution Architecture

```
Raw CSV → Python ETL → PostgreSQL Star Schema → SQL Analytics → Power BI Dashboard
                                                              → Prophet Forecast
```

| Layer | Technology |
|---|---|
| Data Warehouse | PostgreSQL 16 — star schema (1 fact, 4 dimensions) |
| ETL Pipeline | Python — pandas, SQLAlchemy, psycopg2 |
| Analytics | SQL — CTEs, window functions, YoY growth |
| Dashboard | Power BI Desktop — 3-page executive report |
| Forecasting | Prophet — 90-day forecast with confidence intervals |

---

## Star Schema Design

```
                    ┌─────────────┐
                    │  dim_date   │
                    └──────┬──────┘
                           │
┌──────────────┐   ┌───────▼───────┐   ┌──────────────┐
│ dim_customer │◄──│  fact_sales   │──►│  dim_product │
└──────────────┘   └───────┬───────┘   └──────────────┘
                           │
                    ┌──────▼──────┐
                    │ dim_location│
                    └─────────────┘

Grain: one row per order line item
Fact measures: sales_amount, profit, quantity, discount
```

---

## Dashboard Pages

**Page 1 — Executive Summary**
KPI cards, monthly revenue trend, regional performance, 
category scatter plot (revenue vs margin)

**Page 2 — Product Deep Dive**
Sub-category matrix with traffic-light margin formatting, 
performance bubble chart, top/bottom 10 products by margin

**Page 3 — Customer & Geographic Intelligence**
Customer value tier segmentation, state revenue treemap, 
customer trend, segment performance summary

**Page 4 — Revenue Forecast**
90-day Prophet forecast with 80% confidence interval

---

## Repository Structure

```
├── etl/
│   ├── pipeline.py        # Full ETL — extract, transform, load
│   └── forecast.py        # Prophet 90-day revenue forecast
├── sql/
│   ├── create_tables.sql  # Star schema DDL
│   └── analytics_queries.sql  # 7 analytical queries
├── data/
│   └── forecast_output.csv    # Forecast results for Power BI
├── dashboard/
│   └── retail_analytics_dashboard.pbix
└── consulting_brief.md    # One-page client deliverable
```

---

## Setup Instructions

**1. Clone the repository**
```bash
git clone https://github.com/devanshiddc2608/retail-analytics-pipeline.git
cd retail-analytics-pipeline
```

**2. Install dependencies**
```bash
pip install -r requirements.txt
```

**3. Configure environment**
Create a `.env` file in the project root:
```
DB_HOST=localhost
DB_PORT=5432
DB_NAME=retail_dw
DB_USER=postgres
DB_PASSWORD=your_password
```

**4. Set up PostgreSQL**
Run `sql/create_tables.sql` in pgAdmin against a database 
named `retail_dw`.

**5. Download the dataset**
Download `Sample - Superstore.csv` from Kaggle and place 
it in the `data/` folder.

**6. Run the ETL pipeline**
```bash
python etl/pipeline.py
```

**7. Run the forecast**
```bash
python etl/forecast.py
```

**8. Open the dashboard**
Open `dashboard/retail_analytics_dashboard.pbix` in 
Power BI Desktop and click Refresh.

---

## Author

**Devanshi** | MBA — IT | SICSR Pune  
[LinkedIn](https://www.linkedin.com/in/devanshi-chauhan-879031230/) | 
[Portfolio](https://devanshiddc2608.github.io)