package app.analise.fundamentalista.collector.modules.financialitem.repository;

import app.analise.fundamentalista.collector.modules.financialitem.model.FinancialItem;

import java.sql.Connection;
import java.sql.PreparedStatement;
import java.sql.SQLException;
import java.util.List;

public final class FinancialItemRepository {
    private final Connection connection;

    public FinancialItemRepository(Connection connection) {
        this.connection = connection;
    }

    public void insertAll(List<FinancialItem> items, long periodId, long sourceId) throws SQLException {
        try (PreparedStatement statement = connection.prepareStatement(
                "INSERT INTO financial_items(period_id, account_code, account_name, amount, unit, currency, source_id, missing_flag) VALUES (?, ?, ?, ?, ?, ?, ?, ?)")) {
            for (FinancialItem item : items) {
                statement.setLong(1, periodId);
                statement.setString(2, item.accountCode());
                statement.setString(3, item.accountName());
                statement.setString(4, item.isMissing() ? null : item.amount().toPlainString());
                statement.setString(5, item.unit());
                statement.setString(6, item.currency());
                statement.setLong(7, sourceId);
                statement.setInt(8, item.isMissing() ? 1 : 0);
                statement.addBatch();
            }
            statement.executeBatch();
        }
    }
}
