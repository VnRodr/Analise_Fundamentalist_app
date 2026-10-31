package app.analise.fundamentalista.collector.modules.financialstatement.service;

import app.analise.fundamentalista.collector.modules.company.model.Company;
import app.analise.fundamentalista.collector.modules.datasource.model.DataSource;
import app.analise.fundamentalista.collector.modules.financialitem.model.FinancialItem;
import app.analise.fundamentalista.collector.modules.financialperiod.model.FinancialPeriod;
import app.analise.fundamentalista.collector.modules.financialstatement.model.FinancialStatement;
import app.analise.fundamentalista.collector.shared.Checksum;

import java.io.IOException;
import java.math.BigDecimal;
import java.nio.ByteBuffer;
import java.nio.charset.StandardCharsets;
import java.nio.charset.CodingErrorAction;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Instant;
import java.time.LocalDate;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;

public final class ManualStatementParser {
    private static final String HEADER = "ticker\tmarket\tcompany_name\tsector\tcurrency\tperiod_start\tperiod_end\tstatement_type\tscope\tpublished_at\trevision\tsource_uri\taccount_code\taccount_name\tamount\tunit";

    public FinancialStatement parse(Path file) throws IOException {
        byte[] bytes = Files.readAllBytes(file);
        String content = StandardCharsets.UTF_8.newDecoder()
                .onMalformedInput(CodingErrorAction.REPORT)
                .decode(ByteBuffer.wrap(bytes)).toString();
        List<String> lines = content.lines().toList();
        if (lines.size() < 2 || !HEADER.equals(lines.getFirst())) {
            throw new IllegalArgumentException("Arquivo TSV vazio ou cabeçalho inválido: " + file);
        }

        Row first = null;
        List<FinancialItem> items = new ArrayList<>();
        for (int index = 1; index < lines.size(); index++) {
            if (lines.get(index).isBlank()) {
                continue;
            }
            Row row = parseRow(lines.get(index), index + 1);
            if (first == null) {
                first = row;
            } else if (!first.sameDocument(row)) {
                throw new IllegalArgumentException("O arquivo deve conter uma empresa e um único período/revisão");
            }
            items.add(row.item());
        }
        if (first == null) {
            throw new IllegalArgumentException("Arquivo sem lançamentos financeiros: " + file);
        }

        DataSource source = new DataSource("manual", first.sourceUri(), Instant.now(),
                Checksum.sha256(bytes), null);
        return new FinancialStatement(first.company(), first.period(), source, items);
    }

    private static Row parseRow(String line, int lineNumber) {
        String[] fields = Arrays.stream(line.split("\t", -1)).map(String::trim).toArray(String[]::new);
        if (fields.length != 16) {
            throw new IllegalArgumentException("Linha " + lineNumber + ": esperadas 16 colunas TSV; recebidas " + fields.length);
        }
        for (int index = 0; index < fields.length; index++) {
            if (index != 14 && fields[index].isEmpty()) {
                throw new IllegalArgumentException("Linha " + lineNumber + ": coluna " + (index + 1) + " vazia");
            }
        }
        Company company = new Company(fields[0], fields[1], fields[2], fields[3], fields[4]);
        FinancialPeriod period = new FinancialPeriod(LocalDate.parse(fields[5]),
                LocalDate.parse(fields[6]), fields[7], fields[8], LocalDate.parse(fields[9]),
                Integer.parseInt(fields[10]));
        BigDecimal amount = fields[14].isEmpty() ? null : new BigDecimal(fields[14]);
        FinancialItem item = new FinancialItem(fields[12], fields[13], amount, fields[15], fields[4]);
        return new Row(company, period, fields[11], item);
    }

    private record Row(Company company, FinancialPeriod period, String sourceUri, FinancialItem item) {
        boolean sameDocument(Row other) {
            return company.equals(other.company) && period.equals(other.period)
                    && sourceUri.equals(other.sourceUri);
        }
    }
}
