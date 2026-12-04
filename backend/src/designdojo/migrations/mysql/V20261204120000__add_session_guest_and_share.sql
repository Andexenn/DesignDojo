-- Timestamp: 20261204120000
-- Description: Guest ownership and hashed read-only share links on interview sessions
--              (#16). `owner_user_id` already exists from the identity migration.
-- Compatibility: InnoDB / OCI MySQL HeatWave. Every column is nullable so existing
--   rows survive; information_schema guards make a rerun after a partial manual
--   change safe.
-- Rollback (manual, documented): drop uq_sessions_share_token and idx_sessions_guest,
--   then drop share_expires_at, share_token_hash and guest_id. Owner columns keep the
--   contract half intact.

SET @col_exists := (
  SELECT COUNT(*) FROM information_schema.COLUMNS
  WHERE TABLE_SCHEMA = DATABASE()
    AND TABLE_NAME = 'interview_active_sessions'
    AND COLUMN_NAME = 'guest_id'
);
SET @ddl := IF(
  @col_exists = 0,
  'ALTER TABLE interview_active_sessions ADD COLUMN guest_id CHAR(36) NULL',
  'SELECT 1'
);
PREPARE guest_col_stmt FROM @ddl;
EXECUTE guest_col_stmt;
DEALLOCATE PREPARE guest_col_stmt;

SET @col_exists := (
  SELECT COUNT(*) FROM information_schema.COLUMNS
  WHERE TABLE_SCHEMA = DATABASE()
    AND TABLE_NAME = 'interview_active_sessions'
    AND COLUMN_NAME = 'share_token_hash'
);
SET @ddl := IF(
  @col_exists = 0,
  'ALTER TABLE interview_active_sessions ADD COLUMN share_token_hash CHAR(64) NULL',
  'SELECT 1'
);
PREPARE share_hash_stmt FROM @ddl;
EXECUTE share_hash_stmt;
DEALLOCATE PREPARE share_hash_stmt;

SET @col_exists := (
  SELECT COUNT(*) FROM information_schema.COLUMNS
  WHERE TABLE_SCHEMA = DATABASE()
    AND TABLE_NAME = 'interview_active_sessions'
    AND COLUMN_NAME = 'share_expires_at'
);
SET @ddl := IF(
  @col_exists = 0,
  'ALTER TABLE interview_active_sessions ADD COLUMN share_expires_at VARCHAR(64) NULL',
  'SELECT 1'
);
PREPARE share_expiry_stmt FROM @ddl;
EXECUTE share_expiry_stmt;
DEALLOCATE PREPARE share_expiry_stmt;

SET @idx_exists := (
  SELECT COUNT(*) FROM information_schema.STATISTICS
  WHERE TABLE_SCHEMA = DATABASE()
    AND TABLE_NAME = 'interview_active_sessions'
    AND INDEX_NAME = 'idx_sessions_guest'
);
SET @ddl := IF(
  @idx_exists = 0,
  'CREATE INDEX idx_sessions_guest ON interview_active_sessions (guest_id)',
  'SELECT 1'
);
PREPARE guest_idx_stmt FROM @ddl;
EXECUTE guest_idx_stmt;
DEALLOCATE PREPARE guest_idx_stmt;

SET @idx_exists := (
  SELECT COUNT(*) FROM information_schema.STATISTICS
  WHERE TABLE_SCHEMA = DATABASE()
    AND TABLE_NAME = 'interview_active_sessions'
    AND INDEX_NAME = 'uq_sessions_share_token'
);
SET @ddl := IF(
  @idx_exists = 0,
  'CREATE UNIQUE INDEX uq_sessions_share_token ON interview_active_sessions (share_token_hash)',
  'SELECT 1'
);
PREPARE share_idx_stmt FROM @ddl;
EXECUTE share_idx_stmt;
DEALLOCATE PREPARE share_idx_stmt;