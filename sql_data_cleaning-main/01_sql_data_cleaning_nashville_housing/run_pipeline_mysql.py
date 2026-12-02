"""
run_pipeline_mysql.py
----------------------
Loads the raw Nashville Housing CSV into a local MySQL database, runs
sql/clean_nashville_housing_mysql.sql against it, and exports the
cleaned result to output/nashville_housing_cleaned.csv.

Prerequisites:
    1. MySQL Server installed and running locally
       (Windows: MySQL Installer -> "MySQL Server" -> https://dev.mysql.com/downloads/installer/)
    2. A database and user created for this project, e.g.:

           CREATE DATABASE portfolio_project;
           CREATE USER 'da_user'@'localhost' IDENTIFIED BY 'yourpassword';
           GRANT ALL PRIVILEGES ON portfolio_project.* TO 'da_user'@'localhost';
           FLUSH PRIVILEGES;

    3. Edit the DB_CONFIG dict below with your host/user/password.
    4. pip install -r requirements.txt

Usage:
    python run_pipeline_mysql.py
"""

import logging
from pathlib import Path

import mysql.connector
import pandas as pd

# ---------------------------------------------------------------------
# EDIT THIS to match your local MySQL setup
# ---------------------------------------------------------------------
DB_CONFIG = {
    "host": "localhost",
    "user": "da_user",
    "password": "yourpassword",
    "database": "portfolio_project",
}

BASE_DIR = Path(__file__).parent
RAW_CSV = BASE_DIR / "data" / "nashville_housing_raw.csv"
SQL_SCRIPT = BASE_DIR / "sql" / "clean_nashville_housing_mysql.sql"
OUTPUT_CSV = BASE_DIR / "output" / "nashville_housing_cleaned_mysql.csv"
REPORT_TXT = BASE_DIR / "output" / "cleaning_report_mysql.txt"

logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(message)s", force=True)
logging.getLogger("mysql.connector").setLevel(logging.WARNING)  # silence its internal debug noise
log = logging.getLogger(__name__)

# Raw column -> MySQL data type, in the exact order they appear in the CSV
COLUMNS = [
    ("UniqueID", "INT PRIMARY KEY"),
    ("ParcelID", "VARCHAR(30)"),
    ("LandUse", "VARCHAR(50)"),
    ("PropertyAddress", "VARCHAR(255)"),
    ("SaleDate", "VARCHAR(30)"),
    ("SalePrice", "VARCHAR(20)"),  # loaded as text: raw file mixes "240000" and "$120,000 " -- cleaned in SQL script
    ("LegalReference", "VARCHAR(30)"),
    ("SoldAsVacant", "VARCHAR(5)"),
    ("OwnerName", "VARCHAR(255)"),
    ("OwnerAddress", "VARCHAR(255)"),
    ("Acreage", "DECIMAL(10,2)"),
    ("TaxDistrict", "VARCHAR(100)"),
    ("LandValue", "DECIMAL(12,2)"),
    ("BuildingValue", "DECIMAL(12,2)"),
    ("TotalValue", "DECIMAL(12,2)"),
    ("YearBuilt", "SMALLINT"),
    ("Bedrooms", "SMALLINT"),
    ("FullBath", "SMALLINT"),
    ("HalfBath", "SMALLINT"),
]


def create_table(cursor):
    cursor.execute("DROP TABLE IF EXISTS nashville_housing")
    col_defs = ", ".join(f"`{name}` {dtype}" for name, dtype in COLUMNS)
    cursor.execute(f"CREATE TABLE nashville_housing ({col_defs})")


def load_raw_data(conn, cursor) -> int:
    df = pd.read_csv(RAW_CSV)
    df.columns = [c.strip() for c in df.columns]  # source file has a stray space in "UniqueID "
    # Cast to object dtype BEFORE replacing NaN with None. On a float64
    # column, `.where(cond, None)` gets coerced right back to NaN because
    # the column stays float64 - it has to be object dtype for a real
    # Python None to survive. Without this, mysql-connector sends the
    # literal string "nan" instead of NULL and MySQL errors out trying
    # to parse it as a column name.
    df = df.astype(object).where(pd.notna(df), None)

    col_names = [name for name, _ in COLUMNS]
    placeholders = ", ".join(["%s"] * len(col_names))
    insert_sql = f"INSERT INTO nashville_housing ({', '.join(col_names)}) VALUES ({placeholders})"

    rows = df[col_names].values.tolist()
    cursor.executemany(insert_sql, rows)
    conn.commit()
    return len(rows)


def run_cleaning_script(conn, cursor):
    sql_text = SQL_SCRIPT.read_text()

    # Strip full-line comments FIRST, then split into statements on ';'.
    # (Splitting first and filtering out chunks that merely *start* with
    # '--' is wrong: a chunk can be several comment lines followed by the
    # real statement, and that whole chunk starts with '--' even though
    # it contains real SQL further down.)
    code_lines = [line for line in sql_text.splitlines() if not line.strip().startswith("--")]
    code_only = "\n".join(code_lines)
    statements = [s.strip() for s in code_only.split(";") if s.strip()]

    for stmt in statements:
        cursor.execute(stmt)
    conn.commit()


def build_report(cursor, rows_before: int) -> str:
    cursor.execute("SELECT COUNT(*) FROM nashville_housing")
    rows_after = cursor.fetchone()[0]

    cursor.execute("SELECT SoldAsVacant, COUNT(*) FROM nashville_housing GROUP BY SoldAsVacant")
    vacant_counts = cursor.fetchall()

    cursor.execute("SELECT COUNT(*) FROM nashville_housing WHERE sale_date_clean IS NULL")
    null_dates = cursor.fetchone()[0]

    cursor.execute(
        """
        SELECT LandUse, ROUND(AVG(SalePrice), 0) AS avg_price, COUNT(*) AS n
        FROM nashville_housing
        GROUP BY LandUse
        ORDER BY n DESC
        LIMIT 5
        """
    )
    avg_price_by_landuse = cursor.fetchall()

    lines = [
        "NASHVILLE HOUSING - CLEANING REPORT (MySQL)",
        "=" * 44,
        f"Rows before cleaning : {rows_before:,}",
        f"Rows after cleaning  : {rows_after:,}  ({rows_before - rows_after} duplicate rows removed)",
        f"Sale dates that failed to parse : {null_dates}",
        "",
        "SoldAsVacant standardized value counts:",
    ]
    lines += [f"  {val:>5} : {cnt:,}" for val, cnt in vacant_counts]
    lines += ["", "Top 5 land-use categories by row count (avg sale price):"]
    lines += [f"  {lu:<20} avg=${float(price):>12,.0f}  n={n:,}" for lu, price, n in avg_price_by_landuse]

    return "\n".join(lines)


def main():
    OUTPUT_CSV.parent.mkdir(exist_ok=True)

    conn = mysql.connector.connect(**DB_CONFIG)
    cursor = conn.cursor()

    log.info("Creating table and loading raw CSV into MySQL ...")
    create_table(cursor)
    rows_before = load_raw_data(conn, cursor)
    log.info(f"Loaded {rows_before:,} raw rows.")

    log.info("Running cleaning SQL script ...")
    run_cleaning_script(conn, cursor)
    log.info("Cleaning complete.")

    log.info("Exporting cleaned data to CSV ...")
    cursor.execute("SELECT * FROM nashville_housing")
    col_names = [d[0] for d in cursor.description]
    cleaned_df = pd.DataFrame(cursor.fetchall(), columns=col_names)
    cleaned_df.to_csv(OUTPUT_CSV, index=False)

    report = build_report(cursor, rows_before)
    REPORT_TXT.write_text(report)
    print("\n" + report + "\n")

    log.info(f"Cleaned CSV -> {OUTPUT_CSV}")
    log.info(f"Report      -> {REPORT_TXT}")
    log.info("Data also lives in MySQL table `nashville_housing` -- this is what you'll point Power BI at.")

    cursor.close()
    conn.close()


if __name__ == "__main__":
    main()
