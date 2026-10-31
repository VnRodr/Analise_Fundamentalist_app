package app.analise.fundamentalista.collector.modules.importlog.repository;

import app.analise.fundamentalista.collector.modules.importlog.model.ImportLog;

import java.sql.Connection;
import java.sql.PreparedStatement;
import java.sql.SQLException;

public final class ImportLogRepository {
    private final Connection connection;

    public ImportLogRepository(Connection connection) {
        this.connection = connection;
    }

    public void insert(ImportLog log, long sourceId) throws SQLException {
        try (PreparedStatement statement = connection.prepareStatement(
                "INSERT INTO import_logs(source_id, started_at, finished_at, status, records_count, error_message) VALUES (?, ?, ?, ?, ?, ?)")) {
            statement.setLong(1, sourceId);
            statement.setString(2, log.startedAt().toString());
            statement.setString(3, log.finishedAt().toString());
            statement.setString(4, log.status());
            statement.setInt(5, log.recordsCount());
            statement.setString(6, log.errorMessage());
            statement.executeUpdate();
        }
    }
}
