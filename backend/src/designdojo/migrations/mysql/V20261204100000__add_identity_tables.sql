-- Timestamp: 20261204100000
-- Description: Identity tables (users, OAuth accounts, rotating refresh tokens) and
--              nullable ownership columns on sessions, checkpoints and traces.
-- Compatibility: InnoDB / OCI MySQL HeatWave, explicit PRIMARY KEY on every table.
-- Rollback (manual, documented): drop idx_traces_owner_created and
--   idx_sessions_owner_updated, drop the owner_user_id columns, then drop
--   refresh_tokens, oauth_accounts and users. The owner columns are nullable, so the
--   contract half may drop them without touching existing rows.

CREATE TABLE IF NOT EXISTS users (
  user_id CHAR(36) NOT NULL,
  email VARCHAR(320) NOT NULL,
  password_hash VARCHAR(255) NULL,
  display_name VARCHAR(120) NOT NULL DEFAULT '',
  email_verified_at VARCHAR(64) NULL,
  created_at VARCHAR(64) NOT NULL,
  updated_at VARCHAR(64) NOT NULL,
  last_login_at VARCHAR(64) NULL,
  disabled_at VARCHAR(64) NULL,
  PRIMARY KEY (user_id),
  UNIQUE KEY uq_users_email (email)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS oauth_accounts (
  oauth_account_id CHAR(36) NOT NULL,
  user_id CHAR(36) NOT NULL,
  provider VARCHAR(32) NOT NULL,
  provider_account_id VARCHAR(255) NOT NULL,
  provider_email VARCHAR(320) NULL,
  created_at VARCHAR(64) NOT NULL,
  updated_at VARCHAR(64) NOT NULL,
  PRIMARY KEY (oauth_account_id),
  UNIQUE KEY uq_oauth_provider_account (provider, provider_account_id),
  KEY idx_oauth_user (user_id),
  CONSTRAINT fk_oauth_user FOREIGN KEY (user_id) REFERENCES users (user_id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS refresh_tokens (
  token_id CHAR(36) NOT NULL,
  user_id CHAR(36) NOT NULL,
  token_hash CHAR(64) NOT NULL,
  family_id CHAR(36) NOT NULL,
  expires_at VARCHAR(64) NOT NULL,
  created_at VARCHAR(64) NOT NULL,
  revoked_at VARCHAR(64) NULL,
  replaced_by CHAR(36) NULL,
  user_agent VARCHAR(255) NOT NULL DEFAULT '',
  ip_address VARCHAR(64) NOT NULL DEFAULT '',
  PRIMARY KEY (token_id),
  UNIQUE KEY uq_refresh_token_hash (token_hash),
  KEY idx_refresh_user (user_id),
  KEY idx_refresh_family (family_id),
  CONSTRAINT fk_refresh_user FOREIGN KEY (user_id) REFERENCES users (user_id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- Expand half: nullable owners, so every existing row survives the migration.

SET @owner_col_exists := (
  SELECT COUNT(*) FROM information_schema.COLUMNS
  WHERE TABLE_SCHEMA = DATABASE()
    AND TABLE_NAME = 'interview_active_sessions'
    AND COLUMN_NAME = 'owner_user_id'
);
SET @owner_ddl := IF(
  @owner_col_exists = 0,
  'ALTER TABLE interview_active_sessions ADD COLUMN owner_user_id CHAR(36) NULL',
  'SELECT 1'
);
PREPARE owner_stmt FROM @owner_ddl;
EXECUTE owner_stmt;
DEALLOCATE PREPARE owner_stmt;

SET @owner_col_exists := (
  SELECT COUNT(*) FROM information_schema.COLUMNS
  WHERE TABLE_SCHEMA = DATABASE()
    AND TABLE_NAME = 'interview_checkpoints'
    AND COLUMN_NAME = 'owner_user_id'
);
SET @owner_ddl := IF(
  @owner_col_exists = 0,
  'ALTER TABLE interview_checkpoints ADD COLUMN owner_user_id CHAR(36) NULL',
  'SELECT 1'
);
PREPARE owner_stmt FROM @owner_ddl;
EXECUTE owner_stmt;
DEALLOCATE PREPARE owner_stmt;

SET @owner_col_exists := (
  SELECT COUNT(*) FROM information_schema.COLUMNS
  WHERE TABLE_SCHEMA = DATABASE()
    AND TABLE_NAME = 'traces'
    AND COLUMN_NAME = 'owner_user_id'
);
SET @owner_ddl := IF(
  @owner_col_exists = 0,
  'ALTER TABLE traces ADD COLUMN owner_user_id CHAR(36) NULL',
  'SELECT 1'
);
PREPARE owner_stmt FROM @owner_ddl;
EXECUTE owner_stmt;
DEALLOCATE PREPARE owner_stmt;

SET @owner_idx_exists := (
  SELECT COUNT(*) FROM information_schema.STATISTICS
  WHERE TABLE_SCHEMA = DATABASE()
    AND TABLE_NAME = 'interview_active_sessions'
    AND INDEX_NAME = 'idx_sessions_owner_updated'
);
SET @owner_ddl := IF(
  @owner_idx_exists = 0,
  'CREATE INDEX idx_sessions_owner_updated ON interview_active_sessions (owner_user_id, updated_at)',
  'SELECT 1'
);
PREPARE owner_stmt FROM @owner_ddl;
EXECUTE owner_stmt;
DEALLOCATE PREPARE owner_stmt;

SET @owner_idx_exists := (
  SELECT COUNT(*) FROM information_schema.STATISTICS
  WHERE TABLE_SCHEMA = DATABASE()
    AND TABLE_NAME = 'traces'
    AND INDEX_NAME = 'idx_traces_owner_created'
);
SET @owner_ddl := IF(
  @owner_idx_exists = 0,
  'CREATE INDEX idx_traces_owner_created ON traces (owner_user_id, created_at)',
  'SELECT 1'
);
PREPARE owner_stmt FROM @owner_ddl;
EXECUTE owner_stmt;
DEALLOCATE PREPARE owner_stmt;