-- Timestamp: 20261205120000
-- Description: Durable Free Tier usage counters (turns, sessions, tokens) per subject
--              and hour (issue #20). SQLite creates the same table on first use.
-- Compatibility: InnoDB / OCI MySQL HeatWave; explicit PRIMARY KEY.
-- Rollback (manual, documented): DROP TABLE usage_quotas. The table is pure
--   derived accounting data; no session row references it.

CREATE TABLE IF NOT EXISTS usage_quotas (
  subject_key VARCHAR(191) NOT NULL,
  period_type VARCHAR(16) NOT NULL,
  period_start BIGINT NOT NULL,
  turns_used BIGINT NOT NULL DEFAULT 0,
  sessions_used BIGINT NOT NULL DEFAULT 0,
  tokens_used BIGINT NOT NULL DEFAULT 0,
  updated_at VARCHAR(64) NOT NULL,
  PRIMARY KEY (subject_key, period_type, period_start)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
