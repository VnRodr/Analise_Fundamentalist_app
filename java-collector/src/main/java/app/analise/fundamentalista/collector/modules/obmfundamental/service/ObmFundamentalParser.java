package app.analise.fundamentalista.collector.modules.obmfundamental.service;

import app.analise.fundamentalista.collector.modules.obmfundamental.model.ObmFundamental;
import com.fasterxml.jackson.databind.DeserializationFeature;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.cfg.JsonNodeFeature;
import com.fasterxml.jackson.databind.json.JsonMapper;

import java.io.IOException;
import java.time.LocalDate;
import java.time.format.DateTimeParseException;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Set;

public final class ObmFundamentalParser {
    private final JsonMapper mapper = JsonMapper.builder()
            .enable(DeserializationFeature.USE_BIG_DECIMAL_FOR_FLOATS)
            .disable(JsonNodeFeature.STRIP_TRAILING_BIGDECIMAL_ZEROES)
            .build();

    public Parsed parse(byte[] json) throws IOException {
        JsonNode root = mapper.readTree(json);
        JsonNode series = root == null ? null : root.path("data").path("series");
        String sourceCode = root == null ? "" : root.path("source").path("code").asText("");
        if (series == null || !series.isArray() || sourceCode.isBlank()) {
            throw new IllegalArgumentException("Fundamentos da OBM sem série ou origem válida");
        }
        LocalDate referenceDate = parseDate(root.path("reference_date"), true);
        List<ObmFundamental> values = new ArrayList<>();
        Set<String> keys = new HashSet<>();
        for (JsonNode metric : series) {
            String code = metric.path("metric_code").asText("");
            JsonNode points = metric.path("points");
            if (!code.matches("[a-z0-9_]+") || !points.isArray()) {
                throw new IllegalArgumentException("Métrica OBM inválida");
            }
            for (JsonNode point : points) {
                if (!code.equals(point.path("metric_code").asText())) {
                    throw new IllegalArgumentException("Código da métrica OBM divergente");
                }
                LocalDate period = parseDate(point.path("fiscal_period"), false);
                JsonNode value = point.path("value");
                if (!value.isNumber() && !value.isNull()) {
                    throw new IllegalArgumentException("Valor de métrica OBM inválido");
                }
                if (!keys.add(code + ":" + period)) {
                    throw new IllegalArgumentException("Métrica OBM duplicada no período");
                }
                values.add(new ObmFundamental(code, period,
                        value.isNumber() ? value.decimalValue() : null));
            }
        }
        return new Parsed(List.copyOf(values), sourceCode, referenceDate);
    }

    private static LocalDate parseDate(JsonNode node, boolean optional) {
        if (optional && (node.isMissingNode() || node.isNull())) {
            return null;
        }
        try {
            return LocalDate.parse(node.asText());
        } catch (DateTimeParseException error) {
            throw new IllegalArgumentException("Data inválida nos fundamentos OBM", error);
        }
    }

    public record Parsed(List<ObmFundamental> values, String upstreamSourceCode,
                         LocalDate referenceDate) {}
}
