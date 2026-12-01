package app.analise.fundamentalista.collector.modules.obmfundamental.repository;

import app.analise.fundamentalista.collector.modules.obmfundamental.model.ObmFundamental;

import java.sql.Connection;
import java.sql.PreparedStatement;
import java.sql.SQLException;
import java.sql.Types;
import java.time.LocalDate;
import java.util.List;

public final class ObmFundamentalRepository {
    private final Connection connection;

    public ObmFundamentalRepository(Connection connection) {
        this.connection = connection;
    }

    public int insertAll(long companyId, long sourceId, String sourceCode, LocalDate referenceDate,
                         List<ObmFundamental> values) throws SQLException {
        int inserted = 0;
        try (PreparedStatement statement = connection.prepareStatement(
                "INSERT INTO obm_fundamentals(company_id, metric_code, fiscal_period, value, "
                        + "upstream_source_code, reference_date, source_id) VALUES (?, ?, ?, ?, ?, ?, ?) "
                        + "ON CONFLICT(company_id, metric_code, fiscal_period, source_id) DO NOTHING")) {
            for (ObmFundamental value : values) {
                statement.setLong(1, companyId);
                statement.setString(2, value.metricCode());
                statement.setString(3, value.fiscalPeriod().toString());
                if (value.value() == null) {
                    statement.setNull(4, Types.VARCHAR);
                } else {
                    statement.setString(4, value.value().toPlainString());
                }
                statement.setString(5, sourceCode);
                if (referenceDate == null) {
                    statement.setNull(6, Types.VARCHAR);
                } else {
                    statement.setString(6, referenceDate.toString());
                }
                statement.setLong(7, sourceId);
                inserted += statement.executeUpdate();
            }
        }
        return inserted;
    }
}
