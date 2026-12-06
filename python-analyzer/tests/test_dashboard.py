import sqlite3
from datetime import date
from pathlib import Path

import pytest

from analyzer.database.dashboard import list_companies, list_obm_fundamentals, overview
from analyzer.database.watchlist_repository import (
    add_to_watchlist,
    list_watchlist,
    remove_from_watchlist,
)


ROOT = Path(__file__).resolve().parents[2]
SCHEMA = ROOT / "java-collector/src/main/resources/schema.sql"


def rendered_indicator_cards(app):
    markup = "".join(
        block.value
        for block in app.markdown
        if 'class="indicator-card-grid' in block.value
    )
    return markup.split('<div class="indicator-card"')[1:]


def dashboard_database(tmp_path):
    database = tmp_path / "dashboard.db"
    with sqlite3.connect(database) as connection:
        connection.execute("PRAGMA foreign_keys = ON")
        connection.executescript(SCHEMA.read_text(encoding="utf-8"))
        connection.executemany(
            "INSERT INTO data_sources(provider, source_uri, collected_at, checksum) "
            "VALUES ('obm', ?, ?, ?)",
            [
                (
                    "https://api.obm.com.br/v1/equities/TEST3",
                    "2026-02-25T00:00:00Z",
                    "detail",
                ),
                (
                    "https://api.obm.com.br/v1/equities/TEST3/prices",
                    "2026-02-26T00:00:00Z",
                    "price",
                ),
                (
                    "https://api.obm.com.br/v1/equities/TEST3/fundamentals",
                    "2026-02-27T00:00:00Z",
                    "metrics",
                ),
            ],
        )
        connection.execute(
            "INSERT INTO companies(ticker, market, name, sector, currency, asset_type, source_id) "
            "VALUES ('TEST3', 'B3', 'Empresa 3', 'Industrial', 'BRL', 'equities', 1)"
        )
        connection.execute(
            "INSERT INTO market_prices(company_id, price_date, close, high, currency, source_id) "
            "VALUES (1, '2026-02-26', '60', '61', 'BRL', 2)"
        )
        connection.execute(
            "INSERT INTO obm_fundamentals(company_id, metric_code, fiscal_period, value, "
            "upstream_source_code, reference_date, source_id) "
            "VALUES (1, 'net_margin', '2025-12-31', '0.15', 'cvm', '2026-02-27', 3)"
        )
    return database


def test_dashboard_reads_only_obm_data_and_watchlist_persists(tmp_path):
    database = dashboard_database(tmp_path)
    assert overview(database)["companies"] == 1
    assert overview(database)["prices"] == 1
    assert overview(database)["fundamentals"] == 1
    assert list_companies(database)[0]["ticker"] == "TEST3"
    assert list_obm_fundamentals(database, 1)[0]["value"] == "0.15"
    add_to_watchlist(database, 1, "Acompanhar")
    assert list_watchlist(database)[0]["note"] == "Acompanhar"
    remove_from_watchlist(database, 1)
    assert list_watchlist(database) == []


def test_streamlit_pages_render_obm_database(tmp_path):
    pytest.importorskip("streamlit")
    from streamlit.testing.v1 import AppTest

    database = dashboard_database(tmp_path)
    app = AppTest.from_file(ROOT / "interface" / "app.py").run()
    app.text_input[0].input(str(database)).run()
    assert not app.exception and not app.error
    for section in (
        "Ativos",
        "Indicadores",
        "Watchlist",
        "Atualizações e logs",
    ):
        next(radio for radio in app.radio if radio.label == "Seção").set_value(
            section
        ).run()
        assert not app.exception and not app.error, section


def test_indicator_values_and_period_filters(tmp_path):
    pytest.importorskip("streamlit")
    from streamlit.testing.v1 import AppTest
    import sys

    sys.path.insert(0, str(ROOT / "interface"))
    from app import _fundamental_value, _indicator_name

    assert _fundamental_value("1234.565") == "1.234,57"
    assert _fundamental_value("12.000") == "12"
    assert _fundamental_value("-0.005") == "-0,01"
    assert _fundamental_value(None) == "Ausente"
    assert _indicator_name("net_margin") == "Margem líquida"
    assert _indicator_name("current_ratio") == "Liquidez corrente"
    assert _indicator_name("unknown_metric") == "Unknown metric"

    database = dashboard_database(tmp_path)
    with sqlite3.connect(database) as connection:
        connection.executemany(
            "INSERT INTO obm_fundamentals(company_id, metric_code, fiscal_period, value, "
            "upstream_source_code, source_id) VALUES (1, 'net_margin', ?, ?, 'cvm', 3)",
            [("2025-06-30", "0.02456"), ("2024-12-31", "0.01235")],
        )
        connection.execute(
            "INSERT INTO obm_fundamentals(company_id, metric_code, fiscal_period, value, "
            "upstream_source_code, source_id) "
            "VALUES (1, 'current_ratio', '2025-06-30', '1.5', 'cvm', 3)"
        )
    app = AppTest.from_file(ROOT / "interface" / "app.py").run()
    next(field for field in app.text_input if field.label == "Caminho do SQLite").input(
        str(database)
    ).run()
    next(radio for radio in app.radio if radio.label == "Seção").set_value(
        "Indicadores"
    ).run()
    next(
        radio for radio in app.radio if radio.label == "Filtrar por período fiscal"
    ).set_value("Ano").run()
    next(field for field in app.selectbox if field.label == "Ano fiscal").select(
        "2024"
    ).run()
    assert app.dataframe[0].value["Período fiscal"].tolist() == ["2024-12-31"]
    assert app.dataframe[0].value["Indicador"].tolist() == ["Margem líquida"]
    assert app.dataframe[0].value["Valor"].tolist() == ["1,24%"]
    assert "Fonte" not in app.dataframe[0].value.columns
    next(field for field in app.selectbox if field.label == "Ano fiscal").select(
        "2025"
    ).run()
    annual = app.dataframe[0].value
    assert annual.set_index("Indicador")["Período fiscal"].to_dict() == {
        "Margem líquida": "2025-12-31",
        "Liquidez corrente": "2025-06-30",
    }
    next(
        field
        for field in app.toggle
        if field.label == "Mostrar todos os períodos do ano"
    ).set_value(True).run()
    assert app.dataframe[0].value["Indicador"].tolist().count("Margem líquida") == 2
    assert any("várias datas do ano" in caption.value for caption in app.caption)
    next(
        radio for radio in app.radio if radio.label == "Filtrar por período fiscal"
    ).set_value("Mês").run()
    next(field for field in app.selectbox if field.label == "Mês fiscal").select(
        "2025-06"
    ).run()
    monthly = app.dataframe[0].value
    assert monthly["Período fiscal"].tolist() == ["2025-06-30", "2025-06-30"]
    assert monthly.set_index("Indicador").loc["Margem líquida", "Valor"] == "2,46%"
    assert not app.exception and not app.error


def test_indicator_groups_individual_selection_and_missing_values(tmp_path):
    pytest.importorskip("streamlit")
    from streamlit.testing.v1 import AppTest
    import sys

    sys.path.insert(0, str(ROOT / "interface"))
    from indicator_catalog import (
        INDICATOR_GROUPS,
        INDICATOR_NAMES,
        MAIN_INDICATORS,
        OTHER_GROUP,
        group_codes,
    )

    categorized = [code for codes in INDICATOR_GROUPS.values() for code in codes]
    assert len(categorized) == len(set(categorized))
    assert set(categorized) == set(INDICATOR_NAMES)
    assert set(MAIN_INDICATORS) <= set(categorized)
    assert group_codes(OTHER_GROUP, {"unknown_metric", "net_margin"}) == {
        "unknown_metric"
    }

    database = dashboard_database(tmp_path)
    with sqlite3.connect(database) as connection:
        connection.executemany(
            "INSERT INTO obm_fundamentals(company_id, metric_code, fiscal_period, value, "
            "upstream_source_code, source_id) VALUES (1, ?, '2025-12-31', ?, 'cvm', 3)",
            [
                ("current_ratio", "1.5"),
                ("gross_margin", "0.23"),
                ("unknown_metric", "7"),
                ("net_debt_ebitda", None),
                ("gross_debt", None),
            ],
        )
        connection.execute(
            "INSERT INTO obm_fundamentals(company_id, metric_code, fiscal_period, value, "
            "upstream_source_code, source_id) "
            "VALUES (1, 'net_margin', '2024-12-31', '0.12', 'cvm', 3)"
        )

    app = AppTest.from_file(ROOT / "interface" / "app.py").run()
    next(field for field in app.text_input if field.label == "Caminho do SQLite").input(
        str(database)
    ).run()
    next(radio for radio in app.radio if radio.label == "Seção").set_value(
        "Indicadores"
    ).run()
    assert [tab.label for tab in app.tabs] == [
        "Principais", "Histórico completo", "Preço justo",
    ]
    assert app.dataframe[0].value["Indicador"].tolist() == [
        "Margem líquida",
        "Liquidez corrente",
        "Margem bruta",
        "Unknown metric",
    ]
    assert (
        app.dataframe[0].value.set_index("Indicador").loc["Margem líquida", "2024"]
        == "12,00%"
    )
    assert len(app.dataframe) == 1
    cards = rendered_indicator_cards(app)
    assert len(cards) == 2
    assert any("Liquidez corrente" in card for card in cards)
    assert any("Margem líquida" in card for card in cards)

    next(
        field for field in app.multiselect if field.label == "Adicionar grupos"
    ).set_value(["Margens"]).run()
    cards = rendered_indicator_cards(app)
    assert len(cards) == 3 and any(
        "Margem bruta" in card and "23,00%" in card for card in cards
    )
    next(
        field
        for field in app.multiselect
        if field.label == "Adicionar indicadores individuais"
    ).set_value(["unknown_metric"]).run()
    cards = rendered_indicator_cards(app)
    assert len(cards) == 4 and any("Unknown metric" in card for card in cards)

    next(
        field
        for field in app.toggle
        if field.label == "Incluir indicadores com valor ausente"
    ).set_value(True).run()
    assert "Dívida líquida / EBITDA" in app.dataframe[0].value["Indicador"].tolist()
    assert (
        app.dataframe[0]
        .value.set_index("Indicador")
        .loc["Dívida líquida / EBITDA", "Atual"]
        == "Ausente"
    )
    next(
        field for field in app.multiselect if field.label == "Adicionar grupos"
    ).set_value(["Margens", "Dívida e liquidez"]).run()
    cards = rendered_indicator_cards(app)
    assert any("Dívida bruta" in card and "Ausente" in card for card in cards)
    next(
        field
        for field in app.toggle
        if field.label == "Incluir indicadores com valor ausente"
    ).set_value(False).run()
    assert len(app.dataframe) == 1
    assert "Dívida bruta" not in app.dataframe[0].value["Indicador"].tolist()
    period = next(
        control
        for control in app.segmented_control
        if control.label == "Anos anteriores"
    )
    assert period.options == ["5 anos", "10 anos"]
    period.set_value("10 anos").run()
    assert "2015" in app.dataframe[0].value.columns
    assert not app.exception and not app.error


def test_price_tables_show_only_requested_summary_columns(tmp_path):
    pytest.importorskip("streamlit")
    from streamlit.testing.v1 import AppTest

    database = dashboard_database(tmp_path)
    app = AppTest.from_file(ROOT / "interface" / "app.py").run()
    next(field for field in app.text_input if field.label == "Caminho do SQLite").input(
        str(database)
    ).run()
    next(radio for radio in app.radio if radio.label == "Seção").set_value(
        "Ativos"
    ).run()
    assert not app.dataframe
    next(field for field in app.selectbox if field.label == "Escolha um ativo").select(
        "TEST3"
    ).run()

    assert [section.label for section in app.expander] == [
        "Resumo do ativo",
        "Evolução do preço",
        "Comparação anual",
        "Resumo mensal",
        "Cotações diárias",
        "Atualizar dados deste ativo pela OBM",
    ]
    annual, monthly, daily = (table.value for table in app.dataframe)
    assert annual.columns.tolist() == [
        "Ano",
        "Média dos fechamentos",
        "Maior fechamento",
        "Maior máxima diária",
    ]
    assert monthly.columns.tolist() == [
        "Mês",
        "Média dos fechamentos",
        "Maior fechamento",
        "Maior máxima diária",
    ]
    assert "Fonte" not in daily.columns
    assert not any("api.obm.com.br" in caption.value for caption in app.caption)
    assert not app.exception and not app.error


def test_asset_detail_can_switch_assets_and_return_to_list(tmp_path):
    pytest.importorskip("streamlit")
    from streamlit.testing.v1 import AppTest

    database = dashboard_database(tmp_path)
    with sqlite3.connect(database) as connection:
        connection.execute(
            "INSERT INTO companies(ticker, market, name, sector, currency, asset_type, source_id) "
            "VALUES ('OTHER4', 'B3', 'Outra empresa', '', 'BRL', 'equities', 1)"
        )
        connection.execute(
            "INSERT INTO market_prices(company_id, price_date, close, high, currency, source_id) "
            "VALUES (2, '2026-02-26', '85', '86', 'BRL', 2)"
        )

    app = AppTest.from_file(ROOT / "interface" / "app.py").run()
    next(field for field in app.text_input if field.label == "Caminho do SQLite").input(
        str(database)
    ).run()
    section = next(radio for radio in app.radio if radio.label == "Seção")
    section.set_value("Ativos").run()
    assert not app.dataframe and not app.metric
    next(field for field in app.selectbox if field.label == "Escolha um ativo").select(
        "TEST3"
    ).run()
    assert (
        next(radio for radio in app.radio if radio.label == "Seção").value
        == "Detalhes do ativo"
    )
    assert any(header.value.startswith("TEST3 ·") for header in app.header)
    assert any(
        "R$ 60,00" in block.value
        for block in app.markdown
        if 'class="asset-card' in block.value
    )
    assert any(
        "Sem pregão anterior recente" in block.value
        for block in app.markdown
        if 'class="asset-card' in block.value
    )

    next(field for field in app.selectbox if field.label == "Trocar de ativo").select(
        "OTHER4"
    ).run()
    assert any(header.value.startswith("OTHER4 ·") for header in app.header)
    assert any(
        "R$ 85,00" in block.value
        for block in app.markdown
        if 'class="asset-card' in block.value
    )
    next(
        button for button in app.button if button.label == "← Voltar aos ativos"
    ).click().run()
    assert (
        next(radio for radio in app.radio if radio.label == "Seção").value == "Ativos"
    )
    assert not app.dataframe and not app.metric
    assert (
        next(
            field for field in app.selectbox if field.label == "Escolha um ativo"
        ).value
        is None
    )
    assert not app.exception and not app.error


def test_asset_cards_use_stored_values_and_five_or_ten_year_buttons(tmp_path):
    pytest.importorskip("streamlit")
    from streamlit.testing.v1 import AppTest

    database = dashboard_database(tmp_path)
    with sqlite3.connect(database) as connection:
        connection.execute(
            "UPDATE market_prices SET adjusted_close='55' WHERE company_id=1 AND price_date='2026-02-26'"
        )
        connection.executemany(
            "INSERT INTO market_prices(company_id, price_date, close, adjusted_close, high, currency, source_id) "
            "VALUES (1, ?, ?, ?, '61', 'BRL', 2)",
            [("2025-02-27", "40", "35"), ("2026-02-25", "61", "54")],
        )
        connection.executemany(
            "INSERT INTO obm_fundamentals(company_id, metric_code, fiscal_period, value, "
            "upstream_source_code, source_id) VALUES (1, ?, '2025-12-31', ?, 'cvm', 3)",
            [("pl_ratio", "3.8"), ("p_vp", "1.06"), ("dy_12m", "0.0865")],
        )

    app = AppTest.from_file(ROOT / "interface" / "app.py").run()
    next(field for field in app.text_input if field.label == "Caminho do SQLite").input(
        str(database)
    ).run()
    next(radio for radio in app.radio if radio.label == "Seção").set_value(
        "Ativos"
    ).run()
    next(field for field in app.selectbox if field.label == "Escolha um ativo").select(
        "TEST3"
    ).run()
    cards = [
        block.value for block in app.markdown if 'class="asset-card' in block.value
    ]
    assert len(cards) == 5
    assert "R$ 60,00" in cards[0] and "-1,64%" in cards[0]
    assert "+57,14%" in cards[1] and "Base ajustada" in cards[1]
    assert "3,80" in cards[2] and "P/L" in cards[2]
    assert "1,06" in cards[3] and "P/VP" in cards[3]
    assert "8,65%" in cards[4] and "DY (12M)" in cards[4]
    period = next(
        control
        for control in app.segmented_control
        if control.label == "Período do gráfico"
    )
    assert period.options == ["5 anos", "10 anos"]
    period.set_value("10 anos").run()
    assert (
        next(
            control
            for control in app.segmented_control
            if control.label == "Período do gráfico"
        ).value
        == "10 anos"
    )
    next(
        control for control in app.date_input if control.label == "Fim da janela"
    ).set_value(date(2024, 1, 1)).run()
    assert any(
        "R$ 60,00" in block.value
        for block in app.markdown
        if 'class="asset-card' in block.value
    )
    assert any(
        "Não há pregões armazenados nessa janela" in info.value for info in app.info
    )
    assert not app.exception and not app.error


def test_fair_value_page_uses_matching_obm_ratios_and_reference_quote(tmp_path):
    pytest.importorskip("streamlit")
    from streamlit.testing.v1 import AppTest

    database = dashboard_database(tmp_path)
    with sqlite3.connect(database) as connection:
        connection.execute(
            "INSERT INTO market_prices(company_id, price_date, close, high, currency, source_id) "
            "VALUES (1, '2025-12-31', '30', '31', 'BRL', 2)"
        )
        connection.executemany(
            "INSERT INTO obm_fundamentals(company_id, metric_code, fiscal_period, value, "
            "upstream_source_code, reference_date, source_id) "
            "VALUES (1, ?, '2025-12-31', ?, 'cvm', '2025-12-31', 3)",
            [("pl_ratio", "10"), ("p_vp", "1.5")],
        )
    app = AppTest.from_file(ROOT / "interface" / "app.py").run()
    next(field for field in app.text_input if field.label == "Caminho do SQLite").input(
        str(database)
    ).run()
    next(radio for radio in app.radio if radio.label == "Seção").set_value(
        "Indicadores"
    ).run()
    next(tab for tab in app.tabs if tab.label == "Preço justo").select()
    cards = [
        block.value for block in app.markdown if 'class="asset-card' in block.value
    ]
    assert len(cards) == 3
    assert "R$ 60,00" in cards[0]
    assert "R$ 36,74" in cards[1]
    assert "-38,76%" in cards[2]
    assert any("LPA derivado: 3,00 BRL" in caption.value for caption in app.caption)
    assert not app.exception and not app.error


def test_streamlit_rejects_old_database(tmp_path):
    pytest.importorskip("streamlit")
    from streamlit.testing.v1 import AppTest

    database = tmp_path / "old.db"
    with sqlite3.connect(database) as connection:
        connection.execute(
            "CREATE TABLE companies (id INTEGER PRIMARY KEY, ticker TEXT)"
        )
    app = AppTest.from_file(ROOT / "interface" / "app.py").run()
    app.text_input[0].input(str(database)).run()
    assert any("Banco incompatível" in warning.value for warning in app.warning)


def test_asset_search_runs_only_after_submitting_form(tmp_path, monkeypatch):
    pytest.importorskip("streamlit")
    from streamlit.testing.v1 import AppTest
    import sys

    sys.path.insert(0, str(ROOT / "interface"))
    import collector_bridge

    calls = []
    monkeypatch.setattr(collector_bridge, "collector_available", lambda: True)
    monkeypatch.setattr(collector_bridge, "api_key_available", lambda: True)
    monkeypatch.setattr(
        collector_bridge,
        "search_assets",
        lambda query, page: (
            calls.append((query, page))
            or {
                "results": [{"ticker": "WEGE3", "name": "Weg", "type": "equities"}],
                "total": 1,
                "page_size": 50,
            }
        ),
    )

    database = dashboard_database(tmp_path)
    app = AppTest.from_file(ROOT / "interface" / "app.py").run()
    next(field for field in app.text_input if field.label == "Caminho do SQLite").input(
        str(database)
    ).run()
    next(radio for radio in app.radio if radio.label == "Seção").set_value(
        "Ativos"
    ).run()
    next(field for field in app.text_input if field.label == "Nome ou ticker").input(
        "Weg"
    )
    assert calls == []
    next(button for button in app.button if button.label == "Pesquisar").click().run()
    assert calls == [("Weg", 1)]
    next(field for field in app.selectbox if field.label == "Escolha um ativo").select(
        "TEST3"
    ).run()
    assert (
        next(radio for radio in app.radio if radio.label == "Seção").value
        == "Detalhes do ativo"
    )
    assert calls == [("Weg", 1)]
    next(
        button for button in app.button if button.label == "← Voltar aos ativos"
    ).click().run()
    next(
        button for button in app.button if button.label == "Selecionar ativo"
    ).click().run()
    assert (
        next(radio for radio in app.radio if radio.label == "Seção").value
        == "Detalhes do ativo"
    )
    assert any(header.value.startswith("WEGE3 ·") for header in app.header)
    assert calls == [("Weg", 1)]
    assert not app.exception and not app.error
