CREATE TABLE companies (
    id INTEGER PRIMARY KEY,
    ticker TEXT NOT NULL,
    market TEXT NOT NULL,
    name TEXT NOT NULL,
    sector TEXT NOT NULL,
    currency TEXT NOT NULL CHECK (length(currency) = 3),
    UNIQUE (ticker, market)
);

CREATE TABLE data_sources (
    id INTEGER PRIMARY KEY,
    provider TEXT NOT NULL,
    source_uri TEXT NOT NULL,
    collected_at TEXT NOT NULL,
    checksum TEXT NOT NULL,
    license_note TEXT,
    UNIQUE (source_uri, checksum)
);

CREATE TABLE financial_periods (
    id INTEGER PRIMARY KEY,
    company_id INTEGER NOT NULL REFERENCES companies(id),
    period_start TEXT NOT NULL,
    period_end TEXT NOT NULL,
    statement_type TEXT NOT NULL,
    scope TEXT NOT NULL,
    published_at TEXT NOT NULL,
    revision INTEGER NOT NULL CHECK (revision >= 1),
    source_id INTEGER NOT NULL REFERENCES data_sources(id),
    CHECK (period_start <= period_end),
    UNIQUE (company_id, period_start, period_end, statement_type, scope, published_at, revision)
);

CREATE TABLE financial_items (
    id INTEGER PRIMARY KEY,
    period_id INTEGER NOT NULL REFERENCES financial_periods(id),
    account_code TEXT NOT NULL,
    account_name TEXT NOT NULL,
    amount TEXT,
    unit TEXT NOT NULL,
    currency TEXT NOT NULL CHECK (length(currency) = 3),
    source_id INTEGER NOT NULL REFERENCES data_sources(id),
    missing_flag INTEGER NOT NULL DEFAULT 0 CHECK (missing_flag IN (0, 1)),
    CHECK ((missing_flag = 1 AND amount IS NULL) OR (missing_flag = 0 AND amount IS NOT NULL)),
    UNIQUE (period_id, account_code)
);

CREATE TABLE market_prices (
    id INTEGER PRIMARY KEY,
    company_id INTEGER NOT NULL REFERENCES companies(id),
    price_date TEXT NOT NULL,
    close TEXT NOT NULL,
    adjusted_close TEXT,
    currency TEXT NOT NULL CHECK (length(currency) = 3),
    source_id INTEGER NOT NULL REFERENCES data_sources(id),
    UNIQUE (company_id, price_date, source_id)
);

CREATE TABLE indicators (
    id INTEGER PRIMARY KEY,
    company_id INTEGER NOT NULL REFERENCES companies(id),
    period_id INTEGER REFERENCES financial_periods(id),
    indicator_code TEXT NOT NULL,
    value TEXT,
    formula_version TEXT NOT NULL,
    calculated_at TEXT NOT NULL
);

CREATE TABLE valuation_scenarios (
    id INTEGER PRIMARY KEY,
    company_id INTEGER NOT NULL REFERENCES companies(id),
    as_of_date TEXT NOT NULL,
    method TEXT NOT NULL,
    scenario TEXT NOT NULL,
    assumptions_json TEXT NOT NULL,
    estimated_price TEXT,
    model_version TEXT NOT NULL
);

CREATE TABLE import_logs (
    id INTEGER PRIMARY KEY,
    source_id INTEGER REFERENCES data_sources(id),
    started_at TEXT NOT NULL,
    finished_at TEXT,
    status TEXT NOT NULL,
    records_count INTEGER NOT NULL DEFAULT 0,
    error_message TEXT
);

CREATE TABLE watchlist (
    id INTEGER PRIMARY KEY,
    company_id INTEGER NOT NULL UNIQUE REFERENCES companies(id),
    created_at TEXT NOT NULL,
    note TEXT
);

CREATE TABLE analysis_runs (
    id INTEGER PRIMARY KEY,
    company_id INTEGER NOT NULL REFERENCES companies(id),
    run_at TEXT NOT NULL,
    input_snapshot TEXT NOT NULL,
    model_version TEXT NOT NULL,
    status TEXT NOT NULL
);

CREATE INDEX idx_financial_periods_company_end ON financial_periods(company_id, period_end);
CREATE INDEX idx_market_prices_company_date ON market_prices(company_id, price_date);
CREATE INDEX idx_indicators_company_period ON indicators(company_id, period_id);
