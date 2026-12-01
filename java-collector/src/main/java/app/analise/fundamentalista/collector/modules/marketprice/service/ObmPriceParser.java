package app.analise.fundamentalista.collector.modules.marketprice.service;

import app.analise.fundamentalista.collector.modules.marketprice.model.MarketPrice;
import com.fasterxml.jackson.databind.DeserializationFeature;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.cfg.JsonNodeFeature;
import com.fasterxml.jackson.databind.json.JsonMapper;

import java.io.IOException;
import java.math.BigDecimal;
import java.time.LocalDate;
import java.time.format.DateTimeParseException;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Set;

public final class ObmPriceParser {
    private final JsonMapper mapper = JsonMapper.builder()
            .enable(DeserializationFeature.USE_BIG_DECIMAL_FOR_FLOATS)
            .disable(JsonNodeFeature.STRIP_TRAILING_BIGDECIMAL_ZEROES)
            .build();

    public Page parse(byte[] json, LocalDate start, LocalDate end, int requestedPage, int pageSize)
            throws IOException {
        JsonNode root = mapper.readTree(json);
        JsonNode data = root == null ? null : root.get("data");
        JsonNode meta = root == null ? null : root.get("meta");
        if (data == null || !data.isArray() || meta == null
                || !meta.path("page").canConvertToInt() || meta.path("page").intValue() != requestedPage
                || !meta.path("page_size").canConvertToInt() || meta.path("page_size").intValue() != pageSize
                || !meta.path("total").canConvertToInt() || meta.path("total").intValue() < 0
                || data.size() > pageSize || !"b3".equals(root.path("source").path("code").asText())) {
            throw new IllegalArgumentException("Resposta de preços da OBM inválida ou incompleta");
        }
        List<MarketPrice> prices = new ArrayList<>();
        Set<LocalDate> dates = new HashSet<>();
        for (JsonNode point : data) {
            JsonNode rawClose = point.path("close_unadjusted");
            JsonNode adjustedClose = point.path("close");
            JsonNode high = point.path("high");
            if (!rawClose.isNumber() || !adjustedClose.isNumber()
                    || (!high.isMissingNode() && !high.isNull() && !high.isNumber())
                    || !"close_adjusted".equals(point.path("close_basis").asText())
                    || !"unadjusted".equals(point.path("ohlc_basis").asText())) {
                throw new IllegalArgumentException("Preço da OBM sem fechamento bruto e ajustado válidos");
            }
            LocalDate date;
            try {
                date = LocalDate.parse(point.path("date").asText());
            } catch (DateTimeParseException error) {
                throw new IllegalArgumentException("Data de preço inválida na OBM", error);
            }
            if (date.isBefore(start) || date.isAfter(end) || !dates.add(date)) {
                throw new IllegalArgumentException("Data fora do intervalo ou duplicada na resposta da OBM");
            }
            BigDecimal highValue = high.isNumber() ? high.decimalValue() : null;
            MarketPrice price = new MarketPrice(date, rawClose.decimalValue(),
                    adjustedClose.decimalValue(), highValue);
            if (highValue != null && price.close().compareTo(highValue) > 0) {
                throw new IllegalArgumentException("Fechamento bruto acima da máxima na OBM");
            }
            prices.add(price);
        }
        return new Page(List.copyOf(prices), meta.path("total").intValue());
    }

    public record Page(List<MarketPrice> prices, int total) {}
}
