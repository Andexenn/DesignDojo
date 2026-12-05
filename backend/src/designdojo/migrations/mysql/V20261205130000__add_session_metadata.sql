-- Timestamp: 20261205130000
-- Description: User-owned conversation title and pin flag for the session sidebar (#36).
-- Compatibility: InnoDB / OCI MySQL HeatWave. Both columns are additive and safe
--   for existing rows; information_schema guards make a rerun after a partial
--   manual change safe.
-- Rollback (manual, documented): drop the pinned and display_title columns. The
--   derived kata title keeps the list readable without them.

SET @col_exists := (
  SELECT COUNT(*) FROM information_schema.COLUMNS
  WHERE TABLE_SCHEMA = DATABASE()
    AND TABLE_NAME = 'interview_active_sessions'
    AND COLUMN_NAME = 'display_title'
);
SET @ddl := IF(
  @col_exists = 0,
  'ALTER TABLE interview_active_sessions ADD COLUMN display_title VARCHAR(160) NULL',
  'SELECT 1'
);
PREPARE display_title_stmt FROM @ddl;
EXECUTE display_title_stmt;
DEALLOCATE PREPARE display_title_stmt;

SET @col_exists := (
  SELECT COUNT(*) FROM information_schema.COLUMNS
  WHERE TABLE_SCHEMA = DATABASE()
    AND TABLE_NAME = 'interview_active_sessions'
    AND COLUMN_NAME = 'pinned'
);
SET @ddl := IF(
  @col_exists = 0,
  'ALTER TABLE interview_active_sessions ADD COLUMN pinned TINYINT NOT NULL DEFAULT 0',
  'SELECT 1'
);
PREPARE pinned_stmt FROM @ddl;
EXECUTE pinned_stmt;
DEALLOCATE PREPARE pinned_stmt;
