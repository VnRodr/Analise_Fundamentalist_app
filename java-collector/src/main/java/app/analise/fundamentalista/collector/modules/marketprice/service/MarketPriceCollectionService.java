package app.analise.fundamentalista.collector.modules.marketprice.service;

import app.analise.fundamentalista.collector.config.SqliteConnection;
import app.analise.fundamentalista.collector.modules.company.model.AssetType;
import app.analise.fundamentalista.collector.modules.company.model.Company;
import app.analise.fundamentalista.collector.modules.company.repository.CompanyRepository;
import app.analise.fundamentalista.collector.modules.company.service.ObmCompanyParser;
import app.analise.fundamentalista.collector.modules.datasource.model.DataSource;
import app.analise.fundamentalista.collector.modules.datasource.repository.DataSourceRepository;
import app.analise.fundamentalista.collector.modules.datasource.service.ObmHistoricalClient;
import app.analise.fundamentalista.collector.modules.importlog.model.ImportLog;
import app.analise.fundamentalista.collector.modules.importlog.repository.ImportLogRepository;
import app.analise.fundamentalista.collector.modules.marketprice.model.MarketPrice;
import app.analise.fundamentalista.collector.modules.marketprice.repository.MarketPriceRepository;
import app.analise.fundamentalista.collector.shared.Checksum;

import java.io.IOException;
import java.net.URI;
import java.nio.file.Path;
import java.sql.Connection;
import java.sql.SQLException;
import java.time.Instant;
import java.time.LocalDate;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Set;

public final class MarketPriceCollectionService {
    private final ObmHistoricalClient client;
    private final ObmPriceParser parser = new ObmPriceParser();
    private final ObmCompanyParser companyParser = new ObmCompanyParser();

    public MarketPriceCollectionService(ObmHistoricalClient client) {
        this.client = client;
    }

    public int collect(Path database, String ticker, LocalDate start, LocalDate end)
            throws IOException, SQLException, InterruptedException {
        if (!ticker.matches("[A-Z0-9]{4,12}") || start.isAfter(end)) {
            throw new IllegalArgumentException("Ticker ou intervalo de datas inválido");
        }
        URI uri = client.searchUri(ticker);
        Instant startedAt = Instant.now();
        try {
            byte[] searchResponse = client.fetch(uri);
            AssetType type = companyParser.parseSearch(searchResponse, ticker);
            uri = client.detailUri(ticker, type);
            byte[] detailResponse = client.fetch(uri);
            Company company = companyParser.parseDetail(detailResponse, ticker, type);
            URI detailUri = uri;
            List<PageResponse> pages = new ArrayList<>();
            Set<LocalDate> dates = new HashSet<>();
            int total = -1;
            for (int page = 1; total < 0 || page <= Math.max(1,
                    (total + ObmHistoricalClient.PAGE_SIZE - 1) / ObmHistoricalClient.PAGE_SIZE); page++) {
                uri = client.requestUri(ticker, type, start, end, page);
                byte[] response = client.fetch(uri);
                ObmPriceParser.Page parsed = parser.parse(response, start, end, page,
                        ObmHistoricalClient.PAGE_SIZE);
                if (total < 0) {
                    total = parsed.total();
                    if (total > 100_000) {
                        throw new IllegalArgumentException("Histórico da OBM excede o limite de segurança");
                    }
                } else if (total != parsed.total()) {
                    throw new IllegalArgumentException("Paginação da OBM mudou durante a coleta");
                }
                for (MarketPrice price : parsed.prices()) {
                    if (!dates.add(price.date())) {
                        throw new IllegalArgumentException("Data duplicada entre páginas da OBM");
                    }
                }
                pages.add(new PageResponse(uri, response, parsed.prices()));
            }
            if (dates.size() != total) {
                throw new IllegalArgumentException("Histórico da OBM incompleto: " + dates.size()
                        + " de " + total + " pregões");
            }
            try (Connection connection = SqliteConnection.open(database)) {
                connection.setAutoCommit(false);
                try {
                    int inserted = 0;
                    DataSourceRepository sources = new DataSourceRepository(connection);
                    MarketPriceRepository prices = new MarketPriceRepository(connection);
                    long detailSourceId = sources.findOrCreate(new DataSource("obm",
                            detailUri.toString(), Instant.now(), Checksum.sha256(detailResponse), null));
                    long companyId = new CompanyRepository(connection).findOrCreate(company, detailSourceId);
                    Long firstSourceId = null;
                    for (PageResponse page : pages) {
                        DataSource source = new DataSource("obm", page.uri().toString(), Instant.now(),
                                Checksum.sha256(page.body()), null);
                        long sourceId = sources.findOrCreate(source);
                        if (firstSourceId == null) {
                            firstSourceId = sourceId;
                        }
                        inserted += prices.insertAll(companyId, sourceId, page.prices());
                    }
                    new ImportLogRepository(connection).insert(
                            ImportLog.success(startedAt, inserted), firstSourceId,
                            pages.get(0).uri().toString());
                    connection.commit();
                    return inserted;
                } catch (SQLException | RuntimeException error) {
                    connection.rollback();
                    throw error;
                }
            }
        } catch (IOException | SQLException | InterruptedException | RuntimeException error) {
            if (error instanceof InterruptedException) {
                Thread.currentThread().interrupt();
            }
            try (Connection connection = SqliteConnection.open(database)) {
                String message = error.getMessage() == null ? error.getClass().getSimpleName() : error.getMessage();
                if (message.length() > 500) {
                    message = message.substring(0, 500);
                }
                new ImportLogRepository(connection).insert(
                        ImportLog.failure(startedAt, message), null, uri.toString());
            } catch (IOException | SQLException logError) {
                error.addSuppressed(logError);
            }
            throw error;
        }
    }

    private record PageResponse(URI uri, byte[] body, List<MarketPrice> prices) {}
}
