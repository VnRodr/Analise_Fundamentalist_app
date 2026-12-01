package app.analise.fundamentalista.collector.modules.company.service;

import app.analise.fundamentalista.collector.modules.company.model.AssetType;
import app.analise.fundamentalista.collector.modules.company.model.Company;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.json.JsonMapper;

import java.io.IOException;

public final class ObmCompanyParser {
    private final JsonMapper mapper = new JsonMapper();

    public AssetType parseSearch(byte[] json, String ticker) throws IOException {
        JsonNode root = mapper.readTree(json);
        JsonNode data = root == null ? null : root.path("data");
        if (data == null || !data.isArray() || !root.path("meta").path("total").canConvertToInt()) {
            throw new IllegalArgumentException("Busca da OBM inválida");
        }
        AssetType found = null;
        for (JsonNode result : data) {
            if (ticker.equals(result.path("identifier").asText())) {
                AssetType type = AssetType.fromApi(result.path("type").asText());
                if (found != null) {
                    throw new IllegalArgumentException("Ticker ambíguo no catálogo OBM: " + ticker);
                }
                found = type;
            }
        }
        if (found == null) {
            throw new IllegalArgumentException("Ticker não encontrado na OBM: " + ticker);
        }
        return found;
    }

    public Company parseDetail(byte[] json, String ticker, AssetType type) throws IOException {
        JsonNode root = mapper.readTree(json);
        JsonNode detail = root == null ? null : root.path("data");
        if (detail == null || !detail.isObject()
                || !ticker.equals(detail.path("ticker").asText())
                || !"b3".equals(root.path("source").path("code").asText())) {
            throw new IllegalArgumentException("Cadastro do ticker inválido na OBM: " + ticker);
        }
        String name = detail.path("name").asText("").trim();
        if (name.isEmpty()) {
            throw new IllegalArgumentException("Cadastro da OBM sem nome: " + ticker);
        }
        String currency = detail.path("currency_code").asText("");
        if (currency.isBlank()) {
            currency = "BRL"; // Preços dos instrumentos negociados na B3 são em reais.
        }
        if (!"BRL".equals(currency)) {
            throw new IllegalArgumentException("Moeda inesperada na OBM para " + ticker + ": " + currency);
        }
        String sector = detail.path("sector").asText("").trim();
        return new Company(ticker, "B3", name, sector, currency, type);
    }
}
