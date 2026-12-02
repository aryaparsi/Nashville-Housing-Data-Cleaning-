"""
run_pipeline.py
----------------
Loads the raw Nashville Housing CSV into a local SQLite database,
runs sql/clean_nashville_housing.sql against it, and exports the
cleaned result to output/nashville_housing_cleaned.csv.

Why SQLite instead of SQL Server / MySQL?
Most tutorials for this dataset assume you already have SQL Server
installed. SQLite needs nothing installed (it ships with Python), so
this project can be run and demoed on any machine in under a minute
-- which also makes it easy to show an interviewer live.

Usage:
    python run_pipeline.py
"""

import sqlite3
import logging
from pathlib import Path
from datetime import datetime

import pandas as pd

BASE_DIR = Path(__file__).parent
RAW_CSV = BASE_DIR / "data" / "nashville_housing_raw.csv"
SQL_SCRIPT = BASE_DIR / "sql" / "clean_nashville_housing.sql"
OUTPUT_CSV = BASE_DIR / "output" / "nashville_housing_cleaned.csv"
REPORT_TXT = BASE_DIR / "output" / "cleaning_report.txt"
DB_PATH = BASE_DIR / "output" / "nashville_housing.db"

logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(message)s", force=True)
log = logging.getLogger(__name__)


# ---------------------------------------------------------------------
# Custom SQL functions
# SQLite doesn't ship with date-string parsing or a string-split
# function (things MySQL/SQL Server have natively), so we register
# small Python functions and call them from the SQL script instead.
# ---------------------------------------------------------------------
def parse_date(text):
    """Convert 'April 9, 2013' -> '2013-04-09'. Returns None if it fails."""
    if text is None:
        return None
    try:
        return datetime.strptime(text.strip(), "%B %d, %Y").strftime("%Y-%m-%d")
    except ValueError:
        return None


def split_part(text, delimiter, index):
    """Return the `index`-th piece of `text` split on `delimiter`.
    Works like Python string indexing, so index=-1 means "last piece".
    """
    if text is None or str(text).strip() == "":
        return None
    parts = [p.strip() for p in str(text).split(delimiter)]
    try:
        return parts[index]
    except IndexError:
        return None


def load_raw_data(conn: sqlite3.Connection) -> int:
    df = pd.read_csv(RAW_CSV)
    df.columns = [c.strip() for c in df.columns]  # source file has a stray space in "UniqueID "
    df.to_sql("nashville_housing", conn, if_exists="replace", index=False)
    return len(df)


def run_cleaning_script(conn: sqlite3.Connection):
    sql_text = SQL_SCRIPT.read_text()
    conn.executescript(sql_text)
    conn.commit()


def build_report(conn: sqlite3.Connection, rows_before: int) -> str:
    cur = conn.cursor()
    rows_after = cur.execute("SELECT COUNT(*) FROM nashville_housing").fetchone()[0]
    vacant_counts = cur.execute(
        "SELECT SoldAsVacant, COUNT(*) FROM nashville_housing GROUP BY SoldAsVacant"
    ).fetchall()
    null_dates = cur.execute(
        "SELECT COUNT(*) FROM nashville_housing WHERE sale_date_clean IS NULL"
    ).fetchone()[0]
    avg_price_by_landuse = cur.execute(
        """
        SELECT LandUse, ROUND(AVG(CAST(SalePrice AS FLOAT)), 0) AS avg_price, COUNT(*) AS n
        FROM nashville_housing
        GROUP BY LandUse
        ORDER BY n DESC
        LIMIT 5
        """
    ).fetchall()

    lines = [
        "NASHVILLE HOUSING - CLEANING REPORT",
        "=" * 40,
        f"Rows before cleaning : {rows_before:,}",
        f"Rows after cleaning  : {rows_after:,}  ({rows_before - rows_after} duplicate rows removed)",
        f"Sale dates that failed to parse : {null_dates}",
        "",
        "SoldAsVacant standardized value counts:",
    ]
    lines += [f"  {val:>5} : {cnt:,}" for val, cnt in vacant_counts]
    lines += ["", "Top 5 land-use categories by row count (avg sale price):"]
    lines += [f"  {lu:<20} avg=${price:>12,.0f}  n={n:,}" for lu, price, n in avg_price_by_landuse]

    return "\n".join(lines)


def main():
    OUTPUT_CSV.parent.mkdir(exist_ok=True)
    if DB_PATH.exists():
        DB_PATH.unlink()

    conn = sqlite3.connect(DB_PATH)
    conn.create_function("parse_date", 1, parse_date)
    conn.create_function("split_part", 3, split_part)

    log.info("Loading raw CSV into SQLite ...")
    rows_before = load_raw_data(conn)
    log.info(f"Loaded {rows_before:,} raw rows.")

    log.info("Running cleaning SQL script ...")
    run_cleaning_script(conn)
    log.info("Cleaning complete.")

    log.info("Exporting cleaned data to CSV ...")
    cleaned_df = pd.read_sql_query("SELECT * FROM nashville_housing", conn)
    cleaned_df.to_csv(OUTPUT_CSV, index=False)

    report = build_report(conn, rows_before)
    REPORT_TXT.write_text(report)
    print("\n" + report + "\n")

    log.info(f"Cleaned CSV  -> {OUTPUT_CSV}")
    log.info(f"Report       -> {REPORT_TXT}")
    log.info(f"SQLite DB    -> {DB_PATH}  (open in DB Browser for SQLite to explore/run your own queries)")

    conn.close()


if __name__ == "__main__":
    main()
