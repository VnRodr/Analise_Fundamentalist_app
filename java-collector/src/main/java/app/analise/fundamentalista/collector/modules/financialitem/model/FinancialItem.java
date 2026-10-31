package app.analise.fundamentalista.collector.modules.financialitem.model;

import java.math.BigDecimal;
import java.util.Objects;

public record FinancialItem(String accountCode, String accountName, BigDecimal amount,
                            String unit, String currency) {
    public FinancialItem {
        Objects.requireNonNull(accountCode);
        Objects.requireNonNull(accountName);
        Objects.requireNonNull(unit);
        Objects.requireNonNull(currency);
        if (accountCode.isBlank() || accountName.isBlank() || unit.isBlank()
                || !currency.matches("[A-Z]{3}")) {
            throw new IllegalArgumentException("Conta financeira inválida");
        }
    }

    public boolean isMissing() {
        return amount == null;
    }
}
