CREATE TABLE obm_fundamentals (
    id INTEGER PRIMARY KEY,
    company_id INTEGER NOT NULL REFERENCES companies(id),
    metric_code TEXT NOT NULL,
    fiscal_period TEXT NOT NULL,
    value TEXT,
    upstream_source_code TEXT NOT NULL,
    reference_date TEXT,
    source_id INTEGER NOT NULL REFERENCES data_sources(id),
    UNIQUE (company_id, metric_code, fiscal_period, source_id)
);

CREATE INDEX idx_obm_fundamentals_company_period
    ON obm_fundamentals(company_id, fiscal_period, metric_code);
