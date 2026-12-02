-- Timestamp: 20261202091600
-- Description: Query-path indexes for session recency sorting and trace status filtering

CREATE INDEX idx_active_sessions_updated ON interview_active_sessions (updated_at);

CREATE INDEX idx_traces_status_created ON traces (status, created_at);
