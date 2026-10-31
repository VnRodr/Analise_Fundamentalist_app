package app.analise.fundamentalista.collector.modules.datasource.repository;

import app.analise.fundamentalista.collector.modules.datasource.model.DataSource;

import java.sql.Connection;
import java.sql.PreparedStatement;
import java.sql.ResultSet;
import java.sql.SQLException;

public final class DataSourceRepository {
    private final Connection connection;

    public DataSourceRepository(Connection connection) {
        this.connection = connection;
    }

    public long findOrCreate(DataSource source) throws SQLException {
        try (PreparedStatement statement = connection.prepareStatement(
                "INSERT INTO data_sources(provider, source_uri, collected_at, checksum, license_note) VALUES (?, ?, ?, ?, ?) ON CONFLICT(source_uri, checksum) DO NOTHING")) {
            statement.setString(1, source.provider());
            statement.setString(2, source.sourceUri());
            statement.setString(3, source.collectedAt().toString());
            statement.setString(4, source.checksum());
            statement.setString(5, source.licenseNote());
            statement.executeUpdate();
        }
        try (PreparedStatement statement = connection.prepareStatement(
                "SELECT id FROM data_sources WHERE source_uri = ? AND checksum = ?")) {
            statement.setString(1, source.sourceUri());
            statement.setString(2, source.checksum());
            try (ResultSet result = statement.executeQuery()) {
                if (!result.next()) {
                    throw new SQLException("Origem dos dados não encontrada após a inserção");
                }
                return result.getLong("id");
            }
        }
    }
}
