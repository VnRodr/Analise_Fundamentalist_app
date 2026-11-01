package app.analise.fundamentalista.collector.modules.marketprice.repository;

import app.analise.fundamentalista.collector.modules.marketprice.model.MarketPrice;

import java.sql.Connection;
import java.sql.PreparedStatement;
import java.sql.SQLException;
import java.sql.Types;
import java.util.List;

public final class MarketPriceRepository {
    private final Connection connection;

    public MarketPriceRepository(Connection connection) {
        this.connection = connection;
    }

    public int insertAll(long companyId, long sourceId, List<MarketPrice> prices) throws SQLException {
        int inserted = 0;
        try (PreparedStatement statement = connection.prepareStatement(
                "INSERT INTO market_prices(company_id, price_date, close, adjusted_close, high, currency, source_id) "
                        + "VALUES (?, ?, ?, ?, ?, 'BRL', ?) "
                        + "ON CONFLICT(company_id, price_date, source_id) DO NOTHING")) {
            for (MarketPrice price : prices) {
                statement.setLong(1, companyId);
                statement.setString(2, price.date().toString());
                statement.setString(3, price.close().toPlainString());
                if (price.adjustedClose() == null) {
                    statement.setNull(4, Types.VARCHAR);
                } else {
                    statement.setString(4, price.adjustedClose().toPlainString());
                }
                if (price.high() == null) {
                    statement.setNull(5, Types.VARCHAR);
                } else {
                    statement.setString(5, price.high().toPlainString());
                }
                statement.setLong(6, sourceId);
                inserted += statement.executeUpdate();
            }
        }
        return inserted;
    }
}
