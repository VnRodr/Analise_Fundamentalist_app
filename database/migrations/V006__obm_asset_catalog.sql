ALTER TABLE companies ADD COLUMN asset_type TEXT NOT NULL DEFAULT 'equities'
    CHECK (asset_type IN ('equities', 'bdrs', 'fiis', 'etfs'));

ALTER TABLE companies ADD COLUMN source_id INTEGER REFERENCES data_sources(id);

CREATE INDEX idx_companies_asset_type ON companies(asset_type);
