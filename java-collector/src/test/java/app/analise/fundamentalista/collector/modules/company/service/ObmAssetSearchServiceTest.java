package app.analise.fundamentalista.collector.modules.company.service;

import app.analise.fundamentalista.collector.modules.datasource.service.ObmHistoricalClient;
import com.sun.net.httpserver.HttpServer;
import org.junit.jupiter.api.Test;

import java.net.InetSocketAddress;
import java.net.URI;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.util.concurrent.atomic.AtomicReference;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;

class ObmAssetSearchServiceTest {
    @Test
    void searchesByNameAndFiltersUnsupportedClasses() throws Exception {
        HttpServer server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        AtomicReference<String> query = new AtomicReference<>();
        server.createContext("/v1/search", exchange -> {
            query.set(exchange.getRequestURI().getRawQuery());
            String body = "{" +
                    "\"data\":[" +
                    "{\"identifier\":\"BBAS3\",\"name\":\"Banco do Brasil\",\"type\":\"equities\"}," +
                    "{\"identifier\":\"AAPL34\",\"name\":\"Apple BDR\",\"type\":\"bdrs\"}," +
                    "{\"identifier\":\"123\",\"name\":\"Fundo\",\"type\":\"funds\"}" +
                    "],\"meta\":{\"page\":1,\"page_size\":10,\"total\":3}}";
            byte[] bytes = body.getBytes(StandardCharsets.UTF_8);
            exchange.sendResponseHeaders(200, bytes.length);
            try (var output = exchange.getResponseBody()) {
                output.write(bytes);
            }
        });
        server.start();
        try {
            var client = new ObmHistoricalClient(
                    URI.create("http://127.0.0.1:" + server.getAddress().getPort()),
                    "test-key", Duration.ofSeconds(2), Duration.ZERO);
            var page = new ObmAssetSearchService(client).search("Banco do Brasil", 1);
            assertEquals("q=Banco+do+Brasil&page=1&page_size=10", query.get());
            assertEquals(10, page.pageSize());
            assertEquals(3, page.total());
            assertEquals(2, page.results().size());
            assertEquals("BBAS3", page.results().get(0).ticker());
            assertEquals("equities", page.results().get(0).type());
            assertEquals("bdrs", page.results().get(1).type());
            assertThrows(IllegalArgumentException.class, () -> client.searchUri(" ", 1, 10));
        } finally {
            server.stop(0);
        }
    }
}
