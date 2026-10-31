package app.analise.fundamentalista.collector.modules.financialstatement.service;

import app.analise.fundamentalista.collector.config.SqliteConnection;
import app.analise.fundamentalista.collector.modules.company.repository.CompanyRepository;
import app.analise.fundamentalista.collector.modules.datasource.repository.DataSourceRepository;
import app.analise.fundamentalista.collector.modules.financialitem.repository.FinancialItemRepository;
import app.analise.fundamentalista.collector.modules.financialperiod.repository.FinancialPeriodRepository;
import app.analise.fundamentalista.collector.modules.financialstatement.model.FinancialStatement;
import app.analise.fundamentalista.collector.modules.importlog.model.ImportLog;
import app.analise.fundamentalista.collector.modules.importlog.repository.ImportLogRepository;

import java.io.IOException;
import java.nio.file.Path;
import java.sql.Connection;
import java.sql.SQLException;
import java.time.Instant;

public final class ManualImportService {
    private final ManualStatementParser parser = new ManualStatementParser();

    public int importTsv(Path database, Path file) throws IOException, SQLException {
        Instant startedAt = Instant.now();
        FinancialStatement document = parser.parse(file);

        try (Connection connection = SqliteConnection.open(database)) {
            connection.setAutoCommit(false);
            try {
                long companyId = new CompanyRepository(connection).findOrCreate(document.company());
                long sourceId = new DataSourceRepository(connection).findOrCreate(document.source());
                long periodId = new FinancialPeriodRepository(connection)
                        .insert(document.period(), companyId, sourceId);
                new FinancialItemRepository(connection).insertAll(document.items(), periodId, sourceId);
                new ImportLogRepository(connection).insert(
                        ImportLog.success(startedAt, document.items().size()), sourceId);
                connection.commit();
            } catch (SQLException | RuntimeException exception) {
                connection.rollback();
                throw exception;
            }
        }
        return document.items().size();
    }
}
