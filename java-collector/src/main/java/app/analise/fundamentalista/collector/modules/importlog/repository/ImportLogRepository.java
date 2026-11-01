package app.analise.fundamentalista.collector.modules.importlog.repository;

import app.analise.fundamentalista.collector.modules.importlog.model.ImportLog;

import java.sql.Connection;
import java.sql.PreparedStatement;
import java.sql.SQLException;
import java.sql.Types;

public final class ImportLogRepository {
    private final Connection connection;

    public ImportLogRepository(Connection connection) {
        this.connection = connection;
    }

    public void insert(ImportLog log, long sourceId) throws SQLException {
        insert(log, sourceId, null);
    }

    public void insert(ImportLog log, Long sourceId, String requestUri) throws SQLException {
        try (PreparedStatement statement = connection.prepareStatement(
                "INSERT INTO import_logs(source_id, started_at, finished_at, status, records_count, error_message, request_uri) VALUES (?, ?, ?, ?, ?, ?, ?)")) {
            if (sourceId == null) {
                statement.setNull(1, Types.INTEGER);
            } else {
                statement.setLong(1, sourceId);
            }
            statement.setString(2, log.startedAt().toString());
            statement.setString(3, log.finishedAt().toString());
            statement.setString(4, log.status());
            statement.setInt(5, log.recordsCount());
            statement.setString(6, log.errorMessage());
            statement.setString(7, requestUri);
            statement.executeUpdate();
        }
    }
}
