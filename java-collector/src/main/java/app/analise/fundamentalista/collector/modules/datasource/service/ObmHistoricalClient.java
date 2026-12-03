package app.analise.fundamentalista.collector.modules.datasource.service;

import app.analise.fundamentalista.collector.modules.company.model.AssetType;

import java.io.IOException;
import java.net.URI;
import java.net.URLEncoder;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.time.Duration;
import java.time.LocalDate;
import java.nio.charset.StandardCharsets;
import java.util.Objects;

public final class ObmHistoricalClient {
    private static final int MAX_ATTEMPTS = 3;
    private static final int MAX_RESPONSE_BYTES = 8 * 1024 * 1024;
    public static final int PAGE_SIZE = 200;

    private final HttpClient http;
    private final URI baseUri;
    private final String apiKey;
    private final Duration requestTimeout;
    private final Duration minimumInterval;
    private long lastRequestAtNanos;

    public ObmHistoricalClient(URI baseUri, String apiKey) {
        this(baseUri, apiKey, Duration.ofSeconds(20), Duration.ofMillis(6500));
    }

    public ObmHistoricalClient(URI baseUri, String apiKey, Duration requestTimeout,
                               Duration minimumInterval) {
        Objects.requireNonNull(baseUri);
        if (!"https".equals(baseUri.getScheme()) && !"http".equals(baseUri.getScheme())) {
            throw new IllegalArgumentException("Endereço HTTP inválido para a OBM");
        }
        if (apiKey == null || apiKey.isBlank()) {
            throw new IllegalArgumentException("Defina OBM_API_KEY para consultar a OBM");
        }
        if (requestTimeout == null || requestTimeout.isZero() || requestTimeout.isNegative()
                || minimumInterval == null || minimumInterval.isNegative()) {
            throw new IllegalArgumentException("Timeout ou intervalo HTTP inválido");
        }
        this.http = HttpClient.newBuilder().connectTimeout(Duration.ofSeconds(10)).build();
        this.baseUri = baseUri;
        this.apiKey = apiKey;
        this.requestTimeout = requestTimeout;
        this.minimumInterval = minimumInterval;
    }

    public URI searchUri(String ticker) {
        return searchUri(ticker, 1, PAGE_SIZE);
    }

    public URI searchUri(String query, int page, int pageSize) {
        String value = query == null ? "" : query.trim();
        if (value.isEmpty() || value.length() > 200 || page < 1
                || pageSize < 1 || pageSize > PAGE_SIZE) {
            throw new IllegalArgumentException("Consulta ou página de busca OBM inválida");
        }
        return baseUri.resolve("/v1/search?q=" + URLEncoder.encode(value, StandardCharsets.UTF_8)
                + "&page=" + page + "&page_size=" + pageSize);
    }

    public URI detailUri(String ticker, AssetType type) {
        return baseUri.resolve("/v1/" + type.path() + "/" + ticker);
    }

    public URI fundamentalsUri(String ticker) {
        return baseUri.resolve("/v1/equities/" + ticker + "/fundamentals?periods=80");
    }

    public URI requestUri(String ticker, AssetType type, LocalDate start, LocalDate end, int page) {
        if (page < 1) {
            throw new IllegalArgumentException("Página OBM inválida");
        }
        return baseUri.resolve("/v1/" + type.path() + "/" + ticker + "/prices?start=" + start
                + "&end=" + end + "&page=" + page + "&page_size=" + PAGE_SIZE);
    }

    public synchronized byte[] fetch(URI uri) throws IOException, InterruptedException {
        HttpRequest request = HttpRequest.newBuilder(uri)
                .timeout(requestTimeout)
                .header("Accept", "application/json")
                .header("X-API-Key", apiKey)
                .GET().build();
        for (int attempt = 1; attempt <= MAX_ATTEMPTS; attempt++) {
            throttle();
            try {
                lastRequestAtNanos = System.nanoTime();
                HttpResponse<byte[]> response = http.send(request, HttpResponse.BodyHandlers.ofByteArray());
                int status = response.statusCode();
                if (status == 200) {
                    if (response.body().length > MAX_RESPONSE_BYTES) {
                        throw new IOException("Resposta da OBM excede 8 MiB");
                    }
                    return response.body();
                }
                if (status == 429) {
                    long seconds = retryAfterSeconds(response);
                    if (attempt == MAX_ATTEMPTS || seconds > 120) {
                        throw new IOException("OBM respondeu HTTP 429; aguarde " + seconds + " segundos");
                    }
                    Thread.sleep(seconds * 1000);
                    continue;
                }
                if (status < 500 || attempt == MAX_ATTEMPTS) {
                    throw new IOException("OBM respondeu HTTP " + status);
                }
            } catch (IOException exception) {
                String message = exception.getMessage();
                if (attempt == MAX_ATTEMPTS || (message != null &&
                        (message.startsWith("OBM respondeu HTTP")
                                || message.startsWith("Resposta da OBM excede")))) {
                    throw exception;
                }
            }
            Thread.sleep(250L * attempt);
        }
        throw new IllegalStateException("Tentativas HTTP esgotadas");
    }

    private void throttle() throws InterruptedException {
        if (lastRequestAtNanos == 0) {
            return;
        }
        long remaining = minimumInterval.toNanos() - (System.nanoTime() - lastRequestAtNanos);
        if (remaining > 0) {
            Thread.sleep(Duration.ofNanos(remaining).toMillis() + 1);
        }
    }

    private static long retryAfterSeconds(HttpResponse<?> response) {
        try {
            return Math.max(0, Long.parseLong(response.headers().firstValue("Retry-After").orElse("60")));
        } catch (NumberFormatException ignored) {
            return 60;
        }
    }
}
