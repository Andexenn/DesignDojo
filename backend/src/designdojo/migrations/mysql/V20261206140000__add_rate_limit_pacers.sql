-- Timestamp: 20261206140000
-- Description: Durable GCRA / leaky-bucket pacing state (Theoretical Arrival Time in ms)
--              per subject and bucket. SQLite creates the same table on first use.
-- Compatibility: InnoDB / OCI MySQL HeatWave; explicit PRIMARY KEY.
-- Rollback (manual, documented): DROP TABLE rate_limit_pacers. The table is pure
--   ephemeral pacing state; no session or user row references it.

CREATE TABLE IF NOT EXISTS rate_limit_pacers (
  subject_key VARCHAR(191) NOT NULL,
  bucket VARCHAR(32) NOT NULL,
  tat_ms BIGINT NOT NULL DEFAULT 0,
  updated_at VARCHAR(64) NOT NULL,
  PRIMARY KEY (subject_key, bucket)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
