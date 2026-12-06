-- Contract step (expand -> migrate -> contract) for the custodians table.
-- holdings.custodian (text) duplicated custodians.name: renaming a custodian
-- would leave the old name on every holding. All queries now join custodians
-- on custodian_id, so the text column can go.
ALTER TABLE holdings DROP COLUMN custodian;
