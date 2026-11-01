package app.analise.fundamentalista.collector.modules.financialstatement.service;

import app.analise.fundamentalista.collector.config.SqliteConnection;
import app.analise.fundamentalista.collector.migration.service.MigrationService;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

import java.nio.file.Path;
import java.sql.Connection;
import java.sql.PreparedStatement;
import java.sql.ResultSet;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

class CvmPilotIntegrationTest {
    @TempDir Path temporary;

    @Test
    void importsTheFourOfficialWegStatementsWithoutLosingUnitsOrValues() throws Exception {
        Path database = temporary.resolve("pilot.db");
        new MigrationService().apply(database, Path.of("..", "database", "migrations"));
        ManualImportService importer = new ManualImportService();
        Path pilot = Path.of("..", "data", "pilot");

        assertEquals(34, importer.importTsv(database, pilot.resolve("wege3_dfp_2025_dre_con.tsv")));
        assertEquals(68, importer.importTsv(database, pilot.resolve("wege3_dfp_2025_bpa_con.tsv")));
        assertEquals(119, importer.importTsv(database, pilot.resolve("wege3_dfp_2025_bpp_con.tsv")));
        assertEquals(56, importer.importTsv(database, pilot.resolve("wege3_dfp_2025_dfc_mi_con.tsv")));

        try (Connection connection = SqliteConnection.open(database)) {
            assertEquals(4, count(connection, "financial_periods"));
            assertEquals(277, count(connection, "financial_items"));
            assertEquals(4, count(connection, "data_sources"));
            assertEquals(4, count(connection, "import_logs"));
            assertPeriod(connection, "DRE", "2025-01-01");
            assertPeriod(connection, "BPP", "2025-12-31");
            assertItem(connection, "DRE", "3.01", "40804110.0000000000");
            assertItem(connection, "DRE", "3.11", "6775958.0000000000");
            assertItem(connection, "BPP", "2.03", "18553364.0000000000");
            assertItem(connection, "DFC_MI", "6.01", "6451033.0000000000");
        }
    }

    private static void assertPeriod(Connection connection, String statementType, String start) throws Exception {
        try (PreparedStatement statement = connection.prepareStatement(
                "SELECT p.period_start, p.period_end, p.published_at, p.revision, p.scope, s.source_uri "
                        + "FROM financial_periods p JOIN data_sources s ON s.id = p.source_id "
                        + "WHERE p.statement_type = ?")) {
            statement.setString(1, statementType);
            try (ResultSet result = statement.executeQuery()) {
                assertTrue(result.next());
                assertEquals(start, result.getString("period_start"));
                assertEquals("2025-12-31", result.getString("period_end"));
                assertEquals("2026-02-25", result.getString("published_at"));
                assertEquals(1, result.getInt("revision"));
                assertEquals("consolidated", result.getString("scope"));
                assertEquals("https://dados.cvm.gov.br/dados/CIA_ABERTA/DOC/DFP/DADOS/"
                        + "dfp_cia_aberta_2025.zip", result.getString("source_uri"));
            }
        }
    }

    private static int count(Connection connection, String table) throws Exception {
        try (PreparedStatement statement = connection.prepareStatement("SELECT COUNT(*) FROM " + table);
             ResultSet result = statement.executeQuery()) {
            result.next();
            return result.getInt(1);
        }
    }

    private static void assertItem(Connection connection, String statementType, String code, String amount)
            throws Exception {
        try (PreparedStatement statement = connection.prepareStatement(
                "SELECT i.amount, i.unit FROM financial_items i JOIN financial_periods p ON p.id = i.period_id "
                        + "WHERE p.statement_type = ? AND i.account_code = ?")) {
            statement.setString(1, statementType);
            statement.setString(2, code);
            try (ResultSet result = statement.executeQuery()) {
                assertTrue(result.next());
                assertEquals(amount, result.getString("amount"));
                assertEquals("BRL_THOUSANDS", result.getString("unit"));
            }
        }
    }
}
