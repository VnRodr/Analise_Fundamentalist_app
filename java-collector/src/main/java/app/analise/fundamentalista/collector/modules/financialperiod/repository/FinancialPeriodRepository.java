package app.analise.fundamentalista.collector.modules.financialperiod.repository;

import app.analise.fundamentalista.collector.modules.financialperiod.model.FinancialPeriod;

import java.sql.Connection;
import java.sql.PreparedStatement;
import java.sql.ResultSet;
import java.sql.SQLException;
import java.sql.Statement;

public final class FinancialPeriodRepository {
    private final Connection connection;

    public FinancialPeriodRepository(Connection connection) {
        this.connection = connection;
    }

    public long insert(FinancialPeriod period, long companyId, long sourceId) throws SQLException {
        try (PreparedStatement statement = connection.prepareStatement(
                "INSERT INTO financial_periods(company_id, period_start, period_end, statement_type, scope, published_at, revision, source_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?)")) {
            statement.setLong(1, companyId);
            statement.setString(2, period.start().toString());
            statement.setString(3, period.end().toString());
            statement.setString(4, period.statementType());
            statement.setString(5, period.scope());
            statement.setString(6, period.publishedAt().toString());
            statement.setInt(7, period.revision());
            statement.setLong(8, sourceId);
            statement.executeUpdate();
        }
        try (Statement statement = connection.createStatement();
             ResultSet result = statement.executeQuery("SELECT last_insert_rowid()")) {
            result.next();
            return result.getLong(1);
        }
    }
}
