package app.analise.fundamentalista.collector.modules.marketprice.service;

import app.analise.fundamentalista.collector.config.SqliteConnection;
import app.analise.fundamentalista.collector.modules.company.repository.CompanyRepository;
import app.analise.fundamentalista.collector.modules.datasource.model.DataSource;
import app.analise.fundamentalista.collector.modules.datasource.repository.DataSourceRepository;
import app.analise.fundamentalista.collector.modules.datasource.service.BrapiHistoricalClient;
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
import java.util.List;

public final class MarketPriceCollectionService {
    private final BrapiHistoricalClient client;
    private final BrapiPriceParser parser = new BrapiPriceParser();

    public MarketPriceCollectionService(BrapiHistoricalClient client) {
        this.client = client;
    }

    public int collect(Path database, String ticker, LocalDate start, LocalDate end)
            throws IOException, SQLException, InterruptedException {
        if (!ticker.matches("[A-Z0-9]{4,12}") || start.isAfter(end)) {
            throw new IllegalArgumentException("Ticker ou intervalo de datas inválido");
        }
        URI uri = client.requestUri(ticker, start, end);
        Instant startedAt = Instant.now();
        long companyId;
        try (Connection connection = SqliteConnection.open(database)) {
            companyId = new CompanyRepository(connection).findExistingB3Company(ticker);
        }
        try {
            byte[] response = client.fetch(uri);
            List<MarketPrice> prices = parser.parse(response, ticker, start, end);
            DataSource source = new DataSource("brapi", uri.toString(), Instant.now(),
                    Checksum.sha256(response), null);
            try (Connection connection = SqliteConnection.open(database)) {
                connection.setAutoCommit(false);
                try {
                    long sourceId = new DataSourceRepository(connection).findOrCreate(source);
                    int inserted = new MarketPriceRepository(connection).insertAll(companyId, sourceId, prices);
                    new ImportLogRepository(connection).insert(
                            ImportLog.success(startedAt, inserted), sourceId, uri.toString());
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
}
