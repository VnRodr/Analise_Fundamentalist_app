package app.analise.fundamentalista.collector.modules.marketprice.service;

import app.analise.fundamentalista.collector.config.SqliteConnection;
import app.analise.fundamentalista.collector.migration.service.MigrationService;
import app.analise.fundamentalista.collector.modules.company.model.Company;
import app.analise.fundamentalista.collector.modules.company.repository.CompanyRepository;
import app.analise.fundamentalista.collector.modules.datasource.service.BrapiHistoricalClient;
import app.analise.fundamentalista.collector.shared.Checksum;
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
import java.time.LocalDate;
import java.time.Duration;
import java.time.ZoneId;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.concurrent.atomic.AtomicReference;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

class MarketPriceCollectionServiceTest {
    private static final LocalDate START = LocalDate.parse("2025-10-01");
    private static final LocalDate END = LocalDate.parse("2025-10-02");
    private static final ZoneId MARKET_ZONE = ZoneId.of("America/Sao_Paulo");

    @TempDir Path temporary;
    private HttpServer server;

    @AfterEach
    void stopServer() {
        if (server != null) {
            server.stop(0);
        }
    }

    @Test
    void importsDailyPricesWithExactDecimalsAndProvenance() throws Exception {
        Path database = initializedDatabase();
        String body = validResponse();
        AtomicReference<String> authorization = new AtomicReference<>();
        startServer(exchange -> {
            authorization.set(exchange.getRequestHeaders().getFirst("Authorization"));
            respond(exchange, 200, body);
        });
        MarketPriceCollectionService service = service("secret-token");

        assertEquals(2, service.collect(database, "WEGE3", START, END));
        assertEquals(0, service.collect(database, "WEGE3", START, END));
        assertEquals("Bearer secret-token", authorization.get());

        try (Connection connection = SqliteConnection.open(database);
             Statement statement = connection.createStatement()) {
            try (ResultSet result = statement.executeQuery(
                    "SELECT price_date, close, adjusted_close, high, currency FROM market_prices ORDER BY price_date")) {
                assertTrue(result.next());
                assertEquals("2025-10-01", result.getString("price_date"));
                assertEquals("41.18", result.getString("close"));
                assertEquals("40.07", result.getString("adjusted_close"));
                assertEquals("41.53", result.getString("high"));
                assertEquals("BRL", result.getString("currency"));
                assertTrue(result.next());
                assertEquals("2025-10-02", result.getString("price_date"));
                assertEquals("42.00", result.getString("close"));
                assertNull(result.getString("adjusted_close"));
                assertEquals("42.75", result.getString("high"));
                assertFalse(result.next());
            }
            try (ResultSet result = statement.executeQuery(
                    "SELECT provider, source_uri, checksum FROM data_sources")) {
                assertTrue(result.next());
                assertEquals("brapi", result.getString("provider"));
                assertTrue(result.getString("source_uri").contains("startDate=2025-10-01"));
                assertFalse(result.getString("source_uri").contains("secret-token"));
                assertEquals(Checksum.sha256(body.getBytes(StandardCharsets.UTF_8)), result.getString("checksum"));
                assertFalse(result.next());
            }
            try (ResultSet result = statement.executeQuery(
                    "SELECT status, records_count FROM import_logs ORDER BY id")) {
                assertTrue(result.next());
                assertEquals("SUCCESS", result.getString("status"));
                assertEquals(2, result.getInt("records_count"));
                assertTrue(result.next());
                assertEquals("SUCCESS", result.getString("status"));
                assertEquals(0, result.getInt("records_count"));
                assertFalse(result.next());
            }
        }
    }

    @Test
    void retriesRateLimitAndImportsOnlyAfterSuccess() throws Exception {
        Path database = initializedDatabase();
        AtomicInteger calls = new AtomicInteger();
        startServer(exchange -> {
            if (calls.incrementAndGet() == 1) {
                exchange.getResponseHeaders().add("Retry-After", "0");
                respond(exchange, 429, "limite temporário");
            } else {
                respond(exchange, 200, validResponse());
            }
        });

        assertEquals(2, service(null).collect(database, "WEGE3", START, END));
        assertEquals(2, calls.get());
        assertEquals(2, count(database, "market_prices"));
        assertEquals(1, count(database, "import_logs"));
    }

    @Test
    void respectsLongRetryAfterWithoutHammeringTheApi() throws Exception {
        Path database = initializedDatabase();
        AtomicInteger calls = new AtomicInteger();
        startServer(exchange -> {
            calls.incrementAndGet();
            exchange.getResponseHeaders().add("Retry-After", "60");
            respond(exchange, 429, "limite temporário");
        });

        IOException error = assertThrows(IOException.class,
                () -> service(null).collect(database, "WEGE3", START, END));
        assertTrue(error.getMessage().contains("aguarde 60 segundos"));
        assertEquals(1, calls.get());
        assertEquals(0, count(database, "market_prices"));
        assertEquals(1, count(database, "import_logs"));
    }

    @Test
    void logsHttpFailuresWithoutPersistingPricesOrTokens() throws Exception {
        Path database = initializedDatabase();
        AtomicInteger calls = new AtomicInteger();
        startServer(exchange -> {
            calls.incrementAndGet();
            respond(exchange, 401, "unauthorized");
        });

        IOException error = assertThrows(IOException.class,
                () -> service("secret-token").collect(database, "WEGE3", START, END));
        assertEquals("brapi respondeu HTTP 401", error.getMessage());
        assertEquals(1, calls.get());
        assertEquals(0, count(database, "market_prices"));
        try (Connection connection = SqliteConnection.open(database);
             Statement statement = connection.createStatement();
             ResultSet result = statement.executeQuery(
                     "SELECT source_id, status, error_message, request_uri FROM import_logs")) {
            assertTrue(result.next());
            assertNull(result.getObject("source_id"));
            assertEquals("FAILED", result.getString("status"));
            assertEquals("brapi respondeu HTTP 401", result.getString("error_message"));
            assertTrue(result.getString("request_uri").contains("symbols=WEGE3"));
            assertFalse(result.getString("request_uri").contains("secret-token"));
        }
    }

    @Test
    void rejectsMalformedHistoryAndKeepsTheDatabaseEmpty() throws Exception {
        Path database = initializedDatabase();
        String malformed = validResponse().replace("\"symbol\":\"WEGE3\"", "\"symbol\":\"PETR4\"");
        startServer(exchange -> respond(exchange, 200, malformed));

        assertThrows(IllegalArgumentException.class,
                () -> service(null).collect(database, "WEGE3", START, END));
        assertEquals(0, count(database, "market_prices"));
        assertEquals(0, count(database, "data_sources"));
        try (Connection connection = SqliteConnection.open(database);
             Statement statement = connection.createStatement();
             ResultSet result = statement.executeQuery("SELECT status, request_uri FROM import_logs")) {
            assertTrue(result.next());
            assertEquals("FAILED", result.getString("status"));
            assertTrue(result.getString("request_uri").contains("startDate=2025-10-01"));
        }
    }

    @Test
    void rejectsDuplicateTradingDatesBeforeWritingAnyPrices() throws Exception {
        Path database = initializedDatabase();
        long first = START.atStartOfDay(MARKET_ZONE).toEpochSecond();
        long second = END.atStartOfDay(MARKET_ZONE).toEpochSecond();
        String duplicate = validResponse().replace("\"date\":" + second, "\"date\":" + first);
        startServer(exchange -> respond(exchange, 200, duplicate));

        assertThrows(IllegalArgumentException.class,
                () -> service(null).collect(database, "WEGE3", START, END));
        assertEquals(0, count(database, "market_prices"));
        assertEquals(1, count(database, "import_logs"));
    }

    @Test
    void rejectsInvalidDailyHighBeforeWritingPrices() throws Exception {
        Path database = initializedDatabase();
        startServer(exchange -> respond(exchange, 200,
                validResponse().replace("\"high\":41.53", "\"high\":-1")));

        assertThrows(IllegalArgumentException.class,
                () -> service(null).collect(database, "WEGE3", START, END));
        assertEquals(0, count(database, "market_prices"));
        assertEquals(1, count(database, "import_logs"));
    }

    @Test
    void logsTimeoutAfterRetriesWithoutPartialPrices() throws Exception {
        Path database = initializedDatabase();
        startServer(exchange -> {
            try {
                Thread.sleep(1500);
                respond(exchange, 200, validResponse());
            } catch (InterruptedException error) {
                Thread.currentThread().interrupt();
            } catch (IOException ignored) {
                // O cliente já fechou a conexão após o timeout.
            }
        });
        BrapiHistoricalClient client = new BrapiHistoricalClient(
                URI.create("http://127.0.0.1:" + server.getAddress().getPort()),
                null, Duration.ofMillis(100));

        assertThrows(IOException.class, () -> new MarketPriceCollectionService(client)
                .collect(database, "WEGE3", START, END));
        assertEquals(0, count(database, "market_prices"));
        try (Connection connection = SqliteConnection.open(database);
             Statement statement = connection.createStatement();
             ResultSet result = statement.executeQuery("SELECT status, records_count FROM import_logs")) {
            assertTrue(result.next());
            assertEquals("FAILED", result.getString("status"));
            assertEquals(0, result.getInt("records_count"));
            assertFalse(result.next());
        }
    }

    private Path initializedDatabase() throws Exception {
        Path database = temporary.resolve("prices.db");
        new MigrationService().apply(database, Path.of("..", "database", "migrations"));
        try (Connection connection = SqliteConnection.open(database)) {
            new CompanyRepository(connection).findOrCreate(
                    new Company("WEGE3", "B3", "WEG S.A.", "Industrial", "BRL"));
        }
        return database;
    }

    private MarketPriceCollectionService service(String token) {
        return new MarketPriceCollectionService(new BrapiHistoricalClient(
                URI.create("http://127.0.0.1:" + server.getAddress().getPort()), token));
    }

    private void startServer(com.sun.net.httpserver.HttpHandler handler) throws IOException {
        server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        server.createContext("/api/v2/stocks/historical", handler);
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
        long first = START.atStartOfDay(MARKET_ZONE).toEpochSecond();
        long second = END.atStartOfDay(MARKET_ZONE).toEpochSecond();
        return "{\"results\":[{\"requestedSymbol\":\"WEGE3\",\"symbol\":\"WEGE3\","
                + "\"data\":{\"usedInterval\":\"1d\",\"historicalDataPrice\":["
                + "{\"date\":" + first + ",\"close\":41.18,\"high\":41.53,\"adjustedClose\":40.07},"
                + "{\"date\":" + second + ",\"close\":42.00,\"high\":42.75,\"adjustedClose\":null}]}}]}";
    }

    private static int count(Path database, String table) throws Exception {
        try (Connection connection = SqliteConnection.open(database);
             Statement statement = connection.createStatement();
             ResultSet result = statement.executeQuery("SELECT COUNT(*) FROM " + table)) {
            result.next();
            return result.getInt(1);
        }
    }
}
