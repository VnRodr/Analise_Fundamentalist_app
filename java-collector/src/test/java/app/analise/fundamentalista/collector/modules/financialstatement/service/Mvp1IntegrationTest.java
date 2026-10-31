package app.analise.fundamentalista.collector.modules.financialstatement.service;

import app.analise.fundamentalista.collector.config.SqliteConnection;
import app.analise.fundamentalista.collector.migration.service.MigrationService;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.sql.Connection;
import java.sql.ResultSet;
import java.sql.SQLException;
import java.sql.Statement;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertThrows;

class Mvp1IntegrationTest {
    @TempDir Path temporary;

    @Test
    void migratesImportsAndPreservesTheFirstRevision() throws Exception {
        Path database = temporary.resolve("investments.db");
        Path migrations = Path.of("..", "database", "migrations");
        Path fixture = Path.of("..", "data", "sample_financials.tsv");

        MigrationService migration = new MigrationService();
        assertEquals(1, migration.apply(database, migrations));
        assertEquals(0, migration.apply(database, migrations));
        assertEquals(3, new ManualImportService().importTsv(database, fixture));
        assertThrows(SQLException.class, () -> new ManualImportService().importTsv(database, fixture));

        try (Connection connection = SqliteConnection.open(database);
             Statement statement = connection.createStatement()) {
            try (ResultSet result = statement.executeQuery("SELECT COUNT(*) FROM financial_items")) {
                result.next();
                assertEquals(3, result.getInt(1));
            }
            try (ResultSet result = statement.executeQuery("SELECT COUNT(*) FROM financial_periods")) {
                result.next();
                assertEquals(1, result.getInt(1));
            }
            try (ResultSet result = statement.executeQuery("PRAGMA foreign_keys")) {
                result.next();
                assertEquals(1, result.getInt(1));
            }
        }
    }

    @Test
    void importsNegativeDecimalsAndMissingAmounts() throws Exception {
        Path database = temporary.resolve("missing-values.db");
        new MigrationService().apply(database, Path.of("..", "database", "migrations"));
        String header = Files.readAllLines(Path.of("..", "data", "sample_financials.tsv"), StandardCharsets.UTF_8).getFirst();
        String base = "DEMO4\tEXEMPLO\tOutra Empresa\tIndustrial\tBRL\t2024-01-01\t2024-12-31\tannual\tconsolidated\t2025-03-01\t1\tmanual://test/missing\t";
        Path file = temporary.resolve("missing-values.tsv");
        Files.writeString(file, header + "\n"
                + base + "OPERATING_CASH_FLOW\tFluxo operacional\t-1200.50\tBRL\n"
                + base + "CAPEX\tInvestimento\t\tBRL\n", StandardCharsets.UTF_8);

        assertEquals(2, new ManualImportService().importTsv(database, file));
        try (Connection connection = SqliteConnection.open(database);
             Statement statement = connection.createStatement()) {
            try (ResultSet result = statement.executeQuery(
                    "SELECT amount, missing_flag FROM financial_items WHERE account_code = 'OPERATING_CASH_FLOW'")) {
                result.next();
                assertEquals("-1200.50", result.getString("amount"));
                assertEquals(0, result.getInt("missing_flag"));
            }
            try (ResultSet result = statement.executeQuery(
                    "SELECT amount, missing_flag FROM financial_items WHERE account_code = 'CAPEX'")) {
                result.next();
                assertNull(result.getString("amount"));
                assertEquals(1, result.getInt("missing_flag"));
            }
        }
    }

    @Test
    void rollsBackTheWholeStatementWhenAnAccountIsDuplicated() throws Exception {
        Path database = temporary.resolve("duplicate-accounts.db");
        new MigrationService().apply(database, Path.of("..", "database", "migrations"));
        String header = Files.readAllLines(Path.of("..", "data", "sample_financials.tsv"), StandardCharsets.UTF_8).getFirst();
        String row = "DEMO5\tEXEMPLO\tEmpresa Duplicada\tIndustrial\tBRL\t2024-01-01\t2024-12-31\tannual\tconsolidated\t2025-03-01\t1\tmanual://test/duplicate\tREVENUE\tReceita\t100.00\tBRL";
        Path file = temporary.resolve("duplicate-accounts.tsv");
        Files.writeString(file, header + "\n" + row + "\n" + row + "\n", StandardCharsets.UTF_8);

        assertThrows(SQLException.class, () -> new ManualImportService().importTsv(database, file));
        try (Connection connection = SqliteConnection.open(database);
             Statement statement = connection.createStatement();
             ResultSet result = statement.executeQuery(
                     "SELECT (SELECT COUNT(*) FROM companies), (SELECT COUNT(*) FROM financial_periods), "
                             + "(SELECT COUNT(*) FROM financial_items), (SELECT COUNT(*) FROM import_logs)")) {
            result.next();
            assertEquals(0, result.getInt(1));
            assertEquals(0, result.getInt(2));
            assertEquals(0, result.getInt(3));
            assertEquals(0, result.getInt(4));
        }
    }
}
