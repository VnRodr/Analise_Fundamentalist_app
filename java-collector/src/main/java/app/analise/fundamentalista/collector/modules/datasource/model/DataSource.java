package app.analise.fundamentalista.collector.modules.datasource.model;

import java.time.Instant;
import java.util.Objects;

public record DataSource(String provider, String sourceUri, Instant collectedAt,
                         String checksum, String licenseNote) {
    public DataSource {
        Objects.requireNonNull(provider);
        Objects.requireNonNull(sourceUri);
        Objects.requireNonNull(collectedAt);
        Objects.requireNonNull(checksum);
        if (provider.isBlank() || sourceUri.isBlank() || !checksum.matches("[0-9a-f]{64}")) {
            throw new IllegalArgumentException("Origem dos dados inválida");
        }
    }
}
