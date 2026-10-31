package app.analise.fundamentalista.collector.modules.company.model;

import java.util.Objects;

public record Company(String ticker, String market, String name, String sector, String currency) {
    public Company {
        Objects.requireNonNull(ticker);
        Objects.requireNonNull(market);
        Objects.requireNonNull(name);
        Objects.requireNonNull(sector);
        Objects.requireNonNull(currency);
        if (ticker.isBlank() || market.isBlank() || name.isBlank() || sector.isBlank()
                || !currency.matches("[A-Z]{3}")) {
            throw new IllegalArgumentException("Dados da empresa inválidos");
        }
    }
}
