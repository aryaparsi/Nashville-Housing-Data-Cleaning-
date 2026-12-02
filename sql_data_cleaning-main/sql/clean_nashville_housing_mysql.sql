-- =====================================================================
-- Nashville Housing Data Cleaning -- MySQL 8.0 version
-- Dataset : Nashville, TN property sale records (56,477 rows, 19 cols)
-- Engine  : MySQL 8.0+ (uses STR_TO_DATE, SUBSTRING_INDEX, window
--           functions and ALTER TABLE ... DROP COLUMN -- all native
--           to MySQL, no custom functions required)
--
-- Run via run_pipeline_mysql.py, which creates and loads the
-- `nashville_housing` table before this script executes.
-- =====================================================================

-- ---------------------------------------------------------------------
-- STEP -1: Index ParcelID
-- Step 2 below self-joins the table on ParcelID for ~56K rows. Without
-- an index that join is a full table scan against itself (slow); with
-- one it's a fast lookup. Worth doing explicitly and worth mentioning
-- in an interview as a deliberate performance decision.
-- ---------------------------------------------------------------------
CREATE INDEX idx_parcel_id ON nashville_housing (ParcelID);


-- ---------------------------------------------------------------------
-- STEP 0: Clean and re-type SalePrice
-- Raw values mix plain numbers ("240000") with formatted ones
-- ("$120,000 ", with a dollar sign, thousands comma and trailing
-- space). Strip the non-numeric characters, then convert the column
-- from text to a real numeric type.
-- ---------------------------------------------------------------------
UPDATE nashville_housing
SET SalePrice = REPLACE(REPLACE(REPLACE(TRIM(SalePrice), '$', ''), ',', ''), ' ', '');

ALTER TABLE nashville_housing MODIFY COLUMN SalePrice BIGINT;


-- ---------------------------------------------------------------------
-- STEP 1: Standardize SaleDate into a real DATE column
-- Raw values look like "April 9, 2013" -> STR_TO_DATE handles this
-- natively in MySQL (SQLite needs a workaround for this; MySQL doesn't).
-- ---------------------------------------------------------------------
ALTER TABLE nashville_housing ADD COLUMN sale_date_clean DATE;

UPDATE nashville_housing
SET sale_date_clean = STR_TO_DATE(SaleDate, '%M %e, %Y');


-- ---------------------------------------------------------------------
-- STEP 2: Backfill missing PropertyAddress values
-- Rows sharing the same ParcelID are the same physical property, so if
-- one row is missing an address, copy it from another row with the
-- same ParcelID that has it.
-- ---------------------------------------------------------------------
UPDATE nashville_housing a
JOIN nashville_housing b
  ON a.ParcelID = b.ParcelID
  AND a.UniqueID <> b.UniqueID
SET a.PropertyAddress = b.PropertyAddress
WHERE (a.PropertyAddress IS NULL OR TRIM(a.PropertyAddress) = '')
  AND b.PropertyAddress IS NOT NULL
  AND TRIM(b.PropertyAddress) <> '';


-- ---------------------------------------------------------------------
-- STEP 3: Split PropertyAddress ("STREET, CITY") into two columns
-- SUBSTRING_INDEX(x, ',', 1)  -> everything before the first comma
-- SUBSTRING_INDEX(x, ',', -1) -> everything after the last comma
-- ---------------------------------------------------------------------
ALTER TABLE nashville_housing
  ADD COLUMN property_split_address VARCHAR(255),
  ADD COLUMN property_split_city    VARCHAR(255);

UPDATE nashville_housing
SET property_split_address = TRIM(SUBSTRING_INDEX(PropertyAddress, ',', 1)),
    property_split_city    = TRIM(SUBSTRING_INDEX(PropertyAddress, ',', -1))
WHERE PropertyAddress IS NOT NULL AND TRIM(PropertyAddress) <> '';


-- ---------------------------------------------------------------------
-- STEP 4: Split OwnerAddress ("STREET, CITY, STATE") into three columns
-- ---------------------------------------------------------------------
ALTER TABLE nashville_housing
  ADD COLUMN owner_split_address VARCHAR(255),
  ADD COLUMN owner_split_city    VARCHAR(255),
  ADD COLUMN owner_split_state   VARCHAR(10);

UPDATE nashville_housing
SET owner_split_address = TRIM(SUBSTRING_INDEX(OwnerAddress, ',', 1)),
    owner_split_city    = TRIM(SUBSTRING_INDEX(SUBSTRING_INDEX(OwnerAddress, ',', 2), ',', -1)),
    owner_split_state   = TRIM(SUBSTRING_INDEX(OwnerAddress, ',', -1))
WHERE OwnerAddress IS NOT NULL AND TRIM(OwnerAddress) <> '';


-- ---------------------------------------------------------------------
-- STEP 5: Standardize SoldAsVacant to Yes / No (raw data mixes Y/N/Yes/No)
-- ---------------------------------------------------------------------
UPDATE nashville_housing
SET SoldAsVacant = CASE SoldAsVacant
                        WHEN 'Y' THEN 'Yes'
                        WHEN 'N' THEN 'No'
                        ELSE SoldAsVacant
                    END;


-- ---------------------------------------------------------------------
-- STEP 6: Remove duplicate rows
-- A true duplicate = same parcel, address, price, sale date and legal
-- reference. Keep the first occurrence (lowest UniqueID) of each group.
-- MySQL can't DELETE directly from the same table a window function
-- reads from, so the ranked result is joined in as a derived table.
-- ---------------------------------------------------------------------
DELETE nh FROM nashville_housing nh
JOIN (
    SELECT UniqueID,
           ROW_NUMBER() OVER (
               PARTITION BY ParcelID, property_split_address, SalePrice,
                            sale_date_clean, LegalReference
               ORDER BY UniqueID
           ) AS rn
    FROM nashville_housing
) ranked ON nh.UniqueID = ranked.UniqueID
WHERE ranked.rn > 1;


-- ---------------------------------------------------------------------
-- STEP 7: Drop the raw/unstandardized columns now that clean versions exist
-- ---------------------------------------------------------------------
ALTER TABLE nashville_housing
  DROP COLUMN OwnerAddress,
  DROP COLUMN TaxDistrict,
  DROP COLUMN PropertyAddress,
  DROP COLUMN SaleDate;
