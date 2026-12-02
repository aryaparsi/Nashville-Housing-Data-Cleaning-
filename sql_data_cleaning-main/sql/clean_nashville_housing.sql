-- =====================================================================
-- Nashville Housing Data Cleaning
-- Dataset : Nashville, TN property sale records (56,477 rows, 19 cols)
-- Engine  : SQLite (run via run_pipeline.py, which loads the raw CSV
--           into a table called nashville_housing before this script
--           executes)
--
-- Two helper functions are registered from Python before this script
-- runs, because plain SQLite doesn't have them built in:
--   parse_date(text)            -> converts "April 9, 2013" to "2013-04-09"
--   split_part(text, delim, i)  -> returns the i-th piece of a delimited
--                                  string (i can be negative, e.g. -1 = last)
-- =====================================================================

-- ---------------------------------------------------------------------
-- STEP 1: Standardize SaleDate into a real ISO date column
-- ---------------------------------------------------------------------
ALTER TABLE nashville_housing ADD COLUMN sale_date_clean TEXT;

UPDATE nashville_housing
SET sale_date_clean = parse_date(SaleDate);


-- ---------------------------------------------------------------------
-- STEP 2: Fill missing PropertyAddress values
-- Rows that share the same ParcelID are the same physical property, so
-- if one row is missing an address, copy it from another row with the
-- same ParcelID that does have it.
-- ---------------------------------------------------------------------
UPDATE nashville_housing AS a
SET PropertyAddress = (
    SELECT b.PropertyAddress
    FROM nashville_housing AS b
    WHERE b.ParcelID = a.ParcelID
      AND b.UniqueID <> a.UniqueID
      AND b.PropertyAddress IS NOT NULL
      AND TRIM(b.PropertyAddress) <> ''
    LIMIT 1
)
WHERE a.PropertyAddress IS NULL OR TRIM(a.PropertyAddress) = '';


-- ---------------------------------------------------------------------
-- STEP 3: Split PropertyAddress ("STREET, CITY") into two columns
-- ---------------------------------------------------------------------
ALTER TABLE nashville_housing ADD COLUMN property_split_address TEXT;
ALTER TABLE nashville_housing ADD COLUMN property_split_city TEXT;

UPDATE nashville_housing
SET property_split_address = split_part(PropertyAddress, ',', 0),
    property_split_city    = split_part(PropertyAddress, ',', -1)
WHERE PropertyAddress IS NOT NULL AND TRIM(PropertyAddress) <> '';


-- ---------------------------------------------------------------------
-- STEP 4: Split OwnerAddress ("STREET, CITY, STATE") into three columns
-- ---------------------------------------------------------------------
ALTER TABLE nashville_housing ADD COLUMN owner_split_address TEXT;
ALTER TABLE nashville_housing ADD COLUMN owner_split_city TEXT;
ALTER TABLE nashville_housing ADD COLUMN owner_split_state TEXT;

UPDATE nashville_housing
SET owner_split_address = split_part(OwnerAddress, ',', 0),
    owner_split_city    = split_part(OwnerAddress, ',', 1),
    owner_split_state   = split_part(OwnerAddress, ',', -1)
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
-- ---------------------------------------------------------------------
DELETE FROM nashville_housing
WHERE UniqueID IN (
    SELECT UniqueID FROM (
        SELECT UniqueID,
               ROW_NUMBER() OVER (
                   PARTITION BY ParcelID, property_split_address, SalePrice,
                                sale_date_clean, LegalReference
                   ORDER BY UniqueID
               ) AS rn
        FROM nashville_housing
    )
    WHERE rn > 1
);


-- ---------------------------------------------------------------------
-- STEP 7: Drop the raw/unstandardized columns now that clean versions exist
-- ---------------------------------------------------------------------
ALTER TABLE nashville_housing DROP COLUMN OwnerAddress;
ALTER TABLE nashville_housing DROP COLUMN TaxDistrict;
ALTER TABLE nashville_housing DROP COLUMN PropertyAddress;
ALTER TABLE nashville_housing DROP COLUMN SaleDate;
