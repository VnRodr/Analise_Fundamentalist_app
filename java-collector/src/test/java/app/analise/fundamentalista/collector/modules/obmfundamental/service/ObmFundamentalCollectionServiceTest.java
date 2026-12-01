package app.analise.fundamentalista.collector.modules.obmfundamental.service;

import app.analise.fundamentalista.collector.config.SqliteConnection;
import app.analise.fundamentalista.collector.migration.service.MigrationService;
import app.analise.fundamentalista.collector.modules.company.model.Company;
import app.analise.fundamentalista.collector.modules.company.repository.CompanyRepository;
import app.analise.fundamentalista.collector.modules.datasource.model.DataSource;
import app.analise.fundamentalista.collector.modules.datasource.repository.DataSourceRepository;
import app.analise.fundamentalista.collector.modules.datasource.service.ObmHistoricalClient;
import com.sun.net.httpserver.HttpExchange;
import com.sun.net.httpserver.HttpServer;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

import java.io.IOException;
import java.net.InetSocketAddress;
import java.net.URI;
import java.nio.charset.StandardCharsets;
import java.nio.file.Path;
import java.sql.Connection;
import java.sql.ResultSet;
import java.sql.Statement;
import java.time.Duration;
import java.time.Instant;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

class ObmFundamentalCollectionServiceTest {
    @TempDir Path temporary;
    private HttpServer server;

    @AfterEach
    void stopServer() {
        if (server != null) {
            server.stop(0);
        }
    }

    @Test
    void storesExactSeriesAndKeepsApiProvenance() throws Exception {
        Path database = initializedDatabase();
        startServer(validResponse());

        assertEquals(2, service().collect(database, "WEGE3"));
        assertEquals(0, service().collect(database, "WEGE3"));

        try (Connection connection = SqliteConnection.open(database);
             Statement statement = connection.createStatement();
             ResultSet result = statement.executeQuery(
                     "SELECT metric_code, fiscal_period, value, upstream_source_code, reference_date "
                             + "FROM obm_fundamentals ORDER BY fiscal_period")) {
            assertTrue(result.next());
            assertEquals("net_margin", result.getString("metric_code"));
            assertEquals("2025-12-31", result.getString("fiscal_period"));
            assertEquals("0.15332394", result.getString("value"));
            assertEquals("cvm", result.getString("upstream_source_code"));
            assertEquals("2026-09-30", result.getString("reference_date"));
            assertTrue(result.next());
            assertEquals("0.17571114", result.getString("value"));
            assertFalse(result.next());
        }
    }

    @Test
    void rejectsMalformedSeriesWithoutPartialRows() throws Exception {
        Path database = initializedDatabase();
        startServer(validResponse().replace("\"fiscal_period\":\"2026-09-30\"",
                "\"fiscal_period\":\"not-a-date\""));

        assertThrows(IllegalArgumentException.class, () -> service().collect(database, "WEGE3"));
        try (Connection connection = SqliteConnection.open(database);
             Statement statement = connection.createStatement()) {
            try (ResultSet result = statement.executeQuery("SELECT COUNT(*) FROM obm_fundamentals")) {
                assertTrue(result.next());
                assertEquals(0, result.getInt(1));
            }
            try (ResultSet result = statement.executeQuery(
                    "SELECT status FROM import_logs ORDER BY id DESC LIMIT 1")) {
                assertTrue(result.next());
                assertEquals("FAILED", result.getString("status"));
            }
        }
    }

    private Path initializedDatabase() throws Exception {
        Path database = temporary.resolve("fundamentals.db");
        new MigrationService().apply(database, Path.of("..", "database", "migrations"));
        try (Connection connection = SqliteConnection.open(database)) {
            long sourceId = new DataSourceRepository(connection).findOrCreate(new DataSource(
                    "obm", "https://api.obm.com.br/v1/equities/WEGE3", Instant.now(),
                    "0".repeat(64), null));
            new CompanyRepository(connection).findOrCreate(
                    new Company("WEGE3", "B3", "WEG S.A.", "Bens Industriais", "BRL"), sourceId);
        }
        return database;
    }

    private ObmFundamentalCollectionService service() {
        return new ObmFundamentalCollectionService(new ObmHistoricalClient(
                URI.create("http://127.0.0.1:" + server.getAddress().getPort()),
                "secret-key", Duration.ofSeconds(2), Duration.ZERO));
    }

    private void startServer(String body) throws IOException {
        server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        server.createContext("/v1/equities/WEGE3/fundamentals",
                exchange -> respond(exchange, 200, body));
        server.start();
    }

    private static void respond(HttpExchange exchange, int status, String body) throws IOException {
        byte[] bytes = body.getBytes(StandardCharsets.UTF_8);
        exchange.sendResponseHeaders(status, bytes.length);
        try (var output = exchange.getResponseBody()) {
            output.write(bytes);
        }
    }

    private static String validResponse() {
        return "{\"data\":{\"series\":[{\"metric_code\":\"net_margin\",\"points\":["
                + "{\"metric_code\":\"net_margin\",\"fiscal_period\":\"2025-12-31\","
                + "\"value\":0.15332394},"
                + "{\"metric_code\":\"net_margin\",\"fiscal_period\":\"2026-09-30\","
                + "\"value\":0.17571114}]}]},\"reference_date\":\"2026-09-30\","
                + "\"source\":{\"code\":\"cvm\"}}";
    }
}
