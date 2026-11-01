package app.analise.fundamentalista.collector.api;

import java.net.URI;
import java.nio.file.Path;
import java.time.LocalDate;

import app.analise.fundamentalista.collector.migration.service.MigrationService;
import app.analise.fundamentalista.collector.modules.datasource.service.BrapiHistoricalClient;
import app.analise.fundamentalista.collector.modules.financialstatement.service.ManualImportService;
import app.analise.fundamentalista.collector.modules.marketprice.service.MarketPriceCollectionService;

public final class CollectorCli {
    private CollectorCli() {}

    public static void main(String[] args) throws Exception {
        if (args.length < 3 || (args.length != 3 && !"collect-prices".equals(args[0]))) {
            usage();
            System.exit(2);
        }
        Path database = Path.of(args[1]);
        switch (args[0]) {
            case "init-db" -> {
                if (args.length != 3) {
                    usage();
                    System.exit(2);
                }
                int count = new MigrationService().apply(database, Path.of(args[2]));
                System.out.println("Banco pronto; migrações novas aplicadas: " + count);
            }
            case "import-tsv" -> {
                if (args.length != 3) {
                    usage();
                    System.exit(2);
                }
                int count = new ManualImportService().importTsv(database, Path.of(args[2]));
                System.out.println("Lançamentos importados: " + count);
            }
            case "collect-prices" -> {
                if (args.length != 5) {
                    usage();
                    System.exit(2);
                }
                BrapiHistoricalClient client = new BrapiHistoricalClient(
                        URI.create("https://brapi.dev"), System.getenv("BRAPI_TOKEN"));
                int count = new MarketPriceCollectionService(client).collect(
                        database, args[2], LocalDate.parse(args[3]), LocalDate.parse(args[4]));
                System.out.println("Preços importados: " + count);
            }
            default -> {
                usage();
                System.exit(2);
            }
        }
    }

    private static void usage() {
        System.err.println("Uso: init-db <banco.db> <diretório-migrações> | "
                + "import-tsv <banco.db> <arquivo.tsv> | "
                + "collect-prices <banco.db> <ticker> <data-inicial> <data-final>");
    }
}
