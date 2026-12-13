"""
CamIA — triagem de urgência odontológica (tela única).

  1. O relato do paciente entra por voz (Whisper, local), digitado ou pelo
     PDF da ficha de anamnese (convertido em texto clínico, sem identificação).
  2. A CamIA sugere a cor de urgência numa caixa destacada, com os sinais
     que pesaram e os casos parecidos já classificados pela professora.
  3. O clínico confirma ou troca a cor e diz quem está confirmando. O caso vai
     para a base local; só a cor do professor/supervisor serve para treinar,
     e só depois da carência (página "Administração").

Rodar:  streamlit run app.py   (app.py é o menu; esta é a página "Triagem")
O fluxo antigo de 12 passos continua em:  streamlit run app_fluxo_completo.py
"""

from __future__ import annotations

import datetime as dt
import json
import tempfile
from pathlib import Path

import streamlit as st

import anamnese_pdf
import base_casos
import campos_rapidos as cr
import classificacao
import confianca
import config
import contrafactual
import direcionamento
import encaminhamento
import exportar_caso
import fila
import hipoteses
import llm_local
import palavras_chave
import servicos
import triagem
import ui
import voice

BASE_DIR = Path(__file__).resolve().parents[1]
AVATAR = str(BASE_DIR / "assets" / "camia_avatar.png")
DEMO = BASE_DIR / "exemplos" / "casos_demo.json"

ui.aplicar_estilo()


def llm_ok() -> bool:
    return servicos.llm_ok()


def chip(cor: str) -> dict:
    return {**classificacao.nivel_por_cor(cor), "rotulo": triagem.ROTULO[cor]}


# ------------------------------------------------------------------ estado
for k, v in {"relato": "", "sugestao": None, "relato_analisado": "", "confirmado": None,
             "cor_escolhida": None, "transcricao": "", "ficha": None, "relato_ficha": "",
             "polido_novas": None, "idade": None, "texto_pdf": None, "caso_registrado": None,
             "demo_caso": None, "confirmado_em": None, "versao_modelo": None,
             "palavras_chave": [], "hipoteses": [], "hip_llm_msg": "", "texto_completo": ""}.items():
    st.session_state.setdefault(k, v)

triador, exemplo = servicos.obter_triador()


@st.cache_data(ttl=30, show_spinner=False)
def voz_faltando() -> list[dict]:
    return voice.faltando()


ui.hero(AVATAR, llm_ok(), config.LLM_MODEL, len(triador.casos), voz_ok=not voz_faltando())
ui.mini_aviso("fila", "<b>Triagem avulsa</b>, para casos fora da fila (ex.: um paciente que o clínico já tem na "
              "mão, um teste, uma aula). No dia a dia, o caminho é <b>Fila → Box → Atendimento</b>: a ficha "
              "com a classificação aparece no box. Daqui dá para mandar o paciente para a fila com <b>Pôr na fila</b>.")
if exemplo:
    ui.mini_aviso("base", "<b>Base de exemplo:</b> usando casos fictícios. Coloque a planilha real de casos em "
                  "<code>dados_triagem/</code> (fica fora do git) e recarregue.")


def aviso_voz(faltam: list[dict]):
    """Aviso compacto (uma linha) com os detalhes num expansor: não empurra a caixa do relato."""
    ui.mini_aviso("mic", "<b>Voz indisponível.</b> Digite o relato.")
    with st.expander("Como ativar a voz"):
        itens = "".join(f"<li><b>{ui.esc(d['item'])}</b>: falta. {ui.esc(d['como_resolver'])}</li>" for d in faltam)
        ui.md(f'<ul style="margin:0 0 6px 18px;padding:0">{itens}</ul>'
              "Atalho: no Terminal, dentro da pasta camia, rode <code>bash instalar_voz.sh</code> e depois "
              "reabra a CamIA. A situação completa está em Administração > Sistema.")


def _outro_paciente(relato_novo: str, relato_antigo: str) -> bool:
    """Relato muito diferente do analisado = outro paciente (não uma correção)."""
    import difflib
    if not relato_antigo:
        return False
    if not relato_novo.strip():
        return True
    a, b = triagem.termos(relato_antigo), triagem.termos(relato_novo)
    return difflib.SequenceMatcher(None, a, b).ratio() < 0.5


def limpar_paciente_anterior():
    """Apaga as perguntas rápidas e a idade que ficaram do paciente anterior.
    Só apaga o que continua igual ao que foi classificado: se o clínico já
    mudou uma resposta (ou digitou a idade) para o paciente novo, ela fica."""
    anteriores = st.session_state.pop("campos_analisados", None)
    if anteriores is not None:
        atuais = campos_atuais()
        novos = cr.CamposRapidos(
            dor=None if atuais.dor == anteriores.dor else atuais.dor,
            inicio="" if atuais.inicio == anteriores.inicio else atuais.inicio,
            tipo_dor=[] if atuais.tipo_dor == anteriores.tipo_dor else atuais.tipo_dor,
            anticoagulante="" if atuais.anticoagulante == anteriores.anticoagulante else atuais.anticoagulante,
            imunossupressao="" if atuais.imunossupressao == anteriores.imunossupressao else atuais.imunossupressao)
        por_campos(novos)
    st.session_state.pop("relato_paciente", None)
    # A idade do paciente anterior (classificada, ou que veio da demonstração
    # ou da ficha) sai; a que o clínico já trocou fica.
    for chave in ("idade_analisada", "idade_auto"):
        ant = st.session_state.pop(chave, None)
        if ant is not None and st.session_state.get("idade") == ant:
            st.session_state.idade = None


def limpar_ao_editar_relato():
    """Relato editado: se virou outro paciente, também limpa as respostas antigas."""
    if _outro_paciente(st.session_state.relato, st.session_state.get("relato_paciente", "")):
        limpar_paciente_anterior()
    limpar_resultado()


def limpar_nova_entrada():
    """Áudio novo: outro paciente."""
    limpar_paciente_anterior()
    limpar_resultado(forcar=True)


def limpar_resultado(forcar: bool = False):
    """Nova entrada (áudio, PDF ou relato editado): apaga a classificação
    anterior inteira (cor, palavras-chave, casos parecidos, passos e ficha),
    para não misturar um paciente com o outro. Só apaga se o relato mudou
    desde a última análise (ou se `forcar`)."""
    if not forcar and st.session_state.relato.strip() == st.session_state.relato_analisado:
        return
    for k, v in {"sugestao": None, "relato_analisado": "", "confirmado": None, "cor_escolhida": None,
                 "palavras_chave": [], "caso_registrado": None, "confirmado_em": None,
                 "texto_triado": "", "hipoteses": [], "hip_llm_msg": "", "texto_completo": ""}.items():
        st.session_state[k] = v
    for k in ("comentario", "nome_ficha", "senha_prof"):
        st.session_state.pop(k, None)


def transcrever(audio):
    voz_faltando.clear()
    if voice.faltando():
        st.session_state["_erro_voz"] = True
        return
    with tempfile.NamedTemporaryFile(delete=False, suffix=".wav") as tmp:
        tmp.write(audio.getvalue())
    try:
        texto = voice.transcrever(tmp.name, idioma="pt")
        st.session_state.transcricao = texto
        atual = st.session_state.relato.strip()
        st.session_state.relato = f"{atual}\n{texto}".strip() if atual else texto
    except (voice.WhisperIndisponivel, voice.ModeloIndisponivel) as e:
        st.session_state["_erro_voz"] = str(e)
    except Exception as e:      # áudio inválido, falha do ffmpeg etc.
        st.session_state["_erro_voz"] = f"Não consegui transcrever este áudio: {e}"


def carregar_pdf():
    """PDF da anamnese -> relato narrativo na caixa + itens Sim/Não da ficha.
    O arquivo é lido só em memória: nada do PDF é gravado em disco."""
    arq = st.session_state.get("pdf_anamnese")
    if arq is None:
        return
    limpar_paciente_anterior()
    limpar_resultado(forcar=True)
    por_campos(None)
    try:
        bruto = anamnese_pdf.texto_do_pdf(arq.getvalue())
        conv = anamnese_pdf.converter(anamnese_pdf.ler_anamnese(bruto))
    except Exception as e:  # PDF corrompido, protegido ou de outro formato
        st.session_state["_erro_pdf"] = f"Não consegui ler o PDF: {e}"
        return
    st.session_state.ficha = conv
    st.session_state.texto_pdf = bruto      # só em memória: serve para reconhecer o PDF repetido
    st.session_state.relato = st.session_state.relato_ficha = conv.relato
    st.session_state.polido_novas = None
    if conv.idade is not None:
        st.session_state.idade = st.session_state.idade_auto = conv.idade
    for aviso in conv.avisos:
        st.session_state["_erro_pdf"] = aviso


def descartar_ficha():
    limpar_paciente_anterior()
    limpar_resultado(forcar=True)
    st.session_state.ficha = None
    st.session_state.texto_pdf = None
    st.session_state.relato_ficha = ""
    st.session_state.polido_novas = None


def polir():
    try:
        texto, novas = anamnese_pdf.polir_com_llm(st.session_state.relato)
    except Exception as e:
        st.session_state["_erro_pdf"] = f"Polimento recusado, mantive o texto da ficha. {e}"
        return
    st.session_state.relato = st.session_state.relato_ficha = texto
    st.session_state.polido_novas = novas
    limpar_resultado()


def voltar_texto_ficha():
    st.session_state.relato = st.session_state.relato_ficha = st.session_state.ficha.relato
    st.session_state.polido_novas = None
    limpar_resultado()


CR = "cr_"     # chaves dos widgets das perguntas rápidas


def campos_atuais() -> cr.CamposRapidos:
    g = st.session_state.get
    dor = g(CR + "dor", "—")
    return cr.CamposRapidos(dor=None if dor in (None, "—") else int(dor), inicio=g(CR + "inicio") or "",
                            tipo_dor=list(g(CR + "tipo") or []), anticoagulante=g(CR + "anticoag") or "",
                            imunossupressao=g(CR + "imuno") or "")


def por_campos(c: cr.CamposRapidos | None):
    """Põe as respostas nos widgets (só dentro de callbacks)."""
    c = c or cr.CamposRapidos()
    st.session_state[CR + "dor"] = "—" if c.dor is None else c.dor
    st.session_state[CR + "inicio"] = c.inicio or None
    st.session_state[CR + "tipo"] = list(c.tipo_dor)
    st.session_state[CR + "anticoag"] = c.anticoagulante or None
    st.session_state[CR + "imuno"] = c.imunossupressao or None


def texto_completo() -> str:
    """Relato + frase das perguntas rápidas (o que foi efetivamente classificado)."""
    return st.session_state.texto_completo or st.session_state.relato_analisado


def entrada_triagem(texto: str) -> dict:
    """O que vai para o triador. Com a ficha em PDF, os itens Sim/Não vêm da
    ficha e, se o relato não foi editado, usa-se o texto no formato dos casos
    de referência (comparação justa com os casos da professora)."""
    conv = st.session_state.ficha
    idade = st.session_state.get("idade")
    if conv is None:
        return {"texto": texto, "idade": idade}
    editado = texto != st.session_state.relato_ficha.strip()
    return {"texto": texto if editado else conv.texto_triagem, "idade": idade,
            "itens": conv.itens, "faixa": triagem.faixa_de_idade(idade)}


@st.cache_data(show_spinner=False)
def casos_demo() -> list[dict]:
    return json.loads(DEMO.read_text(encoding="utf-8"))["casos"] if DEMO.exists() else []


def carregar_demo(caso: dict):
    """Modo demonstração: põe o caso fictício na caixa e já classifica."""
    descartar_ficha()
    por_campos(cr.CamposRapidos.de_dict(caso.get("perguntas_rapidas")))
    st.session_state.relato = caso["relato"]
    st.session_state.idade = st.session_state.idade_auto = caso.get("idade")
    st.session_state.transcricao = ""
    st.session_state.demo_caso = caso
    analisar()


def revisar_hipoteses_llm():
    """LLM local restrito: só escolhe da lista curada e cita trechos do relato."""
    texto = texto_completo()
    regras = hipoteses.por_regras(texto)
    todas, msg = hipoteses.com_llm(texto, regras)
    st.session_state.hipoteses = todas[: max(3, len([h for h in todas if h.pelo_llm]))][:5]
    st.session_state.hip_llm_msg = msg


def destino_atual(s: triagem.Sugestao) -> dict:
    """Destino para a cor confirmada (ou a escolhida, antes de confirmar)."""
    cor = st.session_state.confirmado or st.session_state.cor_escolhida or s.cor
    return direcionamento.para(cor, s.sinais, texto_completo(), itens=s.itens or None,
                               hipoteses=st.session_state.hipoteses)


def nome_professora() -> str:
    try:
        return base_casos.ajuste(base_casos.conectar(), "nome_professora", "") or ""
    except Exception:
        return ""


def analisar():
    texto = st.session_state.relato.strip()
    if not texto:
        st.session_state["_erro"] = "Escreva ou dite o relato do paciente primeiro."
        return
    if st.session_state.demo_caso and texto != st.session_state.demo_caso["relato"].strip():
        st.session_state.demo_caso = None          # relato editado: não é mais o exemplo
    entrada = entrada_triagem(texto)
    campos = campos_atuais()
    st.session_state.texto_triado = entrada["texto"]
    st.session_state.sugestao = triador.sugerir(**entrada, campos=campos)
    st.session_state.relato_analisado = texto
    extra = cr.frase(campos)
    completo = f"{texto}\n{extra}" if extra else texto
    st.session_state.texto_completo = completo
    st.session_state.campos_analisados = campos
    st.session_state.idade_analisada = st.session_state.get("idade")
    st.session_state.relato_paciente = texto       # para reconhecer quando começa outro paciente
    conv = st.session_state.ficha
    st.session_state.palavras_chave = palavras_chave.extrair(
        completo, idade=st.session_state.get("idade") or None,
        sexo=conv.sexo if conv is not None else "", itens=conv.itens if conv is not None else None)
    st.session_state.hipoteses = hipoteses.sugerir(completo)
    st.session_state.hip_llm_msg = ""
    st.session_state.cor_escolhida = st.session_state.sugestao.cor
    st.session_state.confirmado = None
    st.session_state.confirmado_em = None
    st.session_state.caso_registrado = None
    try:
        st.session_state.versao_modelo = base_casos.versao_ativa(base_casos.conectar())
    except Exception:
        st.session_state.versao_modelo = None
    st.session_state.pop("senha_prof", None)      # senha do professor vale para um caso só


def por_na_fila():
    """Põe o paciente classificado aqui na fila (com as travas da fila)."""
    s = st.session_state.sugestao
    if s is None:
        return
    conv = st.session_state.ficha
    texto = texto_completo()
    try:
        t = fila.adicionar(
            s, relato=texto, origem="recepcao" if conv is None else "clinico",
            queixa=conv.queixa if conv is not None else texto,
            detalhes=conv.detalhes if conv is not None else "",
            itens=conv.itens if conv is not None else None, idade=st.session_state.get("idade") or None,
            sexo=conv.sexo if conv is not None else "", texto_triagem=st.session_state.get("texto_triado", ""),
            ref=fila.ref_pdf(st.session_state.texto_pdf) if st.session_state.texto_pdf else fila.ref_texto(texto),
            perguntas_rapidas=cr.linhas(st.session_state.get("campos_analisados")))
    except Exception as e:
        st.session_state["_fila_msg"] = ("erro", f"Não consegui pôr na fila: {e}")
        return
    if t is None:
        st.session_state["_fila_msg"] = ("info", "Este paciente (mesmo PDF) já está na fila.")
    else:
        st.session_state["_fila_msg"] = ("ok", f"Na fila como {t.senha}, cor {triagem.ROTULO[t.cor]}"
                                         + (" (com selo conferir no box)" if t.conferir else "") + ".")


col_relato, col_sug = st.columns([1.12, 1], gap="medium")

# ------------------------------------------------------------- relato
with col_relato, st.container(key="card_relato"):
    ui.titulo_cartao("mic", "Relato do paciente", "Fale, digite ou carregue a ficha em PDF", "01")
    # Entradas lado a lado (voz | PDF + demonstração) para a caixa do relato subir na tela
    faltam = voz_faltando()
    erro_voz = st.session_state.pop("_erro_voz", None)
    c_voz, c_mais = st.columns([1.3, 1], gap="small")
    with c_voz:
        if faltam:
            aviso_voz(faltam)
        else:
            audio = st.audio_input("Gravar a fala do paciente", label_visibility="collapsed",
                                   key="audio_relato", on_change=limpar_nova_entrada) \
                if hasattr(st, "audio_input") else None
            if audio is not None:
                st.button("Transcrever para a caixa de texto", icon=":material/graphic_eq:",
                          on_click=transcrever, args=(audio,), use_container_width=True)
            if isinstance(erro_voz, str):
                st.warning(erro_voz)
    with c_mais:
        with st.popover("PDF da ficha", icon=":material/description:", use_container_width=True):
            st.file_uploader("Impressão de Anamnese (PDF do sistema)", type=["pdf"],
                             key="pdf_anamnese", on_change=carregar_pdf,
                             help="O PDF é lido só em memória e não é salvo. Nome, documentos, "
                                  "datas e prontuário são descartados do texto.")
        demo = st.toggle("Demonstração", key="modo_demo",
                         help="Casos fictícios prontos, um de cada cor, para apresentar sem microfone e sem "
                              "dados reais. Neste modo nada é gravado na base de casos.")
    if demo:
        ui.neutro("Casos <b>fictícios</b>, escritos para a apresentação. Clique em um para carregar e "
                  "classificar. Nada do modo demonstração é gravado na base de casos.",
                  rotulo="Modo demonstração")
        for i, c in enumerate(casos_demo()):
            st.button(f"{i + 1}. {c['titulo']}", key=f"demo_{c['id']}", on_click=carregar_demo, args=(c,),
                      icon=":material/play_arrow:", use_container_width=True)
    conv = st.session_state.ficha
    if conv is not None:
        pos = [k for k, v in conv.itens.items() if v]
        ui.mini_aviso("arquivo", "<b>Ficha em PDF carregada.</b> Itens positivos que vão para a triagem: "
                      + ui.esc(", ".join(pos) if pos else "nenhum") + ".")
        b1, b2, b3 = st.columns(3)
        b1.button("Polir (LLM)", on_click=polir, disabled=not llm_ok(), use_container_width=True,
                  help="Só melhora a redação; números novos são recusados e palavras "
                       "novas são mostradas para conferência.")
        b2.button("Texto da ficha", on_click=voltar_texto_ficha, use_container_width=True)
        b3.button("Descartar ficha", on_click=descartar_ficha, use_container_width=True)
        if st.session_state.polido_novas:
            st.warning("Confira: o LLM usou palavras que não estavam no texto da ficha: "
                       + ", ".join(st.session_state.polido_novas) + ".")
        elif st.session_state.polido_novas == []:
            st.caption("Redação polida pelo LLM local, sem palavras novas de conteúdo.")
    if st.session_state.get("_erro_pdf"):
        st.warning(st.session_state.pop("_erro_pdf"))
    st.text_area("Queixa, há quanto tempo, sinais, remédios, doenças e hábitos",
                 key="relato", height=ui.altura_relato(st.session_state.relato), on_change=limpar_ao_editar_relato,
                 placeholder="Ex.: Dor no dente de baixo há 3 dias, lateja à noite, tomou dipirona "
                             "e não passou. Rosto inchado desde ontem. Hipertensa, toma losartana.")
    with st.expander("Perguntas rápidas (opcional): dor, início, anticoagulante, imunidade", expanded=True,
                     icon=":material/checklist:"):
        q1, q2 = st.columns([1.25, 1])
        q1.select_slider("Dor agora, de 0 a 10", options=["—", *range(11)], key=CR + "dor",
                         on_change=limpar_resultado, kwargs={"forcar": True},
                         help="0 = sem dor · 1 a 4 leve · 5 a 7 moderada · 8 a 10 intensa. "
                              "Deixe em — se não perguntou.")
        q2.selectbox("Começou há", cr.INICIOS, index=None, key=CR + "inicio", placeholder="Não perguntado",
                     on_change=limpar_resultado, kwargs={"forcar": True})
        st.pills("Tipo da dor (pode marcar mais de um)", cr.TIPOS, selection_mode="multi", key=CR + "tipo",
                 on_change=limpar_resultado, kwargs={"forcar": True})
        q3, q4 = st.columns(2)
        q3.segmented_control("Usa anticoagulante?", cr.SIM_NAO, key=CR + "anticoag",
                             on_change=limpar_resultado, kwargs={"forcar": True},
                             help="Ex.: varfarina (Marevan), rivaroxabana (Xarelto), apixabana (Eliquis), "
                                  "clopidogrel. Sem marcar = não perguntado.")
        q4.segmented_control("Imunidade baixa?", cr.SIM_NAO, key=CR + "imuno",
                             on_change=limpar_resultado, kwargs={"forcar": True},
                             help="Quimioterapia, transplante, corticoide por muito tempo, HIV sem controle. "
                                  "Sem marcar = não perguntado.")
        st.caption("Respostas viram uma frase somada ao relato. Dor 8 a 10 não deixa a cor abaixo de Laranja e "
                   "dor 5 a 7 não deixa abaixo de Amarelo (" + cr.selo(nome_professora()) + ").")
    c1, c2 = st.columns([1, 2])
    c1.number_input("Idade (opcional)", min_value=0, max_value=110, step=1, key="idade")
    c2.write("")
    c2.button("Classificar urgência", type="primary", icon=":material/arrow_forward:",
              icon_position="right", use_container_width=True, on_click=analisar)
    if st.session_state.get("_erro"):
        st.error(st.session_state.pop("_erro"))
    if st.session_state.transcricao:
        with st.expander("Transcrição bruta (auditoria)"):
            st.text(st.session_state.transcricao)

# ------------------------------------------------------------- sugestão
s: triagem.Sugestao | None = st.session_state.sugestao
with col_sug, st.container(key="card_urgencia"):
    # O cartão ocupa a altura toda da linha; o conteúdo dentro dele acompanha a rolagem
    with st.container(key="urg_fixo"):
        ui.titulo_cartao("medidor", "Classificação de urgência", "Sugestão para o clínico confirmar", "02")
        if s and st.session_state.relato.strip() != st.session_state.relato_analisado:
            ui.mini_aviso("pulso", "O relato mudou desde a última análise. Clique em <b>Classificar urgência</b> de novo.")
        if not s:
            ui.caixa_sugestao(None)
        else:
            ui.palavras_chave(st.session_state.palavras_chave)
            meta = ""
            if s.escalado_de:
                meta = (f"Subiu de {triagem.ROTULO[s.escalado_de]} para {triagem.ROTULO[s.cor]}: "
                        "na dúvida ou com sinal de alerta, fica a cor mais grave.")
            ui.caixa_sugestao(classificacao.nivel_por_cor(s.cor), s.confianca, meta, niveis=classificacao.NIVEIS)
            if s.alerta_vermelho:
                ui.atencao("Sinal de emergência no relato: chame o supervisor <b>agora</b>. "
                           + "; ".join(ui.esc(x["descricao"]) for x in s.sinais if x["nivel"] == "vermelho") + ".",
                           rotulo="Emergência")
            ui.caixa_confianca(s.confianca_detalhe, confianca.selo(nome_professora()))
            ui.md(f'<p style="margin-top:14px"><b>Por quê.</b> {ui.esc(s.justificativa)}</p>')
            ui.caixa_contrafactual(contrafactual.calcular(s, texto_completo(), st.session_state.get("campos_analisados")),
                                   classificacao.NIVEIS, cr.selo(nome_professora()))
            ui.caixa_destino(destino_atual(s), direcionamento.selo(nome_professora()))
            st.button("Pôr na fila", icon=":material/playlist_add:", on_click=por_na_fila, key="por_na_fila",
                      use_container_width=True,
                      help="Manda este paciente para a Fila (tela inicial). A fila ordena pela cor e pelo tempo "
                           "de espera; o atendente do box confere a cor.")
            fm = st.session_state.pop("_fila_msg", None)
            if fm:
                {"ok": st.success, "info": st.info, "erro": st.error}[fm[0]](fm[1])
            dc = st.session_state.demo_caso
            if demo and dc:
                certo = dc["cor_pensada"] == s.cor
                st.caption(f"Exemplo fictício pensado como **{triagem.ROTULO[dc['cor_pensada']]}**. "
                           + ("A CamIA chegou à mesma cor." if certo else
                              "A CamIA sugeriu outra cor: bom momento para discutir a decisão do clínico."))
            ui.md(f'<div class="cm-fonte"><b>Método:</b> {ui.esc(s.metodo)} · '
                  f'<b>Sinais:</b> {ui.esc(triagem.FONTE_SINAIS[:90])}…</div>')

if s:
    texto_an = st.session_state.relato_analisado
    # Palavras do classificador só quando ele decidiu a cor (se uma regra ou
    # a "dúvida → mais grave" subiu a cor, o motivo são os sinais, não as palavras)
    palavras = [] if s.cor_modelo != s.cor else triador.palavras_que_pesaram(
        st.session_state.get("texto_triado") or texto_an, s.cor)
    trechos = triagem.trechos_que_pesaram(texto_an, palavras)
    # Duas colunas independentes (cartões empilhados em cada uma), sem linhas rígidas:
    # o grifo longo à esquerda não deixa buraco embaixo dos casos parecidos à direita.
    esq, dir_ = st.columns([1.12, 1], gap="medium")
    with esq, st.container(key="card_grifo"):
        ui.titulo_cartao("marca_texto", "O que pesou no relato", "Passe o mouse sobre o grifo para ver o motivo")
        if trechos:
            ui.relato_grifado(texto_an, trechos)
        else:
            st.caption("Nenhum trecho do relato pesou de forma especial nesta sugestão.")
    with dir_, st.container(key="card_casos"):
        ui.titulo_cartao("lupa", "Casos parecidos", "E a cor que cada um recebeu")
        if s.similares:
            for v in s.similares:
                ui.caso_parecido(chip(v["cor"]), v["resumo"], v["sim"])
        else:
            st.caption("Nenhum caso parecido na base de referência.")
    with dir_, st.container(key="card_hipoteses"):
        ui.titulo_cartao("lupa", "Hipóteses diagnósticas", "Possíveis condições, com o que no relato apoia cada uma")
        hs = st.session_state.hipoteses
        aviso = (hipoteses.dados()["aviso"] + " " + hipoteses.selo(nome_professora()) + ".")
        if hs:
            ui.lista_hipoteses(hs, aviso)
        else:
            ui.lista_hipoteses([], aviso)
            st.caption("O relato não tem sinais suficientes para nenhuma hipótese da lista. "
                       "Pergunte: onde dói, desde quando, se dói sozinho ou só com frio/quente/mastigar, "
                       "se tem inchaço, pus ou febre.")
        if llm_ok():
            st.button("Revisar com a IA local", icon=":material/psychology:", on_click=revisar_hipoteses_llm,
                      help="A IA local só pode escolher hipóteses da lista curada e precisa citar trechos do "
                           "relato. O que não cumprir isso é descartado.")
        if st.session_state.hip_llm_msg:
            st.caption(st.session_state.hip_llm_msg)

    with esq, st.container(key="card_decisao"):
        ui.titulo_cartao("decisao", "Decisão do clínico", "Confirme a sugestão ou troque a cor", "03")
        escolhida = st.session_state.cor_escolhida
        ui.css_seletor_classificacao(classificacao.NIVEIS, classificacao.nivel_por_cor(escolhida)["codigo"])
        for n in classificacao.NIVEIS:
            with st.container(key=f"tri_{n['codigo']}"):
                rotulo = f"{triagem.ROTULO[n['cor']]} · {n['rotulo']}"
                if n["cor"] == s.cor:
                    rotulo += "  (sugestão)"
                if st.button(rotulo, key=f"b_{n['codigo']}", use_container_width=True):
                    st.session_state.cor_escolhida = n["cor"]
                    st.rerun()
        comentario = st.text_input("Comentário (opcional, sem nome do paciente)", key="comentario",
                                   placeholder="Ex.: troquei porque há trismo importante")
        quem = st.radio("Quem está confirmando esta cor?", ["Estagiário(a)", "Professor(a)/supervisor(a)"],
                        horizontal=True, key="quem_confirma",
                        help="Só a cor confirmada pelo professor/supervisor é usada para treinar a "
                             "CamIA. A do estagiário fica registrada e aparece para o professor "
                             "confirmar depois, na Administração.")
        papel = "professor" if quem.startswith("Prof") else "estagiario"
        senha_ok = True
        if papel == "professor" and not st.session_state.confirmado and not demo:
            con_b = base_casos.conectar()
            if not base_casos.senha_definida(con_b):
                st.warning("Para confirmar como professor, primeiro crie a senha na Administração (barra lateral).")
                senha_ok = False
            else:
                senha = st.text_input("Senha do professor/supervisor (a mesma da Administração)",
                                      type="password", key="senha_prof")
                senha_ok = bool(senha) and base_casos.conferir_senha(con_b, senha)
                if senha and not senha_ok:
                    st.error("Senha incorreta.")
        if papel == "estagiario" and s.confianca == "baixa" and not st.session_state.confirmado:
            ui.mini_aviso("pessoas", "<b>Confiança baixa:</b> chame o professor antes de confirmar esta cor.")
        rot = "Confirmar sugestão" if escolhida == s.cor else f"Registrar como {triagem.ROTULO[escolhida]}"
        if st.button(rot, type="primary", icon=":material/check:",
                     disabled=bool(st.session_state.confirmado) or not senha_ok):
            conv = st.session_state.ficha
            if demo:
                cod = ""                      # demonstração: nada vai para a base
            elif conv is not None:
                extra = cr.frase(st.session_state.get("campos_analisados"))
                cod = triagem.registrar_confirmacao(conv.queixa, s, escolhida, comentario,
                                                    idade=st.session_state.get("idade"), sexo=conv.sexo,
                                                    itens=conv.itens,
                                                    detalhes=(f"{conv.detalhes}\n{extra}".strip() if extra
                                                              else conv.detalhes), papel=papel,
                                                    texto_pdf=st.session_state.texto_pdf)
            else:
                cod = triagem.registrar_confirmacao(texto_completo(), s, escolhida,
                                                    comentario, idade=st.session_state.get("idade") or None,
                                                    papel=papel)
            st.session_state.confirmado = escolhida
            st.session_state.confirmado_em = dt.datetime.now()
            st.session_state.caso_registrado = (cod, papel)
            st.session_state.pop("senha_prof", None)
            st.rerun()
        if st.session_state.confirmado:
            cod, papel_reg = st.session_state.caso_registrado or ("", "")
            if demo or not cod:
                st.success(f"Demonstração: cor {triagem.ROTULO[st.session_state.confirmado]} confirmada. "
                           "Nada foi gravado na base de casos.")
            elif papel_reg == "professor":
                st.success(f"Caso {cod} registrado como {triagem.ROTULO[st.session_state.confirmado]} "
                           f"pelo professor. Entra no treino no próximo retreino, depois de "
                           f"{base_casos.carencia_dias()} dias do atendimento.")
            else:
                st.success(f"Caso {cod} registrado como {triagem.ROTULO[st.session_state.confirmado]}. "
                           "Para servir de treino, o professor precisa confirmar a cor na "
                           "Administração (barra lateral), aba Cor do professor.")
            if st.button("Abrir atendimento", icon=":material/stethoscope:", type="primary",
                         help="Registrar informações clínicas, procedimentos, complicação e retorno"):
                conv = st.session_state.ficha
                st.session_state.atendimento_origem = {
                    "chave": f"{cod}|{st.session_state.confirmado_em}", "caso_codigo": cod,
                    "cor": st.session_state.confirmado, "demo": bool(demo), "papel": papel_reg,
                    "idade": st.session_state.get("idade") or None, "sexo": conv.sexo if conv else "",
                    "relato": texto_completo(),
                    "perguntas_rapidas": cr.linhas(st.session_state.get("campos_analisados")),
                    "chegada": (st.session_state.confirmado_em or dt.datetime.now()).isoformat(timespec="minutes"),
                    "palavras_chave": [x["rotulo"] for x in st.session_state.palavras_chave],
                    "destino": destino_atual(s)["rotulo"],
                    "hipoteses": [h.nome for h in st.session_state.hipoteses]}
                st.switch_page("telas/atendimento.py")

    with dir_:
        with st.container(key="card_passos"):
            cor_passos = st.session_state.confirmado or escolhida
            ui.titulo_cartao("rota", "Próximos passos", f"Para a cor {triagem.ROTULO[cor_passos]}", "04")
            nome_prof = nome_professora()
            ui.caixa_encaminhamento(classificacao.nivel_por_cor(cor_passos), encaminhamento.para_cor(cor_passos),
                                    encaminhamento.selo(nome_prof))

        if st.session_state.confirmado:
            with st.container(key="card_exportar"):
                ui.titulo_cartao("baixar", "Ficha do caso", "Para o aluno levar, sem identificação", "05")
                cod, papel_reg = st.session_state.caso_registrado or ("", "")
                nome_conf = st.text_input("Seu nome na ficha (opcional)", key="nome_ficha",
                                          placeholder="Nome de quem confirmou a cor (não o do paciente)",
                                          help="Aparece só na ficha baixada. Não é gravado na base de casos.")
                caso_exp = exportar_caso.CasoExportado(
                    cor_final=st.session_state.confirmado, papel=papel_reg, relato=texto_completo(),
                    quando=st.session_state.confirmado_em or dt.datetime.now(), codigo=cod,
                    cor_sugerida=s.cor, confianca=s.confianca, metodo=s.metodo,
                    comentario=st.session_state.get("comentario", ""),
                    idade=st.session_state.get("idade") or None,
                    sinais=[x["descricao"] for x in s.sinais], versao_modelo=st.session_state.versao_modelo,
                    nome_professora=nome_prof, demo=bool(demo),
                    palavras_chave=[x["rotulo"] for x in st.session_state.palavras_chave],
                    justificativa=s.justificativa, nome_confirmou=nome_conf,
                    destino=destino_atual(s), hipoteses=[h.como_dict() for h in st.session_state.hipoteses])
                e1, e2 = st.columns(2)
                e1.download_button("Baixar ficha (PDF)", exportar_caso.pdf(caso_exp), icon=":material/picture_as_pdf:",
                                   file_name=exportar_caso.nome_arquivo(caso_exp, "pdf"), mime="application/pdf",
                                   type="primary", use_container_width=True)
                txt = exportar_caso.texto(caso_exp)
                e2.download_button("Baixar texto", txt.encode("utf-8"), icon=":material/description:",
                                   file_name=exportar_caso.nome_arquivo(caso_exp, "txt"), mime="text/plain",
                                   use_container_width=True)
                with st.expander("Ver o texto da ficha (para copiar e colar)"):
                    st.code(txt, language=None)
                st.caption("A ficha traz palavras-chave, cor, tempo máximo, quem confirmou, o porquê, o relato "
                           "desidentificado e os próximos passos. Nomes, datas, telefones, endereços e números "
                           "longos do relato são mascarados; casos de outros pacientes não entram. Confira antes "
                           "de imprimir.")


ui.rodape('O fluxo completo de 12 passos continua disponível em <code>streamlit run app_fluxo_completo.py</code>. '
          'Tudo roda neste computador: o relato não sai do Mac.')
