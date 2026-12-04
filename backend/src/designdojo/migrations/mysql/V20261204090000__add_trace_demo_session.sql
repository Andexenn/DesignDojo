-- Timestamp: 20261204090000
-- Description: Flag demo-seeded traces so aggregate statistics can exclude them
-- Idempotent: fresh installs already get the column from CREATE TABLE traces.

SET @demo_col_exists := (
  SELECT COUNT(*)
  FROM information_schema.COLUMNS
  WHERE TABLE_SCHEMA = DATABASE()
    AND TABLE_NAME = 'traces'
    AND COLUMN_NAME = 'demo_session'
);

SET @demo_ddl := IF(
  @demo_col_exists = 0,
  'ALTER TABLE traces ADD COLUMN demo_session TINYINT NOT NULL DEFAULT 0',
  'SELECT 1'
);

PREPARE demo_stmt FROM @demo_ddl;
EXECUTE demo_stmt;
DEALLOCATE PREPARE demo_stmt;
