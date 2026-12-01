package app.analise.fundamentalista.collector.modules.obmfundamental.model;

import java.math.BigDecimal;
import java.time.LocalDate;

public record ObmFundamental(String metricCode, LocalDate fiscalPeriod, BigDecimal value) {}
