package app.analise.fundamentalista.collector.config;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

import java.nio.file.Path;
import java.sql.Connection;
import java.sql.ResultSet;
import java.sql.Statement;
import java.util.HashSet;
import java.util.Set;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;

class SchemaInitializerTest {
    @TempDir Path temporary;

    @Test
    void createsOnlyCurrentObmTablesAndIsIdempotent() throws Exception {
        Path database = temporary.resolve("obm.db");
        SchemaInitializer initializer = new SchemaInitializer();
        initializer.initialize(database);
        initializer.initialize(database);

        Set<String> tables = new HashSet<>();
        try (Connection connection = SqliteConnection.open(database);
             Statement statement = connection.createStatement();
             ResultSet rows = statement.executeQuery(
                     "SELECT name FROM sqlite_master WHERE type='table'")) {
            while (rows.next()) {
                tables.add(rows.getString(1));
            }
        }
        assertEquals(Set.of("data_sources", "companies", "market_prices",
                "obm_fundamentals", "import_logs", "watchlist"), tables);
    }

    @Test
    void rejectsOldDatabaseWithoutRewritingIt() throws Exception {
        Path database = temporary.resolve("old.db");
        try (Connection connection = SqliteConnection.open(database);
             Statement statement = connection.createStatement()) {
            statement.execute("CREATE TABLE companies (id INTEGER PRIMARY KEY, ticker TEXT)");
        }
        assertThrows(IllegalStateException.class,
                () -> new SchemaInitializer().initialize(database));
        try (Connection connection = SqliteConnection.open(database);
             Statement statement = connection.createStatement();
             ResultSet rows = statement.executeQuery(
                     "SELECT name FROM sqlite_master WHERE type='table'")) {
            Set<String> names = new HashSet<>();
            while (rows.next()) {
                names.add(rows.getString(1));
            }
            assertEquals(Set.of("companies"), names);
        }
    }
}
