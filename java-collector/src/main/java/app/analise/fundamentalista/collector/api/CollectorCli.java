package app.analise.fundamentalista.collector.api;

import java.nio.file.Path;

import app.analise.fundamentalista.collector.migration.service.MigrationService;
import app.analise.fundamentalista.collector.modules.financialstatement.service.ManualImportService;

public final class CollectorCli {
    private CollectorCli() {}

    public static void main(String[] args) throws Exception {
        if (args.length != 3) {
            usage();
            System.exit(2);
        }
        Path database = Path.of(args[1]);
        switch (args[0]) {
            case "init-db" -> {
                int count = new MigrationService().apply(database, Path.of(args[2]));
                System.out.println("Banco pronto; migrações novas aplicadas: " + count);
            }
            case "import-tsv" -> {
                int count = new ManualImportService().importTsv(database, Path.of(args[2]));
                System.out.println("Lançamentos importados: " + count);
            }
            default -> {
                usage();
                System.exit(2);
            }
        }
    }

    private static void usage() {
        System.err.println("Uso: init-db <banco.db> <diretório-migrações> | import-tsv <banco.db> <arquivo.tsv>");
    }
}
