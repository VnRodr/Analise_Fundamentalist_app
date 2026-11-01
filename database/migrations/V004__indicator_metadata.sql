ALTER TABLE indicators ADD COLUMN formula TEXT;
ALTER TABLE indicators ADD COLUMN unit TEXT;
ALTER TABLE indicators ADD COLUMN quality_flags TEXT;
ALTER TABLE indicators ADD COLUMN analysis_run_id INTEGER REFERENCES analysis_runs(id);

CREATE INDEX idx_indicators_run ON indicators(analysis_run_id);
