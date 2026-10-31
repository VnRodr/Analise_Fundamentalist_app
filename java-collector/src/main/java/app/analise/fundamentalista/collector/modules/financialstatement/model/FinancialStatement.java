package app.analise.fundamentalista.collector.modules.financialstatement.model;

import app.analise.fundamentalista.collector.modules.company.model.Company;
import app.analise.fundamentalista.collector.modules.datasource.model.DataSource;
import app.analise.fundamentalista.collector.modules.financialitem.model.FinancialItem;
import app.analise.fundamentalista.collector.modules.financialperiod.model.FinancialPeriod;

import java.util.List;
import java.util.Objects;

public record FinancialStatement(Company company, FinancialPeriod period,
                                 DataSource source, List<FinancialItem> items) {
    public FinancialStatement {
        Objects.requireNonNull(company);
        Objects.requireNonNull(period);
        Objects.requireNonNull(source);
        items = List.copyOf(items);
        if (items.isEmpty() || items.stream().anyMatch(item -> !item.currency().equals(company.currency()))) {
            throw new IllegalArgumentException("Demonstrativo sem contas ou com moeda inconsistente");
        }
    }
}
