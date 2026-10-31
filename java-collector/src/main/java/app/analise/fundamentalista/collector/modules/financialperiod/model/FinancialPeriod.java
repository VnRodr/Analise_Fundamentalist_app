package app.analise.fundamentalista.collector.modules.financialperiod.model;

import java.time.LocalDate;
import java.util.Objects;

public record FinancialPeriod(LocalDate start, LocalDate end, String statementType,
                              String scope, LocalDate publishedAt, int revision) {
    public FinancialPeriod {
        Objects.requireNonNull(start);
        Objects.requireNonNull(end);
        Objects.requireNonNull(statementType);
        Objects.requireNonNull(scope);
        Objects.requireNonNull(publishedAt);
        if (start.isAfter(end) || statementType.isBlank() || scope.isBlank() || revision < 1) {
            throw new IllegalArgumentException("Período financeiro inválido");
        }
    }
}
