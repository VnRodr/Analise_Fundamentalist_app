package app.analise.fundamentalista.collector.modules.company.service;

import app.analise.fundamentalista.collector.modules.company.model.AssetType;
import app.analise.fundamentalista.collector.modules.company.model.Company;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.json.JsonMapper;

import java.io.IOException;
import java.util.ArrayList;
import java.util.List;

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

    public SearchPage parseSearchPage(byte[] json, int requestedPage, int requestedSize)
            throws IOException {
        JsonNode root = mapper.readTree(json);
        JsonNode data = root == null ? null : root.path("data");
        JsonNode meta = root == null ? null : root.path("meta");
        if (data == null || !data.isArray() || meta == null
                || !meta.path("page").canConvertToInt()
                || meta.path("page").intValue() != requestedPage
                || !meta.path("page_size").canConvertToInt()
                || meta.path("page_size").intValue() != requestedSize
                || !meta.path("total").canConvertToInt() || meta.path("total").intValue() < 0
                || data.size() > requestedSize) {
            throw new IllegalArgumentException("Página de busca da OBM inválida");
        }
        List<SearchResult> results = new ArrayList<>();
        for (JsonNode item : data) {
            String ticker = item.path("identifier").asText("").trim();
            String name = item.path("name").asText("").trim();
            String typeCode = item.path("type").asText("");
            if (!ticker.matches("[A-Z0-9]{4,12}") || name.isEmpty()) {
                continue;
            }
            for (AssetType type : AssetType.values()) {
                if (type.path().equals(typeCode)) {
                    results.add(new SearchResult(ticker, name, type.path()));
                    break;
                }
            }
        }
        return new SearchPage(List.copyOf(results), requestedPage, requestedSize,
                meta.path("total").intValue());
    }

    public record SearchResult(String ticker, String name, String type) {}

    public record SearchPage(List<SearchResult> results, int page, int pageSize, int total) {}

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
