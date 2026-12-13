"""
A "ficha de triagem" de um paciente da fila: a mesma leitura que a página
Triagem mostra (cor, confiança, por quê, o que mudaria a cor, destino, o que
pesou no relato, casos parecidos, hipóteses e próximos passos), montada a
partir do que a CamIA calculou quando o paciente entrou na fila.

Usada pela página Box. Só desenha: quem decide (confirmar, reclassificar,
abrir o atendimento) é a página.
"""

from __future__ import annotations

import base_casos
import campos_rapidos
import classificacao
import confianca
import contrafactual
import direcionamento
import encaminhamento
import hipoteses
import palavras_chave
import triagem
import ui


def nome_professora() -> str:
    try:
        return base_casos.ajuste(base_casos.conectar(), "nome_professora", "") or ""
    except Exception:
        return ""


def sugestao_do_ticket(t, triador) -> triagem.Sugestao:
    """A sugestão guardada quando o paciente entrou na fila. Tickets antigos
    (sem ela) são recalculados sem a IA local."""
    d = t.dados.get("sugestao")
    if d:
        campos = {k: v for k, v in d.items() if k in triagem.Sugestao.__dataclass_fields__}
        return triagem.Sugestao(**campos)
    e = t.dados
    return triador.sugerir(e.get("texto_triagem") or e.get("relato", ""), idade=e.get("idade"),
                           itens=e.get("itens") or None, llm=False)


def _chip(cor: str) -> dict:
    return {**classificacao.nivel_por_cor(cor), "rotulo": triagem.ROTULO[cor]}


class Ficha:
    """Tudo o que a tela precisa, calculado uma vez."""

    def __init__(self, t, triador):
        self.t = t
        self.s = sugestao_do_ticket(t, triador)
        self.texto = t.relato()
        if t.dados.get("perguntas_rapidas"):
            self.texto_completo = self.texto + "\nPerguntas rápidas: " + "; ".join(t.dados["perguntas_rapidas"]) + "."
        else:
            self.texto_completo = self.texto
        self.idade = t.dados.get("idade")
        self.itens = t.dados.get("itens") or None
        self.hipoteses = hipoteses.sugerir(self.texto_completo)
        self.chaves = palavras_chave.extrair(self.texto_completo, idade=self.idade or None,
                                             sexo=t.dados.get("sexo", ""), itens=self.itens)
        palavras = [] if self.s.cor_modelo != self.s.cor else triador.palavras_que_pesaram(
            t.dados.get("texto_triagem") or self.texto, self.s.cor)
        self.trechos = triagem.trechos_que_pesaram(self.texto, palavras)
        self.prof = nome_professora()

    def destino(self) -> dict:
        return direcionamento.para(self.t.cor, self.s.sinais, self.texto_completo, itens=self.s.itens or None,
                                   hipoteses=self.hipoteses)

    # ------------------------------------------------------------ cartões
    def cartao_classificacao(self, alvo_key: str = "box_urg"):
        import streamlit as st
        t, s = self.t, self.s
        with st.container(key=alvo_key):
            ui.titulo_cartao("medidor", "Classificação de urgência",
                             "Cor com que o paciente entrou na fila" if t.cor == t.cor_ia
                             else "Cor mudada no box", "02")
            ui.palavras_chave(self.chaves)
            meta = ""
            if t.cor != t.cor_ia:
                meta = f"A CamIA deu {triagem.ROTULO[t.cor_ia]}; o box mudou para {triagem.ROTULO[t.cor]}."
            elif t.dados.get("travas"):
                meta = " ".join(t.dados["travas"])
            ui.caixa_sugestao(classificacao.nivel_por_cor(t.cor), s.confianca, meta, niveis=classificacao.NIVEIS)
            if s.alerta_vermelho:
                ui.atencao("Sinal de emergência no relato: chame o supervisor <b>agora</b>. "
                           + "; ".join(ui.esc(x["descricao"]) for x in s.sinais if x["nivel"] == "vermelho") + ".",
                           rotulo="Emergência")
            if t.conferir:
                ui.mini_aviso("lupa", "<b>Conferir no box:</b> a CamIA não teve certeza ou viu um sinal de "
                              "alerta. Examine e confirme ou reclassifique.")
            ui.caixa_confianca(s.confianca_detalhe, confianca.selo(self.prof))
            ui.md(f'<p style="margin-top:14px"><b>Por quê.</b> {ui.esc(s.justificativa)}</p>')
            ui.caixa_contrafactual(contrafactual.calcular(s, self.texto_completo), classificacao.NIVEIS,
                                   campos_rapidos.selo(self.prof))
            ui.caixa_destino(self.destino(), direcionamento.selo(self.prof))
            ui.md(f'<div class="cm-fonte"><b>Método:</b> {ui.esc(s.metodo)}</div>')

    def cartao_relato(self):
        import streamlit as st
        with st.container(key="card_box_relato"):
            ui.titulo_cartao("marca_texto", "Relato do paciente", "Grifado: o que pesou na cor "
                             "(passe o mouse sobre o grifo)", "01")
            if self.trechos:
                ui.relato_grifado(self.texto, self.trechos)
            else:
                ui.md(f'<div class="cm-grifo">{ui.esc(self.texto).replace(chr(10), "<br>")}</div>')
            if self.t.dados.get("perguntas_rapidas"):
                st.caption("Perguntas rápidas: " + " · ".join(self.t.dados["perguntas_rapidas"]))

    def cartao_casos(self):
        import streamlit as st
        with st.container(key="card_box_casos"):
            ui.titulo_cartao("lupa", "Casos parecidos", "E a cor que cada um recebeu")
            if self.s.similares:
                for v in self.s.similares:
                    ui.caso_parecido(_chip(v["cor"]), v["resumo"], v["sim"])
            else:
                st.caption("Nenhum caso parecido na base de referência.")

    def cartao_hipoteses(self):
        import streamlit as st
        with st.container(key="card_box_hipoteses"):
            ui.titulo_cartao("lupa", "Hipóteses diagnósticas", "Para conferir no exame")
            ui.lista_hipoteses(self.hipoteses, hipoteses.dados()["aviso"] + " " + hipoteses.selo(self.prof) + ".")
            if not self.hipoteses:
                st.caption("O relato não tem sinais suficientes para nenhuma hipótese da lista.")

    def cartao_passos(self):
        import streamlit as st
        with st.container(key="card_box_passos"):
            cor = self.t.cor
            ui.titulo_cartao("rota", "Próximos passos", f"Para a cor {triagem.ROTULO[cor]}")
            ui.caixa_encaminhamento(classificacao.nivel_por_cor(cor), encaminhamento.para_cor(cor),
                                    encaminhamento.selo(self.prof))
