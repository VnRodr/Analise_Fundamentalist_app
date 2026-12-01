package app.analise.fundamentalista.collector.modules.company.model;

public enum AssetType {
    EQUITIES("equities"), BDRS("bdrs"), FIIS("fiis"), ETFS("etfs");

    private final String path;

    AssetType(String path) {
        this.path = path;
    }

    public String path() {
        return path;
    }

    public static AssetType fromApi(String value) {
        for (AssetType type : values()) {
            if (type.path.equals(value)) {
                return type;
            }
        }
        throw new IllegalArgumentException("Classe de ativo não suportada pela aplicação: " + value);
    }
}
