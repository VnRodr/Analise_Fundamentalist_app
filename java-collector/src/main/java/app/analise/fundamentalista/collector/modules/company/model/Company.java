package app.analise.fundamentalista.collector.modules.company.model;

import java.util.Objects;

public record Company(String ticker, String market, String name, String sector, String currency,
                      AssetType assetType) {
    public Company(String ticker, String market, String name, String sector, String currency) {
        this(ticker, market, name, sector, currency, AssetType.EQUITIES);
    }

    public Company {
        Objects.requireNonNull(ticker);
        Objects.requireNonNull(market);
        Objects.requireNonNull(name);
        Objects.requireNonNull(sector);
        Objects.requireNonNull(currency);
        Objects.requireNonNull(assetType);
        if (ticker.isBlank() || market.isBlank() || name.isBlank()
                || !currency.matches("[A-Z]{3}")) {
            throw new IllegalArgumentException("Dados da empresa inválidos");
        }
    }
}
