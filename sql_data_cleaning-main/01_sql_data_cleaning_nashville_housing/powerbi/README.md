# Power BI Dashboard — Nashville Housing

Connects Power BI directly to your MySQL `nashville_housing` table (not
a CSV import) — this is the part that makes the story "SQL cleaning →
live BI connection" instead of "SQL cleaning → export → import."

## 1. One-time setup
Power BI Desktop needs the **MySQL Connector/NET** driver to talk to
MySQL. Install it once: https://dev.mysql.com/downloads/connector/net/
(pick the MSI installer, default options are fine).

## 2. Connect
1. Power BI Desktop → **Get Data** → **More** → search **MySQL database**
2. Server: `localhost:3306` | Database: `portfolio_project`
3. Enter your `da_user` credentials (same ones from `run_pipeline_mysql.py`)
4. Select the `nashville_housing` table → **Load**

## 3. Build these visuals (in this order — each is one card/chart, nothing fancy)
1. **KPI cards (top row):** Total sale count, Average SalePrice, Total TotalValue
2. **Bar chart:** Average SalePrice by `LandUse` (this is your headline chart —
   it directly answers "what property type sells for the most")
3. **Line chart:** Average SalePrice by year — use `sale_date_clean`,
   set to Year granularity, to show the market trend 2013→2016
4. **Table or map:** Sale count and avg price by `property_split_city`
5. **Slicer:** `SoldAsVacant` (Yes/No) so the dashboard is filterable live —
   this is the one interactive element worth having; don't add more

## 4. Two DAX measures worth adding (shows you know DAX, not just drag-and-drop)
```dax
Avg Sale Price = AVERAGE(nashville_housing[SalePrice])

YoY Price Change % =
VAR CurrentYearAvg = AVERAGE(nashville_housing[SalePrice])
VAR PriorYearAvg =
    CALCULATE(
        AVERAGE(nashville_housing[SalePrice]),
        SAMEPERIODLASTYEAR(nashville_housing[sale_date_clean])
    )
RETURN DIVIDE(CurrentYearAvg - PriorYearAvg, PriorYearAvg)
```

## 5. Save
Save as `nashville_housing_dashboard.pbix` in this folder. That file —
not a screenshot — is what you attach to your resume/portfolio link
(OneDrive/GitHub can host a `.pbix`; GitHub won't preview it but it'll
download).

## What to say if asked about it
"I cleaned the raw data in SQL, then connected Power BI directly to the
MySQL table rather than a static export, so the dashboard reflects the
live cleaned table if the underlying data changes." That one sentence
signals you understand the SQL→BI pipeline as a real workflow, not two
disconnected exercises.
