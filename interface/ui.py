"""Componentes visuais compartilhados, baseados em analise-b3.fig."""

from html import escape

import streamlit as st


ASSET_TYPES = {"equities": "Ação", "bdrs": "BDR", "fiis": "FII", "etfs": "ETF"}


def brand() -> None:
    st.sidebar.markdown(
        '<div class="brand"><span class="brand-mark" aria-hidden="true">'
        '<i></i><i></i><i></i></span><span>Análise B3</span></div>'
        '<p class="brand-description">Cotações e fundamentos · OBM</p>',
        unsafe_allow_html=True,
    )


def context_bar(section: str) -> None:
    st.markdown(
        f'<div class="context-bar"><span class="context-route">{escape(section)}</span>'
        '<span class="mobile-brand">Análise B3</span>'
        '<div class="context-meta"><span class="badge">DADOS LOCAIS</span>'
        '<span>Fonte única · OBM</span></div></div>', unsafe_allow_html=True,
    )


def page_header(title: str, description: str) -> None:
    st.header(title, anchor=False)
    st.markdown(f'<p class="page-intro">{escape(description)}</p>', unsafe_allow_html=True)


def asset_identity(company: dict) -> None:
    asset_type = ASSET_TYPES.get(company.get("asset_type", company.get("type")), "Ativo")
    sector = company.get("sector") or "Setor não informado"
    currency = company.get("currency") or "Moeda não informada"
    st.markdown(
        '<div class="asset-identity">'
        f'<div class="asset-identity__title"><h1>{escape(company["ticker"])}</h1>'
        f'<span class="badge badge--asset">{escape(asset_type)}</span></div>'
        f'<p>{escape(company.get("name") or "Ativo da OBM")}</p>'
        f'<small>{escape(sector)} · {escape(currency)}</small></div>',
        unsafe_allow_html=True,
    )


def count_card(label: str, value: int, detail: str) -> None:
    number = f"{value:,}".replace(",", ".")
    st.markdown(
        '<div class="count-card">'
        f'<div class="count-card__label">{escape(label)}</div>'
        f'<strong>{number}</strong><small>{escape(detail)}</small></div>',
        unsafe_allow_html=True,
    )


def empty_state(title: str, description: str) -> None:
    st.markdown(
        '<div class="empty-state" role="status"><span aria-hidden="true">◇</span>'
        f'<strong>{escape(title)}</strong><p>{escape(description)}</p></div>',
        unsafe_allow_html=True,
    )


def footer() -> None:
    st.markdown('<p class="page-footer">Dados e estatísticas, sem recomendação de investimento.</p>',
                unsafe_allow_html=True)
