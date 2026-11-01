package app.analise.fundamentalista.collector.modules.datasource.service;

import java.io.IOException;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.time.Duration;
import java.time.LocalDate;
import java.util.Objects;

public final class BrapiHistoricalClient {
    private static final int MAX_ATTEMPTS = 3;
    private static final int MAX_RESPONSE_BYTES = 4 * 1024 * 1024;

    private final HttpClient http;
    private final URI baseUri;
    private final String token;
    private final Duration requestTimeout;

    public BrapiHistoricalClient(URI baseUri, String token) {
        this(baseUri, token, Duration.ofSeconds(20));
    }

    public BrapiHistoricalClient(URI baseUri, String token, Duration requestTimeout) {
        if (!"https".equals(baseUri.getScheme()) && !"http".equals(baseUri.getScheme())) {
            throw new IllegalArgumentException("Endereço HTTP inválido para a brapi");
        }
        Objects.requireNonNull(requestTimeout);
        if (requestTimeout.isNegative() || requestTimeout.isZero()) {
            throw new IllegalArgumentException("Timeout HTTP inválido");
        }
        this.http = HttpClient.newBuilder().connectTimeout(Duration.ofSeconds(10)).build();
        this.baseUri = baseUri;
        this.token = token;
        this.requestTimeout = requestTimeout;
    }

    public URI requestUri(String ticker, LocalDate start, LocalDate end) {
        return baseUri.resolve("/api/v2/stocks/historical?symbols=" + ticker
                + "&startDate=" + start + "&endDate=" + end + "&interval=1d&sortOrder=asc");
    }

    public byte[] fetch(URI uri) throws IOException, InterruptedException {
        HttpRequest.Builder request = HttpRequest.newBuilder(uri)
                .timeout(requestTimeout)
                .header("Accept", "application/json")
                .GET();
        if (token != null && !token.isBlank()) {
            request.header("Authorization", "Bearer " + token);
        }
        HttpRequest built = request.build();
        for (int attempt = 1; attempt <= MAX_ATTEMPTS; attempt++) {
            long delayMillis = 250L * attempt;
            try {
                HttpResponse<byte[]> response = http.send(built, HttpResponse.BodyHandlers.ofByteArray());
                int status = response.statusCode();
                if (status == 200) {
                    if (response.body().length > MAX_RESPONSE_BYTES) {
                        throw new IOException("Resposta da brapi excede 4 MiB");
                    }
                    return response.body();
                }
                if (status != 429 && status < 500) {
                    throw new IOException("brapi respondeu HTTP " + status);
                }
                if (attempt == MAX_ATTEMPTS) {
                    throw new IOException("brapi respondeu HTTP " + status + " após " + attempt + " tentativas");
                }
                if (status == 429) {
                    String retryAfter = response.headers().firstValue("Retry-After").orElse(null);
                    if (retryAfter != null) {
                        try {
                            long seconds = Long.parseLong(retryAfter);
                            if (seconds > 10) {
                                throw new IOException("brapi respondeu HTTP 429; aguarde " + seconds
                                        + " segundos antes de tentar novamente");
                            }
                            if (seconds >= 0) {
                                delayMillis = seconds * 1000;
                            }
                        } catch (NumberFormatException ignored) {
                            delayMillis = 1000L * attempt;
                        }
                    } else {
                        delayMillis = 1000L * attempt;
                    }
                }
            } catch (IOException exception) {
                String message = exception.getMessage();
                if (attempt == MAX_ATTEMPTS || (message != null &&
                        (message.startsWith("brapi respondeu HTTP")
                                || message.startsWith("Resposta da brapi excede")))) {
                    throw exception;
                }
            }
            Thread.sleep(delayMillis);
        }
        throw new IllegalStateException("Tentativas HTTP esgotadas");
    }
}
