package app.analise.fundamentalista.collector.modules.marketprice.service;

import app.analise.fundamentalista.collector.modules.marketprice.model.MarketPrice;
import com.fasterxml.jackson.databind.DeserializationFeature;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.cfg.JsonNodeFeature;
import com.fasterxml.jackson.databind.json.JsonMapper;

import java.io.IOException;
import java.time.Instant;
import java.time.LocalDate;
import java.time.ZoneId;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Set;

public final class BrapiPriceParser {
    private static final ZoneId MARKET_ZONE = ZoneId.of("America/Sao_Paulo");
    private final JsonMapper mapper = JsonMapper.builder()
            .enable(DeserializationFeature.USE_BIG_DECIMAL_FOR_FLOATS)
            .disable(JsonNodeFeature.STRIP_TRAILING_BIGDECIMAL_ZEROES)
            .build();

    public List<MarketPrice> parse(byte[] json, String ticker, LocalDate start, LocalDate end)
            throws IOException {
        JsonNode root = mapper.readTree(json);
        JsonNode results = root == null ? null : root.get("results");
        if (results == null || !results.isArray() || results.size() != 1) {
            throw new IllegalArgumentException("Resposta da brapi sem resultado único");
        }
        JsonNode result = results.get(0);
        if (!ticker.equals(result.path("requestedSymbol").asText())
                || !ticker.equals(result.path("symbol").asText())) {
            throw new IllegalArgumentException("Ticker retornado pela brapi não corresponde ao cadastro");
        }
        JsonNode data = result.path("data");
        if (!"1d".equals(data.path("usedInterval").asText())) {
            throw new IllegalArgumentException("A brapi não retornou candles diários");
        }
        JsonNode history = data.path("historicalDataPrice");
        if (!history.isArray() || history.isEmpty()) {
            throw new IllegalArgumentException("A brapi não retornou preços históricos");
        }
        List<MarketPrice> prices = new ArrayList<>();
        Set<LocalDate> dates = new HashSet<>();
        for (JsonNode point : history) {
            JsonNode timestamp = point.path("date");
            JsonNode close = point.path("close");
            JsonNode high = point.path("high");
            JsonNode adjusted = point.path("adjustedClose");
            if (!timestamp.isIntegralNumber() || !timestamp.canConvertToLong() || !close.isNumber()
                    || (!adjusted.isMissingNode() && !adjusted.isNull() && !adjusted.isNumber())
                    || (!high.isMissingNode() && !high.isNull() && !high.isNumber())) {
                throw new IllegalArgumentException("Preço histórico da brapi incompleto ou inválido");
            }
            LocalDate date = Instant.ofEpochSecond(timestamp.longValue()).atZone(MARKET_ZONE).toLocalDate();
            if (date.isBefore(start) || date.isAfter(end) || !dates.add(date)) {
                throw new IllegalArgumentException("Data fora do intervalo ou duplicada na resposta da brapi");
            }
            prices.add(new MarketPrice(date, close.decimalValue(),
                    adjusted.isNumber() ? adjusted.decimalValue() : null,
                    high.isNumber() ? high.decimalValue() : null));
        }
        return prices;
    }
}
