package app.analise.fundamentalista.collector.modules.company.service;

import app.analise.fundamentalista.collector.modules.datasource.service.ObmHistoricalClient;

import java.io.IOException;

public final class ObmAssetSearchService {
    private final ObmHistoricalClient client;
    private final ObmCompanyParser parser = new ObmCompanyParser();

    public ObmAssetSearchService(ObmHistoricalClient client) {
        this.client = client;
    }

    public ObmCompanyParser.SearchPage search(String query, int page)
            throws IOException, InterruptedException {
        int size = 50;
        byte[] response = client.fetch(client.searchUri(query, page, size));
        return parser.parseSearchPage(response, page, size);
    }
}
