package app.analise.fundamentalista.collector.modules.marketprice.service;

import app.analise.fundamentalista.collector.config.SqliteConnection;
import app.analise.fundamentalista.collector.migration.service.MigrationService;
import app.analise.fundamentalista.collector.modules.company.model.AssetType;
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
import java.time.LocalDate;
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

    @TempDir Path temporary;
    private HttpServer server;

    @AfterEach
    void stopServer() {
        if (server != null) {
            server.stop(0);
        }
    }

    @Test
    void importsObmPricesKeepingRawAndAdjustedBasesSeparate() throws Exception {
        Path database = initializedDatabase();
        AtomicReference<String> key = new AtomicReference<>();
        startServer(exchange -> {
            key.set(exchange.getRequestHeaders().getFirst("X-API-Key"));
            respond(exchange, 200, response(2, 1, points()));
        });

        assertEquals(2, service().collect(database, "WEGE3", START, END));
        assertEquals(0, service().collect(database, "WEGE3", START, END));
        assertEquals("secret-key", key.get());

        try (Connection connection = SqliteConnection.open(database);
             Statement statement = connection.createStatement()) {
            try (ResultSet result = statement.executeQuery(
                    "SELECT price_date, close, adjusted_close, high, currency FROM market_prices ORDER BY price_date")) {
                assertTrue(result.next());
                assertEquals("2025-10-01", result.getString("price_date"));
                assertEquals("14.64", result.getString("close"));
                assertEquals("5.630769", result.getString("adjusted_close"));
                assertEquals("15.25", result.getString("high"));
                assertEquals("BRL", result.getString("currency"));
                assertTrue(result.next());
                assertEquals("2025-10-02", result.getString("price_date"));
                assertEquals("15.00", result.getString("close"));
                assertNull(result.getString("high"));
                assertFalse(result.next());
            }
            try (ResultSet result = statement.executeQuery(
                    "SELECT provider, source_uri FROM data_sources WHERE source_uri LIKE '%/prices?%'")) {
                assertTrue(result.next());
                assertEquals("obm", result.getString("provider"));
                assertTrue(result.getString("source_uri").contains("page_size=200"));
                assertFalse(result.getString("source_uri").contains("secret-key"));
                assertFalse(result.next());
            }
            try (ResultSet result = statement.executeQuery(
                    "SELECT name, sector, asset_type, source_id FROM companies WHERE ticker = 'WEGE3'")) {
                assertTrue(result.next());
                assertEquals("WEG S.A.", result.getString("name"));
                assertEquals("Bens Industriais", result.getString("sector"));
                assertEquals("equities", result.getString("asset_type"));
                assertTrue(result.getLong("source_id") > 0);
            }
            try (ResultSet result = statement.executeQuery(
                    "SELECT status, records_count FROM import_logs ORDER BY id")) {
                assertTrue(result.next());
                assertEquals("SUCCESS", result.getString("status"));
                assertEquals(2, result.getInt("records_count"));
                assertTrue(result.next());
                assertEquals(0, result.getInt("records_count"));
                assertFalse(result.next());
            }
        }
    }

    @Test
    void validatesAllPagesBeforeWritingAnything() throws Exception {
        Path database = initializedDatabase();
        startServer(exchange -> {
            String query = exchange.getRequestURI().getQuery();
            if (query.contains("page=1&")) {
                respond(exchange, 200, response(201, 1, uniquePoints(200)));
            } else {
                respond(exchange, 200, response(201, 2,
                        point("2025-01-01", "14.64", "5.630769", "15.25")));
            }
        });

        assertThrows(IllegalArgumentException.class,
                () -> service().collect(database, "WEGE3", LocalDate.parse("2025-01-01"), END));
        assertEquals(0, count(database, "market_prices"));
        assertEquals(0, count(database, "data_sources"));
        assertEquals(0, count(database, "companies"));
        assertEquals(1, count(database, "import_logs"));
    }

    @Test
    void rejectsMissingRawCloseWithoutFillingItWithAdjustedClose() throws Exception {
        Path database = initializedDatabase();
        startServer(exchange -> respond(exchange, 200,
                response(1, 1, point("2025-10-01", "null", "5.630769", "15.25"))));

        assertThrows(IllegalArgumentException.class,
                () -> service().collect(database, "WEGE3", START, END));
        assertEquals(0, count(database, "market_prices"));
        assertEquals(1, count(database, "import_logs"));
    }

    @Test
    void logsAuthenticationFailureWithoutStoringTheKey() throws Exception {
        Path database = initializedDatabase();
        startServer(exchange -> respond(exchange, 401, "unauthorized"));

        IOException error = assertThrows(IOException.class,
                () -> service().collect(database, "WEGE3", START, END));
        assertEquals("OBM respondeu HTTP 401", error.getMessage());
        assertEquals(0, count(database, "market_prices"));
        try (Connection connection = SqliteConnection.open(database);
             Statement statement = connection.createStatement();
             ResultSet result = statement.executeQuery(
                     "SELECT status, error_message, request_uri FROM import_logs")) {
            assertTrue(result.next());
            assertEquals("FAILED", result.getString("status"));
            assertEquals("OBM respondeu HTTP 401", result.getString("error_message"));
            assertTrue(result.getString("request_uri").contains("WEGE3/prices"));
            assertFalse(result.getString("request_uri").contains("secret-key"));
        }
    }

    @Test
    void retriesTemporaryRateLimit() throws Exception {
        Path database = initializedDatabase();
        AtomicInteger calls = new AtomicInteger();
        startServer(exchange -> {
            if (calls.incrementAndGet() == 1) {
                exchange.getResponseHeaders().add("Retry-After", "0");
                respond(exchange, 429, "limited");
            } else {
                respond(exchange, 200, response(1, 1,
                        point("2025-10-01", "14.64", "5.630769", "15.25")));
            }
        });

        assertEquals(1, service().collect(database, "WEGE3", START, END));
        assertEquals(2, calls.get());
    }

    @Test
    void discoversFiiWithoutARegisteredCompany() throws Exception {
        Path database = initializedDatabase();
        startServer(AssetType.FIIS, exchange -> respond(exchange, 200,
                response(1, 1, point("2025-10-01", "144.62", "144.62", "148.33"))));

        assertEquals(1, service().collect(database, "HGLG11", START, END));
        try (Connection connection = SqliteConnection.open(database);
             Statement statement = connection.createStatement();
             ResultSet result = statement.executeQuery(
                     "SELECT ticker, name, sector, asset_type FROM companies")) {
            assertTrue(result.next());
            assertEquals("HGLG11", result.getString("ticker"));
            assertEquals("PATRIA LOG", result.getString("name"));
            assertEquals("", result.getString("sector"));
            assertEquals("fiis", result.getString("asset_type"));
        }
    }

    @Test
    void discoversBdrWithoutARegisteredCompany() throws Exception {
        assertDiscoversAsset(AssetType.BDRS, "AAPL34");
    }

    @Test
    void discoversEtfWithoutARegisteredCompany() throws Exception {
        assertDiscoversAsset(AssetType.ETFS, "BOVA11");
    }

    private void assertDiscoversAsset(AssetType type, String ticker) throws Exception {
        Path database = initializedDatabase();
        startServer(type, exchange -> respond(exchange, 200,
                response(1, 1, point("2025-10-01", "100.00", "100.00", "101.00"))));

        assertEquals(1, service().collect(database, ticker, START, END));
        try (Connection connection = SqliteConnection.open(database);
             Statement statement = connection.createStatement();
             ResultSet result = statement.executeQuery("SELECT ticker, asset_type FROM companies")) {
            assertTrue(result.next());
            assertEquals(ticker, result.getString("ticker"));
            assertEquals(type.path(), result.getString("asset_type"));
        }
    }

    private Path initializedDatabase() throws Exception {
        Path database = temporary.resolve("prices.db");
        new MigrationService().apply(database, Path.of("..", "database", "migrations"));
        return database;
    }

    private MarketPriceCollectionService service() {
        return new MarketPriceCollectionService(new ObmHistoricalClient(
                URI.create("http://127.0.0.1:" + server.getAddress().getPort()),
                "secret-key", Duration.ofSeconds(2), Duration.ZERO));
    }

    private void startServer(com.sun.net.httpserver.HttpHandler handler) throws IOException {
        startServer(AssetType.EQUITIES, handler);
    }

    private void startServer(AssetType type, com.sun.net.httpserver.HttpHandler handler) throws IOException {
        String ticker = switch (type) {
            case EQUITIES -> "WEGE3";
            case BDRS -> "AAPL34";
            case FIIS -> "HGLG11";
            case ETFS -> "BOVA11";
        };
        String name = switch (type) {
            case EQUITIES -> "WEG S.A.";
            case FIIS -> "PATRIA LOG";
            default -> ticker;
        };
        String sector = type == AssetType.EQUITIES ? "\"Bens Industriais\"" : "null";
        String currency = type == AssetType.EQUITIES ? "\"BRL\"" : "null";
        server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        server.createContext("/v1/search", exchange -> respond(exchange, 200,
                "{\"data\":[{\"identifier\":\"" + ticker + "\",\"name\":\"" + name
                        + "\",\"type\":\"" + type.path()
                        + "\"}],\"meta\":{\"total\":1}}"));
        server.createContext("/v1/" + type.path() + "/" + ticker, exchange -> {
            if (exchange.getRequestURI().getPath().endsWith("/prices")) {
                handler.handle(exchange);
            } else {
                respond(exchange, 200, "{\"data\":{\"ticker\":\"" + ticker
                        + "\",\"name\":\"" + name + "\",\"sector\":" + sector
                        + ",\"currency_code\":" + currency
                        + "},\"source\":{\"code\":\"b3\"}}");
            }
        });
        server.start();
    }

    private static void respond(HttpExchange exchange, int status, String body) throws IOException {
        byte[] bytes = body.getBytes(StandardCharsets.UTF_8);
        exchange.sendResponseHeaders(status, bytes.length);
        try (var output = exchange.getResponseBody()) {
            output.write(bytes);
        }
    }

    private static String response(int total, int page, String points) {
        return "{\"data\":[" + points + "],\"meta\":{\"page\":" + page
                + ",\"page_size\":200,\"total\":" + total + "},\"source\":{\"code\":\"b3\"}}";
    }

    private static String points() {
        return point("2025-10-01", "14.64", "5.630769", "15.25") + ","
                + point("2025-10-02", "15.00", "5.77", "null");
    }

    private static String uniquePoints(int count) {
        java.util.List<String> points = new java.util.ArrayList<>();
        for (int day = 0; day < count; day++) {
            points.add(point(LocalDate.parse("2025-01-01").plusDays(day).toString(),
                    "14.64", "5.630769", "15.25"));
        }
        return String.join(",", points);
    }

    private static String point(String date, String rawClose, String adjustedClose, String high) {
        return "{\"date\":\"" + date + "\",\"close_unadjusted\":" + rawClose
                + ",\"close\":" + adjustedClose + ",\"high\":" + high
                + ",\"close_basis\":\"close_adjusted\",\"ohlc_basis\":\"unadjusted\"}";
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
