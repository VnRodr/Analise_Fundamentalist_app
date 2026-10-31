package app.analise.fundamentalista.collector.migration.service;

import app.analise.fundamentalista.collector.config.SqliteConnection;
import app.analise.fundamentalista.collector.shared.Checksum;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.sql.Connection;
import java.sql.PreparedStatement;
import java.sql.ResultSet;
import java.sql.SQLException;
import java.sql.Statement;
import java.time.Instant;
import java.util.List;
import java.util.stream.Stream;

public final class MigrationService {
    public int apply(Path database, Path migrations) throws IOException, SQLException {
        if (!Files.isDirectory(migrations)) {
            throw new IllegalArgumentException("Diretório de migrações inexistente: " + migrations);
        }
        List<Path> files;
        try (Stream<Path> stream = Files.list(migrations)) {
            files = stream.filter(path -> path.getFileName().toString().matches("V[0-9]{3}__.*\\.sql"))
                    .sorted().toList();
        }
        if (files.isEmpty()) {
            throw new IllegalArgumentException("Nenhuma migração encontrada em " + migrations);
        }

        int applied = 0;
        try (Connection connection = SqliteConnection.open(database)) {
            try (Statement statement = connection.createStatement()) {
                statement.execute("CREATE TABLE IF NOT EXISTS schema_migrations (version TEXT PRIMARY KEY, checksum TEXT NOT NULL, applied_at TEXT NOT NULL)");
            }
            for (Path file : files) {
                String version = file.getFileName().toString();
                String sql = Files.readString(file, StandardCharsets.UTF_8);
                String checksum = Checksum.sha256(sql.getBytes(StandardCharsets.UTF_8));
                String previous = existingChecksum(connection, version);
                if (previous != null) {
                    if (!previous.equals(checksum)) {
                        throw new IllegalStateException("Migração aplicada foi alterada: " + version);
                    }
                    continue;
                }

                connection.setAutoCommit(false);
                try {
                    // As migrações deste projeto contêm apenas SQL simples, sem triggers nem ';' em literais.
                    for (String command : sql.split(";")) {
                        if (!command.isBlank()) {
                            try (Statement statement = connection.createStatement()) {
                                statement.execute(command);
                            }
                        }
                    }
                    try (PreparedStatement statement = connection.prepareStatement(
                            "INSERT INTO schema_migrations(version, checksum, applied_at) VALUES (?, ?, ?)")) {
                        statement.setString(1, version);
                        statement.setString(2, checksum);
                        statement.setString(3, Instant.now().toString());
                        statement.executeUpdate();
                    }
                    connection.commit();
                    applied++;
                } catch (SQLException | RuntimeException exception) {
                    connection.rollback();
                    throw exception;
                } finally {
                    connection.setAutoCommit(true);
                }
            }
        }
        return applied;
    }

    private static String existingChecksum(Connection connection, String version) throws SQLException {
        try (PreparedStatement statement = connection.prepareStatement(
                "SELECT checksum FROM schema_migrations WHERE version = ?")) {
            statement.setString(1, version);
            try (ResultSet rows = statement.executeQuery()) {
                return rows.next() ? rows.getString(1) : null;
            }
        }
    }

}
