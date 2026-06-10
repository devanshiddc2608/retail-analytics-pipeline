# Retail Analytics Transformation — Consulting Brief
**Prepared by:** Devanshi  
**Date:** June 2026  
**Engagement type:** BI Strategy & Analytics Implementation  
**Dataset:** Sample Superstore | 9,994 transactions | FY2014–2017

---

## Executive Summary

A mid-size US retail business operating across four regions — East, West, Central, and South — was generating $2.3M in revenue across three product categories but lacked the analytical infrastructure to answer basic strategic questions: which products are profitable, which customers drive growth, and where is the business headed.

This engagement delivered an end-to-end business intelligence solution spanning a PostgreSQL star schema data warehouse, a Python ETL pipeline, a SQL analytics layer, and a three-page Power BI executive dashboard — augmented with a 90-day Prophet revenue forecast. The solution enables leadership to move from gut-feel decisions to evidence-based strategy in a matter of minutes rather than weeks.

---

## Key Business Findings

### Finding 1 — Furniture Is a Margin Destruction Problem
Furniture operates at 2.48% profit margin vs 17%+ for Technology and Office Supplies — driven by average discounts of 17% 
with individual transactions discounted up to 80%. The Tables sub-category specifically operates at a **negative margin**, meaning the business is selling below cost. Root cause analysis confirms that average discounts on Tables exceed 40%, consistently pushing transactions into loss-making territory. This is not a demand problem — it is a discounting policy 
problem.

### Finding 2 — The Top 20% of Customers Generate ~60% of Revenue
Customer segmentation analysis reveals a classic Pareto distribution. Approximately 159 customers (20% of the base) account for the majority of lifetime revenue. These High Value customers skew heavily toward the Corporate segment with significantly higher average order values than Consumer segment buyers. The business has no current mechanism to identify, prioritise, or retain this cohort — representing a material CRM gap.

### Finding 3 — Q4 Seasonality Is Reliable and Underutilised
November and December consistently outperform all other months across all four years of data, driven by holiday season demand — particularly in Technology and Office Supplies. Despite this predictable seasonal pattern, there is no evidence of forward inventory positioning or targeted promotional strategy aligned to it. The 90-day Prophet forecast projects this pattern continuing into the next cycle with high confidence.

### Finding 4 — The West Region Leads Revenue but the East Leads Margin
The West region generates the highest absolute revenue but the East region delivers superior profit margins. This divergence suggests the West may be growing volume through aggressive discounting — a pattern consistent with Finding 1. Regional discount policy requires standardisation.

### Finding 5 — Technology Delivers Disproportionate Profit
Technology represents 36% of revenue but a disproportionate share of profit due to its 17% margin — the highest of any category. Phones and Copiers are the standout sub-categories. Increasing Technology's share of the product mix is the highest-leverage revenue quality improvement available to the business.

---

## Strategic Recommendations

### Recommendation 1 — Implement a Discount Cap Policy on Furniture
**Action:** Cap discounts on all Furniture products at 20%. Remove authorisation for field sales to apply discounts above this threshold without CFO approval.  
**Expected impact:** Based on historical margin analysis, eliminating discounts above 20% on Tables alone would recover an estimated $15,000–$25,000 in annual profit — converting the sub-category from loss-making to marginally profitable without requiring any change to pricing, product mix, or sales volume.  
**Owner:** CFO + Sales Director  
**Timeline:** 30 days to implement policy, 90 days to measure impact

### Recommendation 2 — Build a High Value Customer Retention Programme
**Action:** Use the customer segmentation output from this dashboard to identify the top 159 customers by lifetime value. Assign dedicated account managers to the top 50. Implement a quarterly business review cadence for Corporate segment High Value customers.  
**Expected impact:** A 5% improvement in retention among High Value customers — roughly 8 customers — would protect approximately $80,000 in annual revenue based on average lifetime spend.  
**Owner:** Marketing Director + Sales  
**Timeline:** 60 days to assign accounts, 6 months to measure churn delta

### Recommendation 3 — Shift Q4 Marketing Investment to Technology
**Action:** Reallocate 30% of Q4 promotional budget from Furniture to Technology, aligned to the November-December seasonal peak confirmed in the forecast model.  
**Expected impact:** Technology's superior margin means each additional dollar of Q4 Technology revenue generates approximately 8.5x more profit than an equivalent dollar of Furniture revenue at current discount rates. Even modest volume shift materially improves Q4 P&L.  
**Owner:** Marketing Director  
**Timeline:** Implement before Q4 planning cycle (August)

---

## Solution Architecture

| Layer | Technology | Purpose |
|---|---|---|
| Data Warehouse | PostgreSQL 16 | Star schema — 1 fact, 4 dimensions |
| ETL Pipeline | Python 3.11, pandas, SQLAlchemy | Extract, transform, load |
| Analytics Layer | SQL (7 analytical queries + 1 view) | Business metric computation |
| BI Dashboard | Power BI Desktop | Executive reporting — 3 pages |
| Forecasting | Python Prophet | 90-day revenue forecast |
| Version Control | GitHub | Full project documentation |

---

## Forecast Summary

The 90-day Prophet revenue forecast projects continued growth consistent with the historical trend, with a clear Q4 seasonal 
uplift anticipated in November. The 80% confidence interval reflects genuine uncertainty at 90-day horizon — the point 
forecast should be treated as a planning baseline, not a guarantee. Key risk to forecast: any change in discount policy 
(per Recommendation 1) would positively shift actuals above the modelled baseline.

---

*This brief was prepared as part of a BI consulting portfolio engagement. All figures derived from the Sample Superstore dataset.*