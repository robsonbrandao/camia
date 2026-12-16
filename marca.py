"""
Identidade visual da CamIA: onde estão a logo e os ícones (assets/marca/).

A logo usa cores de MARCA (azul-petróleo #128A9A e magenta #D6246E), de
propósito diferentes das cores de saúde. Essas cores NUNCA são usadas para a
classificação de urgência: vermelho, laranja, amarelo, verde e azul ficam
reservados à triagem (classificacao.py).

Arquivos (SVG = original editável; PNG com fundo transparente):
  camia_logo.svg / .png            logo completa (balões em cima, nome embaixo)
  camia_logo_fundo_branco.png      a mesma, com fundo branco (slides, Word)
  camia_logo_horizontal.svg / .png balões à esquerda e nome à direita
  camia_icone.svg / _512 / _192    só os balões (ícone médio e grande)
  camia_icone_pequeno.svg / _64 / _32  só balões + estrela, para 16-64 px
  camia_icone_app.svg / _180 / _512    ícone com fundo branco arredondado
  favicon.ico                      ícone da aba (16, 32 e 48 px)
  camia_logo_original.png          o arquivo recebido, sem mudanças
"""

from pathlib import Path

PASTA = Path(__file__).parent / "assets" / "marca"

ICONE_ABA = str(PASTA / "camia_icone_64.png")          # aba do navegador (page_icon)
ICONE = str(PASTA / "camia_icone_192.png")              # barra lateral recolhida
LOGO_HORIZONTAL = str(PASTA / "camia_logo_horizontal.png")  # topo da barra lateral e PDFs
LOGO = str(PASTA / "camia_logo.png")

# Proporção largura/altura da logo horizontal (para encaixar no PDF sem distorcer)
PROPORCAO_HORIZONTAL = 1184 / 300


def mostrar_na_barra_lateral() -> None:
    """Logo no topo da barra lateral; quando a barra recolhe, fica só o ícone."""
    import streamlit as st
    if Path(LOGO_HORIZONTAL).exists():
        st.logo(LOGO_HORIZONTAL, size="large", icon_image=ICONE if Path(ICONE).exists() else None)
        # O "large" do Streamlit tem só 32 px de altura: aumentamos para a logo aparecer.
        st.html("<style>[data-testid='stSidebarHeader']{height:auto;min-height:60px;padding-top:1.2rem}"
                "img[data-testid='stSidebarLogo']{height:46px;max-width:13rem}</style>")
