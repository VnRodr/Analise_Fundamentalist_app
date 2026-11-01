package app.analise.fundamentalista.collector.modules.marketprice.model;

import java.math.BigDecimal;
import java.time.LocalDate;
import java.util.Objects;

public record MarketPrice(LocalDate date, BigDecimal close, BigDecimal adjustedClose, BigDecimal high) {
    public MarketPrice {
        Objects.requireNonNull(date);
        Objects.requireNonNull(close);
        if (close.signum() <= 0 || (adjustedClose != null && adjustedClose.signum() <= 0)
                || (high != null && high.signum() <= 0)) {
            throw new IllegalArgumentException("Preço de fechamento inválido");
        }
    }
}
