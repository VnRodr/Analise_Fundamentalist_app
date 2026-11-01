package app.analise.fundamentalista.collector.modules.importlog.model;

import java.time.Instant;
import java.util.Objects;

public record ImportLog(Instant startedAt, Instant finishedAt, String status,
                        int recordsCount, String errorMessage) {
    public ImportLog {
        Objects.requireNonNull(startedAt);
        Objects.requireNonNull(finishedAt);
        Objects.requireNonNull(status);
        if (finishedAt.isBefore(startedAt) || status.isBlank() || recordsCount < 0) {
            throw new IllegalArgumentException("Log de importação inválido");
        }
    }

    public static ImportLog success(Instant startedAt, int recordsCount) {
        return new ImportLog(startedAt, Instant.now(), "SUCCESS", recordsCount, null);
    }

    public static ImportLog failure(Instant startedAt, String errorMessage) {
        return new ImportLog(startedAt, Instant.now(), "FAILED", 0, errorMessage);
    }
}
