# Nashville Housing – SQL Data Cleaning Pipeline (MySQL)

## What this is
A raw export of 56,477 property-sale records from Nashville, TN has
inconsistent dates, missing addresses, inconsistent price formatting,
mixed Yes/No values, and duplicate rows. This project cleans it into
an analysis-ready MySQL table using SQL, orchestrated by Python, then
feeds a Power BI dashboard directly off the live table.

## Dataset
Public property-sale records for Nashville, TN (2013–2016), 56,477 rows
x 19 columns. Free, publicly available for practice/learning use. CSV
is included in `data/`.

## Problems found in the raw data
- `SaleDate` stored as free text ("April 9, 2013")
- `SalePrice` inconsistently formatted — mixes `240000` with `$120,000 `
  (dollar sign, thousands comma, trailing space)
- 29 rows missing `PropertyAddress`
- Full addresses crammed into single columns instead of split fields
- `SoldAsVacant` mixes `Y`/`N` with `Yes`/`No`
- 104 exact duplicate rows

## Setup
1. Install MySQL Server (Windows: [MySQL Installer](https://dev.mysql.com/downloads/installer/), choose "MySQL Server")
2. Create a database and user:
```sql
CREATE DATABASE portfolio_project;
CREATE USER 'da_user'@'localhost' IDENTIFIED BY 'yourpassword';
GRANT ALL PRIVILEGES ON portfolio_project.* TO 'da_user'@'localhost';
FLUSH PRIVILEGES;
```
3. Edit `DB_CONFIG` at the top of `run_pipeline_mysql.py` with your password
4. `pip install -r requirements.txt`
5. `python run_pipeline_mysql.py`

## How the cleaning works
All logic lives in `sql/clean_nashville_housing_mysql.sql`:
1. **Index `ParcelID`** — the address-backfill step self-joins the table;
   without an index that's a full scan against itself on 56K rows
2. **Clean & re-type `SalePrice`** — strip `$`, commas, spaces; convert
   text → `BIGINT`
3. **Standardize `SaleDate`** via `STR_TO_DATE`
4. **Backfill missing `PropertyAddress`** via self-join on `ParcelID`
5. **Split `PropertyAddress`/`OwnerAddress`** using `SUBSTRING_INDEX`
6. **Standardize `SoldAsVacant`** to `Yes`/`No`
7. **Remove duplicates** using `ROW_NUMBER()` + a derived-table `DELETE...JOIN`
8. **Drop** the now-redundant raw columns

This is native MySQL throughout — no workarounds needed (unlike SQLite,
which lacks `STR_TO_DATE`/`SUBSTRING_INDEX` and needs custom functions).

## Output
- `output/nashville_housing_cleaned_mysql.csv` — cleaned dataset
- `output/cleaning_report_mysql.txt` — before/after summary
- Live table `portfolio_project.nashville_housing` in MySQL — this is
  what the Power BI dashboard connects to directly

## Sample output (actual run)
```
Rows before cleaning : 56,477
Rows after cleaning  : 56,373  (104 duplicate rows removed)
Sale dates that failed to parse : 0

SoldAsVacant standardized value counts:
     No : 51,704
    Yes : 4,669

Top 5 land-use categories by row count (avg sale price):
  SINGLE FAMILY           avg=$     280,493  n=34,119
  RESIDENTIAL CONDO       avg=$     436,393  n=14,064
  VACANT RESIDENTIAL LAND avg=$     375,118  n=3,540
```

## Power BI
See `powerbi/README.md` — connects Power BI Desktop directly to the
MySQL table (not a CSV import) and walks through the exact visuals and
two DAX measures to add.

## Resume bullet points (pick 2–3)
- Designed and ran a MySQL data-cleaning pipeline on a 56K-row dataset,
  resolving missing values, inconsistent price formatting, and 104
  duplicate records using self-joins, window functions, and derived tables
- Indexed key join columns to bring a 56K-row self-join from unusably
  slow to under 6 seconds
- Connected Power BI directly to the cleaned MySQL table to build a
  live, filterable dashboard on sale price trends by property type,
  year, and city

## What to say if an interviewer asks about a specific decision
- **Why index ParcelID?** "The address-backfill step self-joins 56K rows on
  ParcelID — without an index that's effectively a full table scan against
  itself. I added the index and the runtime dropped from unusable to ~6s."
- **Why clean SalePrice separately?** "The raw file wasn't consistently
  formatted — some rows had a `$` and thousands separators. I caught it
  when the column failed to convert to a numeric type, not just by eyeballing it."
- **Why MySQL and not SQL Server?** "Same relational logic — joins, window
  functions, CASE statements — translates directly. MySQL was the free,
  quick-to-set-up option for building this locally."
