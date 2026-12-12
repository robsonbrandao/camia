"""
Recursos compartilhados pelas páginas (carregados uma vez por processo do
Streamlit): o triador com os casos de referência e o estado da IA local.
Triagem, Fila e Box usam o MESMO triador, então a fila classifica igual à
página Triagem.
"""

from __future__ import annotations

import streamlit as st

import base_casos
import llm_local
import triagem


def assinatura_dados() -> tuple:
    """Muda quando a versão ativa do modelo ou uma planilha muda -> recarrega o triador."""
    arqs = sorted(p for p in triagem.DADOS_DIR.glob("*") if p.suffix.lower() in (".xlsx", ".xlsm", ".csv")) \
        if triagem.DADOS_DIR.exists() else []
    try:
        con = base_casos.conectar()
        versao = (base_casos.versao_ativa(con), con.execute("SELECT COUNT(*) FROM versoes").fetchone()[0])
    except Exception:
        versao = None
    return (versao, *((p.name, p.stat().st_mtime) for p in arqs))


@st.cache_resource(show_spinner="Carregando os casos de referência...")
def _triador(_assinatura: tuple):
    casos, exemplo = triagem.carregar_casos()
    return triagem.Triador(casos), exemplo


def obter_triador():
    """(triador, base_de_exemplo?)"""
    return _triador(assinatura_dados())


@st.cache_data(ttl=30, show_spinner=False)
def llm_ok() -> bool:
    return llm_local.disponivel()
