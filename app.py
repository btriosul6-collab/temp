import streamlit as st
import html
import pandas as pd
import altair as alt
from urllib.error import HTTPError
from urllib.parse import quote

# =========================================================
# CONFIG
# =========================================================
st.set_page_config(
    page_title="SCADA | Temperaturas",
    page_icon="◉",
    layout="wide",
    initial_sidebar_state="collapsed",
)

USERNAME = "admin"
PASSWORD = "admin"

SHEET_ID = "1si78r9HgpgbFTUNbeaxZI9lZBozciHYyTl99U5QpOrs"

# Aba a ler: nome (ex.: "Leituras") ou gid numérico (ex.: "123456789").
WORKSHEET = "Leituras"

# Aba do CLP 2 / chiller (gravada pelo Apps Script):
# timestamp, clp2_online, b1rodando, b1falha, b2rodando, b2falha, Capacidadetotal, TempEntrada, TempSaida,
# EstadoChiller, CorrenteTotalChiller (as duas últimas são opcionais: aparecem quando o Node-RED passa a enviá-las)
WORKSHEET_CHILLER = "Bombas"
UNID_CAP = "%"                        # unidade da Capacidade Total
CAP_MIN, CAP_MAX = 0.0, 100.0         # capacidade fora desta faixa não é plotada (leitura inválida)
COR_CAP = "#00d4ff"                   # série única: cor de destaque do painel
AGUA_MIN, AGUA_MAX = -10.0, 100.0     # temperatura de água fora desta faixa => falha de leitura (ERR)

TZ = "America/Sao_Paulo"
STALE_MIN = 5

# Sensor -> posição física na planilha (coluna C..L = T01..T10; offset 0..9 a partir de C).
# A planilha/Node-RED NÃO mudam: só a ordem de exibição (dashboard e gráfico) é definida em SENSORES.
POS_PLANILHA = {
    "Hall":               0,   # C
    "Sala Mind":          1,   # D
    "Indoor Cycle":       2,   # E
    "Sala 2":             3,   # F
    "Musculação 1":       4,   # G
    "Musculação 2":       5,   # H
    "Retorno Musculação": 6,   # I
    "Sala 1":             7,   # J
    "Running":            8,   # K (antes Flag 1)
    "Lutas":              9,   # L (antes Flag 2)
}
# Ordem de exibição (2 linhas x 5)
SENSORES = [
    "Hall", "Sala Mind", "Indoor Cycle", "Sala 1", "Sala 2",
    "Musculação 1", "Musculação 2", "Retorno Musculação", "Running", "Lutas",
]
COL_INI = 2                  # C
COL_FIM = COL_INI + len(SENSORES)

# Gráfico histórico (paleta categórica validada p/ fundo escuro). A cor segue o SENSOR (não a posição na tela):
# 8 matizes + traço (Running e Lutas repetem azul/laranja, tracejadas) => codificação composta, sem inventar matiz
_ESTILO = {
    "Hall":               ("#3987e5", [1, 0]),
    "Sala Mind":          ("#d95926", [1, 0]),
    "Indoor Cycle":       ("#199e70", [1, 0]),
    "Sala 2":             ("#c98500", [1, 0]),
    "Musculação 1":       ("#d55181", [1, 0]),
    "Musculação 2":       ("#008300", [1, 0]),
    "Retorno Musculação": ("#9085e9", [1, 0]),
    "Sala 1":             ("#e66767", [1, 0]),
    "Running":            ("#3987e5", [7, 4]),
    "Lutas":              ("#d95926", [7, 4]),
}
CORES_SENSORES  = [_ESTILO[n][0] for n in SENSORES]
TRACOS_SENSORES = [_ESTILO[n][1] for n in SENSORES]
JANELAS = {"1 h": 1, "6 h": 6, "24 h": 24}
JANELA_PADRAO = "6 h"

# Escala do gauge e limites de alarme
G_MIN, G_MAX = 10.0, 40.0
LIM_BAIXO, LIM_ALTO = 10.0, 40.0   # fora disso => alarme (vermelho)
# Leituras fora desta faixa são tratadas como FALHA DE SENSOR (ex.: 127,9 = entrada saturada/sem sensor; 0 = sem dado)
V_MIN_VALIDO, V_MAX_VALIDO = 1.0, 100.0

# =========================================================
# CSS
# =========================================================
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=JetBrains+Mono:wght@400;500;700&display=swap');

.stApp {
    background: radial-gradient(ellipse at top, #0f1419 0%, #0a0e1a 60%, #060912 100%);
    color: #e0e6ed;
    font-family: 'Inter', sans-serif;
}
[data-testid="stHeader"] { background: transparent; height: 0; }
#MainMenu, footer { visibility: hidden; }
[data-testid="stToolbar"]    { visibility: hidden !important; }
[data-testid="stDecoration"] { visibility: hidden !important; }
[data-testid="stStatusWidget"] { visibility: hidden !important; }
.block-container { padding: 1rem 1.5rem 2rem 1.5rem; max-width: 100%; }

h1, h2, h3 {
    font-family: 'Inter', sans-serif !important;
    color: #ffffff !important;
    letter-spacing: 2px !important;
    text-transform: uppercase !important;
}
h3 { font-size: 1.1rem !important; font-weight: 700 !important; }
p, .stMarkdown p { color: #e0e6ed !important; font-family: 'Inter', sans-serif; }

.stCaption, [data-testid="stCaptionContainer"] p {
    color: #6c7a89 !important;
    font-family: 'JetBrains Mono', monospace !important;
    font-size: 0.72rem !important;
    letter-spacing: 1px !important;
    text-transform: uppercase !important;
}

hr { border-color: #2a3142 !important; margin: 10px 0 !important; }

.stButton > button {
    background: linear-gradient(135deg, #00d4ff 0%, #0099cc 100%) !important;
    color: #0a0e1a !important; border: none !important;
    font-weight: 700 !important; text-transform: uppercase !important;
    letter-spacing: 1.5px !important; font-size: 0.78rem !important;
    border-radius: 2px !important; transition: all 0.2s !important;
}
.stButton > button:hover {
    background: linear-gradient(135deg, #00ffff 0%, #00d4ff 100%) !important;
    box-shadow: 0 0 16px rgba(0,212,255,0.45) !important;
}

.stTextInput input, .stPasswordInput input {
    background: #0a0e1a !important; border: 1px solid #2a3142 !important;
    color: #e0e6ed !important; font-family: 'JetBrains Mono', monospace !important;
    border-radius: 2px !important;
}
.stTextInput input:focus, .stPasswordInput input:focus {
    border-color: #00d4ff !important; box-shadow: 0 0 0 1px #00d4ff !important;
}
.stTextInput label, .stPasswordInput label {
    color: #6c7a89 !important; font-family: 'JetBrains Mono', monospace !important;
    font-size: 0.7rem !important; text-transform: uppercase !important;
    letter-spacing: 1.5px !important;
}

/* ── CARDS ─────────────────────────────────────────── */
.bomba-card {
    background: linear-gradient(135deg, #131722, #1a1f2e);
    border: 1px solid #2a3142;
    border-top: 3px solid #00d4ff;
    border-radius: 4px;
    padding: 14px 16px 10px 16px;
    margin-bottom: 12px;
}
.bomba-card.alarme { border-top-color: #ff3860; }
.bomba-card.nd     { border-top-color: #3a4256; }
.bomba-card.falha  { border-top-color: #ffaa00; }
.bomba-title {
    font-family: 'JetBrains Mono', monospace;
    font-size: 0.78rem;
    font-weight: 700;
    color: #e0e6ed;
    text-transform: uppercase;
    letter-spacing: 2px;
    margin-bottom: 4px;
}
.bomba-row {
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 5px 0;
    border-top: 1px solid #1a1f2e;
    font-family: 'JetBrains Mono', monospace;
    font-size: 0.72rem;
    letter-spacing: 1px;
}
.bomba-label { color: #6c7a89; text-transform: uppercase; }

/* ── GAUGE ─────────────────────────────────────────── */
.tp-gauge { width: 100%; display: block; }
.tp-trk, .tp-fill { fill: none; stroke-width: 14; }
.tp-trk  { stroke: #2a3142; }
.tp-fill { stroke: #06ffa5; }
.tp-gv  { font-family: 'JetBrains Mono', monospace; font-size: 30px; font-weight: 700; fill: #e0e6ed; }
.tp-gu  { font-family: 'JetBrains Mono', monospace; font-size: 11px; fill: #6c7a89; }
.tp-lim { font-family: 'JetBrains Mono', monospace; font-size: 9px;  fill: #6c7a89; }
.bomba-card.alarme .tp-fill { stroke: #ff3860; }
.bomba-card.alarme .tp-gv   { fill: #ff3860; }
.bomba-card.nd .tp-gv       { fill: #6c7a89; }
.bomba-card.falha .tp-gv    { fill: #ffaa00; }

/* ── BADGES ─────────────────────────────────────────── */
.badge {
    font-family: 'JetBrains Mono', monospace;
    font-size: 0.68rem;
    font-weight: 700;
    padding: 2px 8px;
    border-radius: 2px;
    text-transform: uppercase;
    letter-spacing: 1px;
}
.badge-ok     { background: rgba(6,255,165,0.15);   color: #06ffa5; border: 1px solid #06ffa5; }
.badge-alto   { background: rgba(255,56,96,0.15);   color: #ff3860; border: 1px solid #ff3860; }
.badge-baixo  { background: rgba(0,212,255,0.12);   color: #00d4ff; border: 1px solid #00d4ff; }
.badge-falha  { background: rgba(255,170,0,0.15);   color: #ffaa00; border: 1px solid #ffaa00; }
.badge-nd     { background: rgba(108,122,137,0.12); color: #6c7a89; border: 1px solid #3a4256; }

/* ── GRUPO HEADER ───────────────────────────────── */
.grupo-header {
    font-family: 'JetBrains Mono', monospace;
    font-size: 0.82rem;
    font-weight: 700;
    color: #00d4ff;
    text-transform: uppercase;
    letter-spacing: 3px;
    border-left: 3px solid #00d4ff;
    padding-left: 10px;
    margin-bottom: 16px;
    display: flex;
    align-items: center;
    gap: 10px;
}
.temp-badge {
    font-family: 'JetBrains Mono', monospace;
    font-size: 0.72rem;
    font-weight: 700;
    color: #ffaa00;
    background: rgba(255,170,0,0.1);
    border: 1px solid #ffaa00;
    border-radius: 4px;
    padding: 2px 8px;
    display: inline-block;
    letter-spacing: 2px;
}

/* ── ABAS ───────────────────────────────────────── */
.stTabs [data-baseweb="tab-list"] { gap: 6px; }
.stTabs [data-baseweb="tab"] {
    color: #6c7a89 !important; font-family: 'JetBrains Mono', monospace !important;
    font-size: 0.78rem !important; font-weight: 700 !important;
    letter-spacing: 2px !important; text-transform: uppercase !important;
}
.stTabs [aria-selected="true"] { color: #00d4ff !important; }
.stTabs [data-baseweb="tab-highlight"] { background-color: #00d4ff !important; }
.stTabs [data-baseweb="tab-border"] { background-color: #2a3142 !important; }

/* ── SELETOR DE JANELA ──────────────────────────── */
[data-testid="stRadio"] label, [data-testid="stRadio"] label p, [data-testid="stRadio"] label div {
    color: #e0e6ed !important; font-family: 'JetBrains Mono', monospace !important;
    font-size: 0.74rem !important; letter-spacing: 1px !important; text-transform: uppercase !important;
}

/* ── KPI (chiller) ──────────────────────────────── */
.kpi-val {
    font-family: 'JetBrains Mono', monospace; font-size: 2.6rem; font-weight: 700;
    color: #e0e6ed; line-height: 1.3; padding: 6px 0 10px 0; font-variant-numeric: tabular-nums;
}
.kpi-unit { font-size: 0.95rem; font-weight: 400; color: #6c7a89; }
.bomba-card.nd .kpi-val     { color: #6c7a89; }
.bomba-card.falha .kpi-val  { color: #ffaa00; }

/* ── BADGES DE BOMBA ────────────────────────────── */
.badge-rodando  { background: rgba(6,255,165,0.15);   color: #06ffa5; border: 1px solid #06ffa5; }
.badge-parada   { background: rgba(108,122,137,0.12); color: #6c7a89; border: 1px solid #3a4256; }
.badge-bfalha   { background: rgba(255,56,96,0.15);   color: #ff3860; border: 1px solid #ff3860; }
.badge-semfalha { background: rgba(6,255,165,0.10);   color: #06ffa5; border: 1px solid rgba(6,255,165,0.3); }

/* ── ESTADO DO CHILLER ──────────────────────────── */
.bomba-card.estado       { min-height: 118px; }
.bomba-card.est-ok       { border-top-color: #06ffa5; }
.bomba-card.est-pronto   { border-top-color: #00d4ff; }
.bomba-card.est-neutro   { border-top-color: #6c7a89; }
.bomba-card.est-atencao  { border-top-color: #ffaa00; }
.bomba-card.est-falha    { border-top-color: #ff3860; }
.estado-val {
    font-family: 'JetBrains Mono', monospace; font-size: 1.2rem; font-weight: 700;
    line-height: 1.35; padding: 14px 0 12px 0; color: #e0e6ed;
}
.est-ok .estado-val      { color: #06ffa5; }
.est-pronto .estado-val  { color: #00d4ff; }
.est-neutro .estado-val  { color: #c3c9d1; }
.est-atencao .estado-val { color: #ffaa00; }
.est-falha .estado-val   { color: #ff3860; }
.bomba-card.nd .estado-val { color: #6c7a89; }

/* ── TOOLTIP DOS GRÁFICOS (caixa que aparece ao passar o mouse) ── */
#vg-tooltip-element,
#vg-tooltip-element table,
#vg-tooltip-element td,
#vg-tooltip-element td.key,
#vg-tooltip-element td.value,
#vg-tooltip-element h2 { font-weight: 700 !important; }
/* tamanho 2x do padrão (fonte 12px -> 24px; caixa 176x60 -> ~352x120) */
#vg-tooltip-element {
    font-size: 24px !important;
    padding: 12px 24px !important;
    max-width: 640px !important;
    border-radius: 6px !important;
}
#vg-tooltip-element td, #vg-tooltip-element td.key, #vg-tooltip-element td.value {
    font-size: 24px !important;
    padding: 4px 8px 4px 2px !important;
}

/* ── STATUS GERAL ───────────────────────────────── */
.status-online  { color: #06ffa5; font-weight: 700; }
.status-offline { color: #ff3860; font-weight: 700; }
.status-stale   { color: #ffaa00; font-weight: 700; }
</style>
""", unsafe_allow_html=True)

# =========================================================
# SESSION
# =========================================================
if "logged_in" not in st.session_state:
    st.session_state.logged_in = False


# =========================================================
# LOGIN
# =========================================================
def login():
    _, col, _ = st.columns([1, 1.2, 1])
    with col:
        st.image("logo.png", width=160)
        st.markdown("### ◉ BODYTECH")
        st.caption("Sistema de Supervisão · Temperaturas")
        st.divider()
        with st.form("login_form"):
            username  = st.text_input("Usuário")
            password  = st.text_input("Senha", type="password")
            submitted = st.form_submit_button("Autenticar", use_container_width=True)
            if submitted:
                if username == USERNAME and password == PASSWORD:
                    st.session_state.logged_in = True
                    st.rerun()
                else:
                    st.error("Credenciais inválidas.")


def logout():
    st.session_state.logged_in = False
    st.rerun()


if not st.session_state.logged_in:
    login()
    st.stop()

# =========================================================
# LEITURA (CSV público via gviz — não depende de credenciais)
# =========================================================
def url_planilha(aba=None) -> str:
    base = f"https://docs.google.com/spreadsheets/d/{SHEET_ID}/gviz/tq?tqx=out:csv"
    ws = str(WORKSHEET if aba is None else aba).strip()
    return f"{base}&gid={ws}" if ws.isdigit() else f"{base}&sheet={quote(ws)}"


@st.cache_data(ttl=20, show_spinner=False)
def ler_planilha(url: str) -> pd.DataFrame:
    # dtype=str: preserva "23,5" (vírgula decimal da planilha pt-BR); a conversão é feita em para_float()
    return pd.read_csv(url, dtype=str, keep_default_na=False, na_values=[""])


# =========================================================
# PARSE
# =========================================================
def _parse_dt(s: pd.Series) -> pd.Series:
    """Texto ISO/BR ou epoch (s/ms) -> datetime naive no fuso de São Paulo."""
    s = s.astype(str).str.strip()
    num = pd.to_numeric(s, errors="coerce")
    if num.notna().mean() > 0.9:
        unit = "ms" if num.median() > 1e11 else "s"
        dt = pd.to_datetime(num, unit=unit, utc=True, errors="coerce")
        return dt.dt.tz_convert(TZ).dt.tz_localize(None)
    # ISO (AAAA-MM-DD ...) primeiro, SEM dayfirst: com dayfirst o pandas inverte dia/mês
    # e descarta datas com dia > 12.
    dt = pd.to_datetime(s, format="ISO8601", errors="coerce")
    if dt.notna().mean() < 0.5:
        dt = pd.to_datetime(s, errors="coerce", dayfirst=True)   # formato BR: 19/10/2026 18:58:00
    if getattr(dt.dt, "tz", None) is not None:
        dt = dt.dt.tz_convert(TZ).dt.tz_localize(None)
    return dt


def montar_datahora(df: pd.DataFrame) -> pd.Series:
    cols = {c.lower(): c for c in df.columns}
    for nome in ("datahora", "timestamp", "ts"):
        if nome in cols:
            return _parse_dt(df[cols[nome]])
    if "data" in cols and "hora" in cols:
        return _parse_dt(df[cols["data"]].astype(str) + " " + df[cols["hora"]].astype(str))
    # fallback posicional: A; se não parsear, A + B (data + hora)
    dt = _parse_dt(df.iloc[:, 0])
    if dt.notna().mean() < 0.5 and df.shape[1] > 1:
        dt = _parse_dt(df.iloc[:, 0].astype(str) + " " + df.iloc[:, 1].astype(str))
    return dt


def para_float(v):
    if v is None or (not isinstance(v, str) and pd.isna(v)):
        return None
    try:
        n = float(str(v).strip().replace(",", "."))
    except ValueError:
        return None
    return n if n == n and abs(n) != float("inf") else None


# =========================================================
# CARD
# =========================================================
def invalido(valor) -> bool:
    return valor is not None and not (V_MIN_VALIDO <= valor <= V_MAX_VALIDO)


def classifica(valor):
    if valor is None:
        return "nd"
    if invalido(valor):
        return "falha"
    if valor < LIM_BAIXO or valor > LIM_ALTO:
        return "alarme"
    return "ok"


def badge_estado(valor) -> str:
    if valor is None:
        return '<span class="badge badge-nd">-- N/D</span>'
    if invalido(valor):
        return '<span class="badge badge-falha">⚠ Falha sensor</span>'
    if valor > LIM_ALTO:
        return '<span class="badge badge-alto">⚠ Alta</span>'
    if valor < LIM_BAIXO:
        return '<span class="badge badge-baixo">⚠ Baixa</span>'
    return '<span class="badge badge-ok">✓ Normal</span>'


def gauge_svg(valor) -> str:
    if valor is None:
        frac = 0.0
        txt = "--"
    elif invalido(valor):
        frac = 0.0
        txt = "ERR"
    else:
        frac = min(1.0, max(0.0, (valor - G_MIN) / (G_MAX - G_MIN)))
        txt = f"{valor:.1f}"
    arco = "M 20 100 A 80 80 0 0 1 180 100"
    return (
        '<svg class="tp-gauge" viewBox="0 0 200 125">'
        f'<path class="tp-trk" d="{arco}" pathLength="100"/>'
        f'<path class="tp-fill" d="{arco}" pathLength="100" stroke-dasharray="{frac * 100:.2f} 100"/>'
        f'<text class="tp-lim" x="20" y="118" text-anchor="middle">{G_MIN:.0f}</text>'
        f'<text class="tp-lim" x="180" y="118" text-anchor="middle">{G_MAX:.0f}</text>'
        f'<text class="tp-gv" x="100" y="88" text-anchor="middle">{txt}</text>'
        '<text class="tp-gu" x="100" y="106" text-anchor="middle">°C</text>'
        '</svg>'
    )


def card_temp(nome: str, valor) -> str:
    cls = classifica(valor)
    cls_css = "" if cls == "ok" else f" {cls}"
    return (
        f'<div class="bomba-card{cls_css}">'
        f'<div class="bomba-title">▸ {nome}</div>'
        f'{gauge_svg(valor)}'
        f'<div class="bomba-row"><span class="bomba-label">Estado</span>{badge_estado(valor)}</div>'
        '</div>'
    )


# =========================================================
# CHILLER (CLP 2)
# =========================================================
TAGS_CHILLER = ["b1rodando", "b1falha", "b2rodando", "b2falha",
                "Capacidadetotal", "TempEntrada", "TempSaida"]


# EstadoChiller: texto gravado pelo Node-RED (DB6,INT8) -> (classe de cor do card, ícone)
# Cor nunca vai sozinha: o ícone e o texto do estado sempre aparecem.
COL_ESTADO = "EstadoChiller"          # coluna opcional da aba Bombas
COL_CORRENTE = "CorrenteTotalChiller" # coluna opcional da aba Bombas (INT, em A)
UNID_CORRENTE = "A"
ESTADOS_CHILLER = {
    "em operação":            ("est-ok",      "●"),
    "pronto para partir":     ("est-pronto",  "◉"),
    "parado":                 ("est-neutro",  "○"),
    "partindo":               ("est-atencao", "◐"),
    "delay de partida":       ("est-atencao", "◐"),
    "em teste":               ("est-atencao", "◐"),
    "teste rápido":           ("est-atencao", "◐"),
    "operando em sobrecarga": ("est-atencao", "⚠"),
    "falha":                  ("est-falha",   "⚠"),
}


def achar_col(df: pd.DataFrame, nome: str):
    return next((c for c in df.columns if c.lower() == nome.lower()), None)


def fmt_num(v) -> str:
    if v is None:
        return "--"
    return f"{int(v)}" if float(v).is_integer() else f"{v:.1f}"


def card_kpi(titulo: str, valor, unidade: str = "", agua: bool = False) -> str:
    if valor is None:
        txt, cls = "--", " nd"
    elif agua and not (AGUA_MIN <= valor <= AGUA_MAX):
        txt, cls = "ERR", " falha"
    else:
        txt, cls = (f"{valor:.1f}" if agua else fmt_num(valor)), ""
    un = f'<span class="kpi-unit"> {unidade}</span>' if unidade and txt not in ("--", "ERR") else ""
    return (
        f'<div class="bomba-card{cls}">'
        f'<div class="bomba-title">▸ {titulo}</div>'
        f'<div class="kpi-val">{txt}{un}</div>'
        '</div>'
    )


def badge_rodando(v) -> str:
    if v is None:
        return '<span class="badge badge-nd">-- N/D</span>'
    if v >= 0.5:
        return '<span class="badge badge-rodando">● Rodando</span>'
    return '<span class="badge badge-parada">○ Parada</span>'


def badge_bfalha(v) -> str:
    if v is None:
        return '<span class="badge badge-nd">-- N/D</span>'
    if v >= 0.5:
        return '<span class="badge badge-bfalha">⚠ Falha</span>'
    return '<span class="badge badge-semfalha">✓ Sem falha</span>'


def card_bomba(nome: str, rodando, falha) -> str:
    if falha is not None and falha >= 0.5:
        cls = " alarme"
    elif rodando is None and falha is None:
        cls = " nd"
    else:
        cls = ""
    return (
        f'<div class="bomba-card{cls}">'
        f'<div class="bomba-title">▸ {nome}</div>'
        f'<div class="bomba-row"><span class="bomba-label">Status</span>{badge_rodando(rodando)}</div>'
        f'<div class="bomba-row"><span class="bomba-label">Falha</span>{badge_bfalha(falha)}</div>'
        '</div>'
    )


def card_estado(texto) -> str:
    t = None
    if texto is not None and not (isinstance(texto, float) and pd.isna(texto)):
        t = str(texto).strip() or None
    if t is None or t.lower() in ("nan", "none"):
        return ('<div class="bomba-card estado nd">'
                '<div class="bomba-title">▸ Estado do Chiller</div>'
                '<div class="estado-val">-- N/D</div></div>')
    cls, icone = ESTADOS_CHILLER.get(t.lower(), ("est-atencao", "⚠"))   # 'Desconhecido (n)' ou texto novo => atenção
    return (f'<div class="bomba-card estado {cls}">'
            '<div class="bomba-title">▸ Estado do Chiller</div>'
            f'<div class="estado-val">{icone} {html.escape(t)}</div></div>')


def serie_capacidade(df_valid: pd.DataFrame, col: str, agora: pd.Timestamp, horas: int) -> pd.DataFrame:
    """Hora + Cap (%). Vazio / fora de 0-100 vira NaN; 'seg' numera os trechos contínuos (CLP 2 offline = quebra na linha)."""
    d = df_valid[df_valid["_DataHora"] >= agora - pd.Timedelta(hours=horas)]
    s = pd.to_numeric(d[col].astype(str).str.strip().str.replace(",", ".", regex=False), errors="coerce")
    s = s.where((s >= CAP_MIN) & (s <= CAP_MAX))
    out = pd.DataFrame({"Hora": d["_DataHora"].to_numpy(), "Cap": s.to_numpy()})
    out["seg"] = out["Cap"].isna().cumsum()
    return out


def grafico_capacidade(data: pd.DataFrame, horas: int):
    v = data.dropna(subset=["Cap"])
    eixo_x = alt.Axis(format="%H:%M" if horas <= 24 else "%d/%m %H:%M", grid=False, title=None,
                      labelColor="#6c7a89", domainColor="#2a3142", tickColor="#2a3142")
    eixo_y = alt.Axis(title=UNID_CAP, grid=True, gridColor="#2a3142", gridWidth=1, tickCount=5,
                      labelColor="#6c7a89", titleColor="#6c7a89", domain=False, ticks=False)
    x = alt.X("Hora:T", axis=eixo_x)
    y = alt.Y("Cap:Q", axis=eixo_y, scale=alt.Scale(domain=[CAP_MIN, CAP_MAX]))

    linha = alt.Chart(v).mark_line(color=COR_CAP, strokeWidth=2).encode(x=x, y=y, detail="seg:N")

    foco = alt.selection_point(fields=["Hora"], nearest=True, on="pointerover", empty=False, clear="pointerout")
    pontos = (
        alt.Chart(v)
        .mark_point(filled=True, size=90, color=COR_CAP, stroke="#0f1419", strokeWidth=2)
        .encode(x=x, y=y,
                opacity=alt.condition(foco, alt.value(1), alt.value(0)),
                tooltip=[alt.Tooltip("Hora:T", title="Hora", format="%d/%m %H:%M"),
                         alt.Tooltip("Cap:Q", title=f"Capacidade ({UNID_CAP})", format=".1f")])
        .add_params(foco)
    )
    return (
        alt.layer(linha, pontos)
        .properties(height=300)
        .configure(background="rgba(0,0,0,0)")
        .configure_view(stroke=None)
    )


def secao_capacidade(df_valid: pd.DataFrame, col: str, agora: pd.Timestamp):
    st.markdown('<div class="grupo-header">HISTÓRICO · CAPACIDADE TOTAL</div>', unsafe_allow_html=True)
    escolha = st.radio("Janela", list(JANELAS), index=list(JANELAS).index(JANELA_PADRAO),
                       horizontal=True, label_visibility="collapsed", key="janela_cap")
    horas = JANELAS[escolha]
    data = serie_capacidade(df_valid, col, agora, horas)

    if data["Cap"].notna().sum() == 0:
        st.info(f"Sem leituras válidas de capacidade nas últimas {escolha}.")
        return

    st.altair_chart(grafico_capacidade(data, horas), use_container_width=True, theme=None)
    st.caption("Passe o mouse sobre a linha para ver o valor · trechos sem linha = CLP 2 offline ou leitura inválida "
               f"(fora de {CAP_MIN:.0f}–{CAP_MAX:.0f} {UNID_CAP})")

    with st.expander("Ver tabela (últimas 60 leituras do período)"):
        tab = data.drop(columns="seg").sort_values("Hora", ascending=False).head(60).copy()
        tab["Hora"] = tab["Hora"].dt.strftime("%d/%m/%Y %H:%M:%S")
        tab = tab.rename(columns={"Cap": f"Capacidade ({UNID_CAP})"})
        st.dataframe(tab.set_index("Hora").round(1), use_container_width=True, height=300)


def painel_chiller():
    try:
        df_raw = ler_planilha(url_planilha(WORKSHEET_CHILLER))
    except pd.errors.EmptyDataError:
        st.warning(f"A aba '{WORKSHEET_CHILLER}' está vazia (sem cabeçalho nem linhas).")
        return
    except HTTPError as e:
        st.error(f"O Google respondeu HTTP {e.code} ao ler a aba '{WORKSHEET_CHILLER}'. "
                 "Confira o nome da aba e o compartilhamento (qualquer pessoa com o link: leitor).")
        return
    except Exception as e:
        st.error(f"Não foi possível ler a aba '{WORKSHEET_CHILLER}' ({type(e).__name__}: {e}).")
        return

    if df_raw is None or len(df_raw) == 0:
        st.warning(f"A aba '{WORKSHEET_CHILLER}' ainda não tem leituras.")
        return

    df = pd.DataFrame(df_raw)
    df.columns = df.columns.astype(str).str.strip()

    cols = {t: achar_col(df, t) for t in TAGS_CHILLER}
    faltam = [t for t, c in cols.items() if c is None]
    if faltam:
        st.warning(f"A aba '{WORKSHEET_CHILLER}' não tem as colunas: {', '.join(faltam)}.")
        return

    df["_DataHora"] = montar_datahora(df)
    df_valid = df.dropna(subset=["_DataHora"]).sort_values("_DataHora")
    if df_valid.empty:
        st.error("Sem registros válidos na aba do chiller (coluna de data/hora não reconhecida).")
        return

    ultima_linha = df_valid.iloc[-1]
    ultima       = ultima_linha["_DataHora"]
    agora        = pd.Timestamp.now(tz=TZ).tz_localize(None)
    idade_min    = (agora - ultima).total_seconds() / 60.0

    v = {t: para_float(ultima_linha[c]) for t, c in cols.items()}
    col_on = achar_col(df, "clp2_online")
    clp_on = para_float(ultima_linha[col_on]) if col_on else None
    col_estado = achar_col(df, COL_ESTADO)
    estado_chiller = ultima_linha[col_estado] if col_estado else None
    col_corr = achar_col(df, COL_CORRENTE)
    corrente_total = para_float(ultima_linha[col_corr]) if col_corr else None

    if idade_min <= STALE_MIN:
        if clp_on == 0:
            status_cls, status_label, emoji_st = "status-offline", "CLP 2 OFFLINE", "🔴"
        else:
            status_cls, status_label, emoji_st = "status-online",  "ONLINE",  "🟢"
    elif idade_min <= STALE_MIN * 3:
        status_cls, status_label, emoji_st = "status-stale",   "STALE",   "🟡"
    else:
        status_cls, status_label, emoji_st = "status-offline", "OFFLINE", "🔴"

    # ── HEADER ───────────────────────────────────────────
    col_titulo, col_status = st.columns([3, 1])
    with col_titulo:
        st.markdown("### ◉ Chiller")
        st.caption("SCADA · UNIDADE RIO SUL")
    with col_status:
        st.markdown(f'<span class="{status_cls}">{emoji_st} {status_label}</span>', unsafe_allow_html=True)
        st.caption(f"Última leitura: {ultima.strftime('%d/%m/%Y %H:%M:%S')}")
        st.caption(f"Idade: {idade_min:.1f} min")
    st.divider()

    # ── CHILLER ──────────────────────────────────────────
    st.markdown('<div class="grupo-header">CHILLER</div>', unsafe_allow_html=True)
    c1, c2, c3, c4 = st.columns(4)
    with c1:
        st.markdown(card_kpi("Capacidade Total", v["Capacidadetotal"], UNID_CAP), unsafe_allow_html=True)
    with c2:
        st.markdown(card_kpi("Temp. Água de Entrada", v["TempEntrada"], "°C", agua=True), unsafe_allow_html=True)
    with c3:
        st.markdown(card_kpi("Temp. Água de Saída", v["TempSaida"], "°C", agua=True), unsafe_allow_html=True)
    with c4:
        st.markdown(card_kpi("Corrente Total", corrente_total, UNID_CORRENTE), unsafe_allow_html=True)

    st.divider()

    # ── BOMBAS ───────────────────────────────────────────
    st.markdown('<div class="grupo-header">BOMBAS E ESTADO</div>', unsafe_allow_html=True)
    b1, b2, b3 = st.columns(3)
    with b1:
        st.markdown(card_bomba("Bomba 1", v["b1rodando"], v["b1falha"]), unsafe_allow_html=True)
    with b2:
        st.markdown(card_bomba("Bomba 2", v["b2rodando"], v["b2falha"]), unsafe_allow_html=True)
    with b3:
        st.markdown(card_estado(estado_chiller), unsafe_allow_html=True)

    # ── GRÁFICO DE CAPACIDADE ────────────────────────────
    st.divider()
    secao_capacidade(df_valid, cols["Capacidadetotal"], agora)

    # ── FOOTER ───────────────────────────────────────────
    st.divider()
    f1, f2, f3, f4, f5 = st.columns(5)
    f1.caption("SYS: SCADA-CHILLER-01")
    f2.caption("MODE: AUTO · 30s")
    f3.caption(f"LEITURAS CARREGADAS: {len(df_valid)}")
    f4.caption("REFRESH: 30s")
    f5.caption(f"SERVER: {agora.strftime('%d/%m/%Y %H:%M:%S')}")


# =========================================================
# GRÁFICO GERAL DAS TEMPERATURAS
# =========================================================
def serie_temperaturas(df_valid: pd.DataFrame, agora: pd.Timestamp, horas: int) -> pd.DataFrame:
    """Formato largo: Hora + uma coluna por sensor. Leitura inválida (falha de sensor / sem dado) vira vazio."""
    d = df_valid[df_valid["_DataHora"] >= agora - pd.Timedelta(hours=horas)]
    wide = pd.DataFrame({"Hora": d["_DataHora"].to_numpy()})
    for nome in SENSORES:
        s = pd.to_numeric(
            d.iloc[:, COL_INI + POS_PLANILHA[nome]].astype(str).str.strip().str.replace(",", ".", regex=False),
            errors="coerce")
        wide[nome] = s.where((s >= V_MIN_VALIDO) & (s <= V_MAX_VALIDO)).to_numpy()
    return wide


def grafico_geral(wide: pd.DataFrame, horas: int):
    long = wide.melt("Hora", var_name="Sensor", value_name="Temp")
    presentes = [n for n in SENSORES if wide[n].notna().any()]

    eixo_x = alt.Axis(format="%H:%M" if horas <= 24 else "%d/%m %H:%M", grid=False, title=None,
                      labelColor="#6c7a89", domainColor="#2a3142", tickColor="#2a3142")
    eixo_y = alt.Axis(title="°C", grid=True, gridColor="#2a3142", gridWidth=1,
                      labelColor="#6c7a89", titleColor="#6c7a89", domain=False, ticks=False)
    legenda = alt.Legend(title=None, values=presentes, orient="bottom", symbolType="stroke",
                         symbolStrokeWidth=3, labelColor="#e0e6ed", labelFontSize=11, columns=5)

    cor = alt.Color("Sensor:N", scale=alt.Scale(domain=SENSORES, range=CORES_SENSORES), legend=legenda)
    traco = alt.StrokeDash("Sensor:N", scale=alt.Scale(domain=SENSORES, range=TRACOS_SENSORES), legend=legenda)
    x = alt.X("Hora:T", axis=eixo_x)
    y = alt.Y("Temp:Q", axis=eixo_y, scale=alt.Scale(zero=False, nice=True))

    isolar = alt.selection_point(fields=["Sensor"], bind="legend")
    linhas = (
        alt.Chart(long).mark_line(strokeWidth=2)
        .encode(x=x, y=y, color=cor, strokeDash=traco,
                opacity=alt.condition(isolar, alt.value(1), alt.value(0.2)))
        .add_params(isolar)
    )

    foco = alt.selection_point(fields=["Hora", "Sensor"], nearest=True, on="pointerover",
                               empty=False, clear="pointerout")
    pontos = (
        alt.Chart(long).transform_filter("isValid(datum.Temp)")
        .mark_point(filled=True, size=90, stroke="#0f1419", strokeWidth=2)
        .encode(x=x, y=y, color=alt.Color("Sensor:N", scale=alt.Scale(domain=SENSORES, range=CORES_SENSORES), legend=None),
                opacity=alt.condition(foco, alt.value(1), alt.value(0)),
                tooltip=[alt.Tooltip("Sensor:N", title="Sensor"),
                         alt.Tooltip("Hora:T", title="Hora", format="%d/%m %H:%M"),
                         alt.Tooltip("Temp:Q", title="°C", format=".1f")])
        .add_params(foco)
    )

    return (
        alt.layer(linhas, pontos)
        .properties(height=340)
        .configure(background="rgba(0,0,0,0)")
        .configure_view(stroke=None)
        .configure_legend(padding=6)
    )


def secao_grafico(df_valid: pd.DataFrame, agora: pd.Timestamp):
    st.markdown('<div class="grupo-header">HISTÓRICO · TODAS AS TEMPERATURAS</div>', unsafe_allow_html=True)
    escolha = st.radio("Janela", list(JANELAS), index=list(JANELAS).index(JANELA_PADRAO),
                       horizontal=True, label_visibility="collapsed", key="janela_temp")
    horas = JANELAS[escolha]
    wide = serie_temperaturas(df_valid, agora, horas)

    if not any(wide[n].notna().any() for n in SENSORES):
        st.info(f"Sem leituras válidas nas últimas {escolha}.")
        return

    st.altair_chart(grafico_geral(wide, horas), use_container_width=True, theme=None)
    st.caption("Clique na legenda para isolar um sensor · passe o mouse sobre a linha para ver o valor · "
               f"leituras fora de {V_MIN_VALIDO:.0f}–{V_MAX_VALIDO:.0f} °C (falha de sensor) não são plotadas")

    with st.expander("Ver tabela (últimas 60 leituras do período)"):
        tab = wide.sort_values("Hora", ascending=False).head(60).copy()
        tab["Hora"] = tab["Hora"].dt.strftime("%d/%m/%Y %H:%M:%S")
        st.dataframe(tab.set_index("Hora").round(1), use_container_width=True, height=300)


# =========================================================
# LOGOUT BAR
# =========================================================
col_logo, _, col_voltnadi, col_sair = st.columns([2, 7, 1, 1])
with col_logo:
    st.image("logonome.png", width=350)
with col_voltnadi:
    st.image("logovoltnadi.png", width=120)
with col_sair:
    if st.button("Sair", use_container_width=True):
        logout()


# =========================================================
# PAINEL
# =========================================================
def painel_temperaturas():
    try:
        df_raw = ler_planilha(url_planilha())
    except pd.errors.EmptyDataError:
        st.warning(f"A aba '{WORKSHEET}' está vazia (sem cabeçalho nem linhas).")
        return
    except HTTPError as e:
        st.error(f"O Google respondeu HTTP {e.code} ao ler a aba '{WORKSHEET}'. "
                 "Confira o nome da aba e o compartilhamento (qualquer pessoa com o link: leitor).")
        return
    except Exception as e:
        st.error(f"Não foi possível ler a planilha ({type(e).__name__}: {e}).")
        return

    if df_raw is None or len(df_raw) == 0:
        st.error("Falha ao carregar dados da planilha ou planilha vazia.")
        return

    df = pd.DataFrame(df_raw)
    df.columns = df.columns.astype(str).str.strip()

    if df.shape[1] < COL_FIM:
        st.error(f"A planilha tem {df.shape[1]} colunas; esperado ao menos {COL_FIM} (A..L).")
        return

    df["_DataHora"] = montar_datahora(df)
    df_valid = df.dropna(subset=["_DataHora"]).sort_values("_DataHora")
    if df_valid.empty:
        st.error("Sem registros válidos na planilha (coluna de data/hora não reconhecida).")
        return

    ultima_linha = df_valid.iloc[-1]
    ultima       = ultima_linha["_DataHora"]
    agora        = pd.Timestamp.now(tz=TZ).tz_localize(None)
    idade_min    = (agora - ultima).total_seconds() / 60.0

    valores = [para_float(ultima_linha.iloc[COL_INI + POS_PLANILHA[n]]) for n in SENSORES]
    validos = [v for v in valores if v is not None and not invalido(v)]

    # coluna clp_online (B): 1 = CLP respondendo, 0 = CLP fora
    col_clp = next((c for c in df.columns if c.lower() == "clp_online"), df.columns[1])
    clp_on  = para_float(ultima_linha[col_clp])

    if idade_min <= STALE_MIN:
        if clp_on == 0:
            status_cls, status_label, emoji_st = "status-offline", "CLP OFFLINE", "🔴"
        else:
            status_cls, status_label, emoji_st = "status-online",  "ONLINE",  "🟢"
    elif idade_min <= STALE_MIN * 3:
        status_cls, status_label, emoji_st = "status-stale",   "STALE",   "🟡"
    else:
        status_cls, status_label, emoji_st = "status-offline", "OFFLINE", "🔴"

    # ── HEADER ───────────────────────────────────────────
    col_titulo, col_status = st.columns([3, 1])
    with col_titulo:
        st.markdown("### ◉ Temperaturas")
        st.caption("SCADA · UNIDADE RIO SUL")
    with col_status:
        st.markdown(f'<span class="{status_cls}">{emoji_st} {status_label}</span>', unsafe_allow_html=True)
        st.caption(f"Última leitura: {ultima.strftime('%d/%m/%Y %H:%M:%S')}")
        st.caption(f"Idade: {idade_min:.1f} min")
    st.divider()

    # ── RESUMO ───────────────────────────────────────────
    if validos:
        resumo = (
            f"MÍN {min(validos):.1f} °C  ·  MÉD {sum(validos)/len(validos):.1f} °C  ·  "
            f"MÁX {max(validos):.1f} °C"
        )
    else:
        resumo = "SEM LEITURAS VÁLIDAS"
    n_alarme = sum(1 for v in valores if classifica(v) == "alarme")
    n_nd     = sum(1 for v in valores if v is None)
    n_falha  = sum(1 for v in valores if classifica(v) == "falha")
    st.markdown(
        f'<div class="grupo-header">AMBIENTES <span class="temp-badge">{resumo}</span></div>',
        unsafe_allow_html=True)
    if n_alarme or n_nd or n_falha:
        st.caption(f"Alarmes: {n_alarme}  ·  Falha de sensor: {n_falha}  ·  Sem leitura: {n_nd}  ·  "
                   f"Faixa normal: {LIM_BAIXO:.0f}–{LIM_ALTO:.0f} °C")

    # ── CARDS (2 linhas x 5) ─────────────────────────────
    por_linha = 5
    for ini in range(0, len(SENSORES), por_linha):
        cols = st.columns(por_linha)
        for j in range(por_linha):
            i = ini + j
            if i >= len(SENSORES):
                break
            with cols[j]:
                st.markdown(card_temp(SENSORES[i], valores[i]), unsafe_allow_html=True)

    # ── GRÁFICO GERAL ────────────────────────────────────
    st.divider()
    secao_grafico(df_valid, agora)

    # ── FOOTER ───────────────────────────────────────────
    st.divider()
    c1, c2, c3, c4, c5 = st.columns(5)
    c1.caption("SYS: SCADA-TEMP-01")
    c2.caption("MODE: AUTO · 30s")
    c3.caption(f"LEITURAS CARREGADAS: {len(df_valid)}")
    c4.caption("REFRESH: 30s")
    c5.caption(f"SERVER: {agora.strftime('%d/%m/%Y %H:%M:%S')}")


@st.fragment(run_every="30s")
def painel():
    tab_temp, tab_chiller = st.tabs(["◉ Temperaturas", "◉ Chiller"])
    with tab_temp:
        painel_temperaturas()
    with tab_chiller:
        painel_chiller()


painel()
