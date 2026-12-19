"""Componentes visuais compartilhados, baseados em analise-b3.fig."""

import re
from html import escape

import streamlit as st


ASSET_TYPES = {"equities": "Ação", "bdrs": "BDR", "fiis": "FII", "etfs": "ETF"}


def brand() -> None:
    st.sidebar.markdown(
        '<div class="brand"><span class="brand-mark" aria-hidden="true">'
        '<i></i><i></i><i></i></span><span>Análise B3</span></div>',
        unsafe_allow_html=True,
    )


def context_bar() -> None:
    st.markdown(
        '<div class="context-bar"><span class="mobile-brand">Análise B3</span></div>',
        unsafe_allow_html=True,
    )


def page_header(title: str, description: str | None = None) -> None:
    st.header(title, anchor=False)
    if description:
        st.markdown(f'<p class="page-intro">{escape(description)}</p>', unsafe_allow_html=True)


def asset_identity(company: dict) -> None:
    asset_type = ASSET_TYPES.get(company.get("asset_type", company.get("type")), "Ativo")
    sector = company.get("sector") or "Setor não informado"
    currency = company.get("currency") or "Moeda não informada"
    st.markdown(
        '<div class="asset-identity">'
        f'<div class="asset-identity__title"><h1>{escape(company["ticker"])}</h1>'
        f'<span class="badge badge--asset">{escape(asset_type)}</span></div>'
        f'<p>{escape(company.get("name") or "Ativo")}</p>'
        f'<small>{escape(sector)} · {escape(currency)}</small></div>',
        unsafe_allow_html=True,
    )


def count_card(label: str, value: int) -> None:
    number = f"{value:,}".replace(",", ".")
    st.markdown(
        '<div class="count-card">'
        f'<div class="count-card__label">{escape(label)}</div>'
        f'<strong>{number}</strong></div>',
        unsafe_allow_html=True,
    )


def empty_state(title: str, description: str | None = None) -> None:
    detail = f'<p>{escape(description)}</p>' if description else ""
    st.markdown(
        '<div class="empty-state" role="status"><span aria-hidden="true">◇</span>'
        f'<strong>{escape(title)}</strong>{detail}</div>',
        unsafe_allow_html=True,
    )


def message_text(value: object) -> str:
    """Oculta a identificação do fornecedor apenas na apresentação das mensagens."""
    text = str(value)
    text = re.sub(
        r"https?://(?:api\.)?obm\.com\.br[^\s]*",
        "fonte de dados",
        text,
        flags=re.IGNORECASE,
    )
    text = text.replace("OBM_API_KEY", "credencial de acesso")
    text = re.sub(r"\bColeta OBM\b", "Atualização", text, flags=re.IGNORECASE)
    return re.sub(r"\bOBM\b", "fonte de dados", text, flags=re.IGNORECASE)
