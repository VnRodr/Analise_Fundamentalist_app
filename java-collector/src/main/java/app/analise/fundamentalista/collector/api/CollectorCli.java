package app.analise.fundamentalista.collector.api;

import java.net.URI;
import java.nio.file.Path;
import java.time.LocalDate;
import java.util.Map;

import com.fasterxml.jackson.databind.json.JsonMapper;
import app.analise.fundamentalista.collector.config.SchemaInitializer;
import app.analise.fundamentalista.collector.modules.company.service.ObmAssetSearchService;
import app.analise.fundamentalista.collector.modules.datasource.service.ObmHistoricalClient;
import app.analise.fundamentalista.collector.modules.marketprice.service.MarketPriceCollectionService;
import app.analise.fundamentalista.collector.modules.obmfundamental.service.ObmFundamentalCollectionService;

public final class CollectorCli {
    private CollectorCli() {}

    public static void main(String[] args) throws Exception {
        if (args.length < 1) {
            usage();
            System.exit(2);
        }
        switch (args[0]) {
            case "init-db" -> {
                if (args.length != 2) {
                    usage();
                    System.exit(2);
                }
                new SchemaInitializer().initialize(Path.of(args[1]));
                System.out.println("Banco SQLite pronto");
            }
            case "collect-prices" -> {
                if (args.length != 5) {
                    usage();
                    System.exit(2);
                }
                ObmHistoricalClient client = new ObmHistoricalClient(
                        URI.create("https://api.obm.com.br"), System.getenv("OBM_API_KEY"));
                int count = new MarketPriceCollectionService(client).collect(
                        Path.of(args[1]), args[2], LocalDate.parse(args[3]), LocalDate.parse(args[4]));
                System.out.println("Preços importados: " + count);
            }
            case "collect-fundamentals" -> {
                if (args.length != 3) {
                    usage();
                    System.exit(2);
                }
                ObmHistoricalClient client = new ObmHistoricalClient(
                        URI.create("https://api.obm.com.br"), System.getenv("OBM_API_KEY"));
                int count = new ObmFundamentalCollectionService(client).collect(Path.of(args[1]), args[2]);
                System.out.println("Fundamentos OBM importados: " + count);
            }
            case "search-assets" -> {
                if (args.length != 2 && args.length != 3) {
                    usage();
                    System.exit(2);
                }
                int page = args.length == 3 ? Integer.parseInt(args[2]) : 1;
                ObmHistoricalClient client = new ObmHistoricalClient(
                        URI.create("https://api.obm.com.br"), System.getenv("OBM_API_KEY"));
                var found = new ObmAssetSearchService(client).search(args[1], page);
                System.out.println(new JsonMapper().writeValueAsString(Map.of(
                        "results", found.results(), "page", found.page(),
                        "page_size", found.pageSize(), "total", found.total())));
            }
            default -> {
                usage();
                System.exit(2);
            }
        }
    }

    private static void usage() {
        System.err.println("Uso: init-db <banco.db> | "
                + "collect-prices <banco.db> <ticker> <data-inicial> <data-final> | "
                + "collect-fundamentals <banco.db> <ticker> | search-assets <nome-ou-ticker> [página]");
    }
}
