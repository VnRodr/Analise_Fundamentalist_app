package app.analise.fundamentalista.collector.config;

import java.io.IOException;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.nio.file.Path;
import java.sql.Connection;
import java.sql.ResultSet;
import java.sql.SQLException;
import java.sql.Statement;
import java.util.Set;

public final class SchemaInitializer {
    private static final int APPLICATION_ID = 1329741105;
    private static final Set<String> TABLES = Set.of(
            "data_sources", "companies", "market_prices", "obm_fundamentals", "import_logs", "watchlist");

    public void initialize(Path database) throws IOException, SQLException {
        String sql;
        try (InputStream stream = getClass().getResourceAsStream("/schema.sql")) {
            if (stream == null) {
                throw new IOException("Esquema SQLite não encontrado no coletor");
            }
            sql = new String(stream.readAllBytes(), StandardCharsets.UTF_8);
        }
        try (Connection connection = SqliteConnection.open(database)) {
            Set<String> existingTables = tableNames(connection);
            if (!existingTables.isEmpty()) {
                if (!existingTables.equals(TABLES) || applicationId(connection) != APPLICATION_ID) {
                    throw new IllegalStateException("Banco SQLite antigo incompatível: crie um novo arquivo de banco");
                }
                requireColumns(connection, "companies", Set.of("asset_type", "source_id"));
                requireColumns(connection, "market_prices", Set.of("high", "adjusted_close"));
                requireColumns(connection, "import_logs", Set.of("request_uri"));
                return;
            }
            connection.setAutoCommit(false);
            try {
                for (String command : sql.split(";")) {
                    if (!command.isBlank()) {
                        try (Statement statement = connection.createStatement()) {
                            statement.execute(command);
                        }
                    }
                }
                if (!tableNames(connection).equals(TABLES) || applicationId(connection) != APPLICATION_ID) {
                    throw new IllegalStateException("Falha ao criar o esquema SQLite da OBM");
                }
                connection.commit();
            } catch (SQLException | RuntimeException error) {
                connection.rollback();
                throw error;
            }
        }
    }

    private static Set<String> tableNames(Connection connection) throws SQLException {
        Set<String> tables = new java.util.HashSet<>();
        try (Statement statement = connection.createStatement();
             ResultSet rows = statement.executeQuery("SELECT name FROM sqlite_master WHERE type='table'")) {
            while (rows.next()) {
                tables.add(rows.getString("name"));
            }
        }
        return tables;
    }

    private static int applicationId(Connection connection) throws SQLException {
        try (Statement statement = connection.createStatement();
             ResultSet rows = statement.executeQuery("PRAGMA application_id")) {
            return rows.next() ? rows.getInt(1) : 0;
        }
    }

    private static void requireColumns(Connection connection, String table, Set<String> expected)
            throws SQLException {
        Set<String> found = new java.util.HashSet<>();
        try (Statement statement = connection.createStatement();
             ResultSet rows = statement.executeQuery("PRAGMA table_info(" + table + ")")) {
            while (rows.next()) {
                found.add(rows.getString("name"));
            }
        }
        if (!found.containsAll(expected)) {
            throw new IllegalStateException("Banco SQLite antigo incompatível: crie um novo arquivo de banco");
        }
    }
}
