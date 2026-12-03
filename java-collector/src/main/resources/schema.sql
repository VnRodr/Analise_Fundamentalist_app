PRAGMA application_id = 1329741105;

CREATE TABLE IF NOT EXISTS data_sources (
    id INTEGER PRIMARY KEY,
    provider TEXT NOT NULL CHECK (provider = 'obm'),
    source_uri TEXT NOT NULL,
    collected_at TEXT NOT NULL,
    checksum TEXT NOT NULL,
    license_note TEXT,
    UNIQUE (source_uri, checksum)
);

CREATE TABLE IF NOT EXISTS companies (
    id INTEGER PRIMARY KEY,
    ticker TEXT NOT NULL,
    market TEXT NOT NULL CHECK (market = 'B3'),
    name TEXT NOT NULL,
    sector TEXT NOT NULL,
    currency TEXT NOT NULL CHECK (length(currency) = 3),
    asset_type TEXT NOT NULL CHECK (asset_type IN ('equities', 'bdrs', 'fiis', 'etfs')),
    source_id INTEGER NOT NULL REFERENCES data_sources(id),
    UNIQUE (ticker, market)
);

CREATE TABLE IF NOT EXISTS market_prices (
    id INTEGER PRIMARY KEY,
    company_id INTEGER NOT NULL REFERENCES companies(id),
    price_date TEXT NOT NULL,
    close TEXT NOT NULL,
    adjusted_close TEXT,
    high TEXT,
    currency TEXT NOT NULL CHECK (length(currency) = 3),
    source_id INTEGER NOT NULL REFERENCES data_sources(id),
    UNIQUE (company_id, price_date, source_id)
);

CREATE TABLE IF NOT EXISTS obm_fundamentals (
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

CREATE TABLE IF NOT EXISTS import_logs (
    id INTEGER PRIMARY KEY,
    source_id INTEGER REFERENCES data_sources(id),
    started_at TEXT NOT NULL,
    finished_at TEXT,
    status TEXT NOT NULL,
    records_count INTEGER NOT NULL DEFAULT 0,
    error_message TEXT,
    request_uri TEXT
);

CREATE TABLE IF NOT EXISTS watchlist (
    id INTEGER PRIMARY KEY,
    company_id INTEGER NOT NULL UNIQUE REFERENCES companies(id),
    created_at TEXT NOT NULL,
    note TEXT
);

CREATE INDEX IF NOT EXISTS idx_market_prices_company_date
    ON market_prices(company_id, price_date);
CREATE INDEX IF NOT EXISTS idx_obm_fundamentals_company_period
    ON obm_fundamentals(company_id, fiscal_period, metric_code);
CREATE INDEX IF NOT EXISTS idx_companies_asset_type ON companies(asset_type);
