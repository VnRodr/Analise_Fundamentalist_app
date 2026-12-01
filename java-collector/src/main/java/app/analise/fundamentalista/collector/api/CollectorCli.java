package app.analise.fundamentalista.collector.api;

import java.net.URI;
import java.nio.file.Path;
import java.time.LocalDate;

import app.analise.fundamentalista.collector.migration.service.MigrationService;
import app.analise.fundamentalista.collector.modules.datasource.service.ObmHistoricalClient;
import app.analise.fundamentalista.collector.modules.marketprice.service.MarketPriceCollectionService;
import app.analise.fundamentalista.collector.modules.obmfundamental.service.ObmFundamentalCollectionService;

public final class CollectorCli {
    private CollectorCli() {}

    public static void main(String[] args) throws Exception {
        if (args.length < 3) {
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
            case "collect-prices" -> {
                if (args.length != 5) {
                    usage();
                    System.exit(2);
                }
                ObmHistoricalClient client = new ObmHistoricalClient(
                        URI.create("https://api.obm.com.br"), System.getenv("OBM_API_KEY"));
                int count = new MarketPriceCollectionService(client).collect(
                        database, args[2], LocalDate.parse(args[3]), LocalDate.parse(args[4]));
                System.out.println("Preços importados: " + count);
            }
            case "collect-fundamentals" -> {
                if (args.length != 3) {
                    usage();
                    System.exit(2);
                }
                ObmHistoricalClient client = new ObmHistoricalClient(
                        URI.create("https://api.obm.com.br"), System.getenv("OBM_API_KEY"));
                int count = new ObmFundamentalCollectionService(client).collect(database, args[2]);
                System.out.println("Fundamentos OBM importados: " + count);
            }
            default -> {
                usage();
                System.exit(2);
            }
        }
    }

    private static void usage() {
        System.err.println("Uso: init-db <banco.db> <diretório-migrações> | "
                + "collect-prices <banco.db> <ticker> <data-inicial> <data-final> | "
                + "collect-fundamentals <banco.db> <ticker>");
    }
}
