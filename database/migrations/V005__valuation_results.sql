ALTER TABLE valuation_scenarios ADD COLUMN analysis_run_id INTEGER REFERENCES analysis_runs(id);
ALTER TABLE valuation_scenarios ADD COLUMN calculated_at TEXT;
ALTER TABLE valuation_scenarios ADD COLUMN results_json TEXT;
ALTER TABLE valuation_scenarios ADD COLUMN quality_flags TEXT;

CREATE INDEX idx_valuation_scenarios_run ON valuation_scenarios(analysis_run_id);
