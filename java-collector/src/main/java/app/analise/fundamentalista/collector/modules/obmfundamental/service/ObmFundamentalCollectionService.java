package app.analise.fundamentalista.collector.modules.obmfundamental.service;

import app.analise.fundamentalista.collector.config.SqliteConnection;
import app.analise.fundamentalista.collector.modules.company.repository.CompanyRepository;
import app.analise.fundamentalista.collector.modules.datasource.model.DataSource;
import app.analise.fundamentalista.collector.modules.datasource.repository.DataSourceRepository;
import app.analise.fundamentalista.collector.modules.datasource.service.ObmHistoricalClient;
import app.analise.fundamentalista.collector.modules.importlog.model.ImportLog;
import app.analise.fundamentalista.collector.modules.importlog.repository.ImportLogRepository;
import app.analise.fundamentalista.collector.modules.obmfundamental.repository.ObmFundamentalRepository;
import app.analise.fundamentalista.collector.shared.Checksum;

import java.io.IOException;
import java.net.URI;
import java.nio.file.Path;
import java.sql.Connection;
import java.sql.SQLException;
import java.time.Instant;

public final class ObmFundamentalCollectionService {
    private final ObmHistoricalClient client;
    private final ObmFundamentalParser parser = new ObmFundamentalParser();

    public ObmFundamentalCollectionService(ObmHistoricalClient client) {
        this.client = client;
    }

    public int collect(Path database, String ticker) throws IOException, SQLException,
            InterruptedException {
        if (!ticker.matches("[A-Z0-9]{4,12}")) {
            throw new IllegalArgumentException("Ticker inválido");
        }
        URI uri = client.fundamentalsUri(ticker);
        Instant startedAt = Instant.now();
        try {
            long companyId;
            try (Connection connection = SqliteConnection.open(database)) {
                companyId = new CompanyRepository(connection).findExistingObmEquity(ticker);
            }
            byte[] response = client.fetch(uri);
            ObmFundamentalParser.Parsed parsed = parser.parse(response);
            try (Connection connection = SqliteConnection.open(database)) {
                connection.setAutoCommit(false);
                try {
                    long sourceId = new DataSourceRepository(connection).findOrCreate(
                            new DataSource("obm", uri.toString(), Instant.now(),
                                    Checksum.sha256(response), null));
                    int inserted = new ObmFundamentalRepository(connection).insertAll(companyId,
                            sourceId, parsed.upstreamSourceCode(), parsed.referenceDate(),
                            parsed.values());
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
                String message = error.getMessage() == null ? error.getClass().getSimpleName()
                        : error.getMessage();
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
