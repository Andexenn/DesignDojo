-- DesignDojo MySQL 8.4 / OCI MySQL HeatWave Bootstrap Schema
-- Reference: docs/plans/OCI_DEPLOYMENT_PLAN.md
-- Canonical versioned timestamp migrations live in:
--   backend/src/designdojo/migrations/mysql/V<YYYYMMDDHHMMSS>__<description>.sql
-- Run them automatically via `make prod-migrate` or
-- `python -m designdojo.core.migrations apply --create-db`.
--
-- Local mode (`DEPLOYMENT_MODE=local`) uses SQLite WAL automatically.
-- Cloud mode (`DEPLOYMENT_MODE=cloud`) uses MySQL automatically whenever
-- `DATABASE_URL=mysql+pymysql://...` (or `mysql://...`) is configured.

CREATE DATABASE IF NOT EXISTS designdojo
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE designdojo;

CREATE TABLE IF NOT EXISTS interview_checkpoints (
  session_id VARCHAR(128) NOT NULL,
  turn_count INT NOT NULL,
  stage VARCHAR(64) NOT NULL,
  state_json LONGTEXT NOT NULL,
  created_at VARCHAR(64) NOT NULL,
  PRIMARY KEY (session_id, turn_count)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS interview_active_sessions (
  session_id VARCHAR(128) NOT NULL,
  problem TEXT NOT NULL,
  current_turn INT NOT NULL,
  current_stage VARCHAR(64) NOT NULL,
  updated_at VARCHAR(64) NOT NULL,
  PRIMARY KEY (session_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS interview_idempotency (
  session_id VARCHAR(128) NOT NULL,
  client_turn_id VARCHAR(128) NOT NULL,
  turn_count INT NOT NULL,
  speaker VARCHAR(64) NOT NULL,
  response_text LONGTEXT NOT NULL,
  created_at VARCHAR(64) NOT NULL,
  PRIMARY KEY (session_id, client_turn_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS traces (
  trace_id VARCHAR(128) NOT NULL,
  session_id VARCHAR(128) NOT NULL,
  turn_number INT NOT NULL,
  problem_id VARCHAR(128) NOT NULL,
  stage VARCHAR(64) NOT NULL,
  created_at VARCHAR(64) NOT NULL,
  duration_ms DOUBLE NOT NULL,
  status VARCHAR(32) NOT NULL,
  active_speaker VARCHAR(64) NOT NULL,
  model VARCHAR(128) NOT NULL,
  provider VARCHAR(64) NOT NULL,
  total_tokens INT NOT NULL,
  prompt_tokens INT NOT NULL,
  completion_tokens INT NOT NULL,
  user_message TEXT NOT NULL,
  response_preview TEXT NOT NULL,
  trace_json LONGTEXT NOT NULL,
  PRIMARY KEY (trace_id),
  INDEX idx_traces_session (session_id),
  INDEX idx_traces_created (created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
