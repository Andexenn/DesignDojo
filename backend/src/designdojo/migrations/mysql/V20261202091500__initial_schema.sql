-- Timestamp: 20261202091500
-- Description: Initial InnoDB / OCI MySQL HeatWave schema for DesignDojo
-- Compatibility: Every table defines an explicit PRIMARY KEY (required by MySQL HeatWave).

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
