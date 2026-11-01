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

    public long findOrCreate(Company company) throws SQLException {
        try (PreparedStatement statement = connection.prepareStatement(
                "INSERT INTO companies(ticker, market, name, sector, currency) VALUES (?, ?, ?, ?, ?) ON CONFLICT(ticker, market) DO NOTHING")) {
            statement.setString(1, company.ticker());
            statement.setString(2, company.market());
            statement.setString(3, company.name());
            statement.setString(4, company.sector());
            statement.setString(5, company.currency());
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

    public long findExistingB3Company(String ticker) throws SQLException {
        try (PreparedStatement statement = connection.prepareStatement(
                "SELECT id, currency FROM companies WHERE ticker = ? AND market = 'B3'")) {
            statement.setString(1, ticker);
            try (ResultSet result = statement.executeQuery()) {
                if (!result.next()) {
                    throw new IllegalArgumentException("Empresa B3 não cadastrada: " + ticker);
                }
                if (!"BRL".equals(result.getString("currency"))) {
                    throw new IllegalArgumentException("Empresa B3 com moeda diferente de BRL: " + ticker);
                }
                return result.getLong("id");
            }
        }
    }
}
