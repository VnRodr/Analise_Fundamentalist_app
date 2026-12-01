package app.analise.fundamentalista.collector.modules.company.repository;

import app.analise.fundamentalista.collector.modules.company.model.Company;

import java.sql.Connection;
import java.sql.PreparedStatement;
import java.sql.ResultSet;
import java.sql.SQLException;

public final class CompanyRepository {
    private final Connection connection;

    public CompanyRepository(Connection connection) {
        this.connection = connection;
    }

    public long findOrCreate(Company company, long sourceId) throws SQLException {
        try (PreparedStatement statement = connection.prepareStatement(
                "INSERT INTO companies(ticker, market, name, sector, currency, asset_type, source_id) "
                        + "VALUES (?, ?, ?, ?, ?, ?, ?) "
                        + "ON CONFLICT(ticker, market) DO UPDATE SET name = excluded.name, "
                        + "sector = excluded.sector, asset_type = excluded.asset_type, "
                        + "source_id = excluded.source_id WHERE companies.currency = excluded.currency")) {
            statement.setString(1, company.ticker());
            statement.setString(2, company.market());
            statement.setString(3, company.name());
            statement.setString(4, company.sector());
            statement.setString(5, company.currency());
            statement.setString(6, company.assetType().path());
            statement.setLong(7, sourceId);
            statement.executeUpdate();
        }
        try (PreparedStatement statement = connection.prepareStatement(
                "SELECT id, currency FROM companies WHERE ticker = ? AND market = ?")) {
            statement.setString(1, company.ticker());
            statement.setString(2, company.market());
            try (ResultSet result = statement.executeQuery()) {
                if (!result.next() || !result.getString("currency").equals(company.currency())) {
                    throw new IllegalArgumentException("Empresa já cadastrada com moeda diferente");
                }
                return result.getLong("id");
            }
        }
    }

    public long findExistingObmEquity(String ticker) throws SQLException {
        try (PreparedStatement statement = connection.prepareStatement(
                "SELECT c.id, c.asset_type FROM companies c "
                        + "JOIN data_sources s ON s.id = c.source_id AND s.provider = 'obm' "
                        + "WHERE c.ticker = ? AND c.market = 'B3'")) {
            statement.setString(1, ticker);
            try (ResultSet result = statement.executeQuery()) {
                if (!result.next() || !"equities".equals(result.getString("asset_type"))) {
                    throw new IllegalArgumentException(
                            "Ação OBM não cadastrada: colete os preços deste ticker primeiro");
                }
                return result.getLong("id");
            }
        }
    }
}
