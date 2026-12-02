import datetime
import inspect
import requests
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

# -----------------------------------------------------------------------------
# 1. CONFIGURACIÓN Y DISEÑO SAAS MINIMALISTA (SIN EMOJIS, PALETA EDITORIAL)
# -----------------------------------------------------------------------------
st.set_page_config(
    page_title="Portfolio Analytics",
    page_icon=":material/monitoring:",
    layout="wide",
    initial_sidebar_state="collapsed"
)

METRIC_PARAMS = inspect.signature(st.metric).parameters
HAS_SPARKLINE = "chart_data" in METRIC_PARAMS
HAS_SEGMENTED = hasattr(st, "segmented_control")

# Paleta inspirada en dashboards SaaS modernos (Índigo / Teal / Coral)
C_INDIGO = "#5b5ce6"
C_TEAL = "#0d9488"
C_CORAL = "#ea580c"
C_TEXT = "#111827"
C_MUTED = "#6b7280"
C_GRID = "#f3f4f6"

st.markdown("""
<style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');

    html, body, [class*="css"] {
        font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif;
        color: #111827;
    }
    .stApp {
        background-color: #ffffff;
    }
    .block-container {
        padding-top: 4rem !important;
        padding-bottom: 3rem;
        max-width: 1440px;
    }

    /* Tarjetas contenedoras limpias con borde sutil */
    [data-testid="stVerticalBlockBorderWrapper"] {
        background-color: #ffffff;
        border-radius: 10px !important;
        border: 1px solid #e5e7eb !important;
        box-shadow: none !important;
    }

    /* Tarjetas KPI con altura uniforme */
    div[data-testid="stMetric"] {
        background-color: #ffffff !important;
        border: 1px solid #e5e7eb !important;
        padding: 16px 18px !important;
        border-radius: 10px !important;
        box-shadow: none !important;
        min-height: 158px !important;
        display: flex;
        flex-direction: column;
        justify-content: space-between;
    }
    div[data-testid="stMetricLabel"] {
        color: #4b5563 !important;
        font-size: 0.82rem !important;
        font-weight: 500 !important;
        text-transform: none !important;
        letter-spacing: 0 !important;
    }
    div[data-testid="stMetricValue"] {
        font-family: 'Inter', sans-serif !important;
        font-variant-numeric: tabular-nums;
        color: #111827 !important;
        font-size: 1.65rem !important;
        font-weight: 700 !important;
        letter-spacing: -0.02em;
    }
    div[data-testid="stMetricDelta"] {
        font-size: 0.78rem !important;
        font-weight: 500 !important;
    }

    /* Acento índigo para segmented_control aunque no se cree config.toml */
    button[kind="segmented_controlActive"] {
        border-color: #5b5ce6 !important;
        color: #5b5ce6 !important;
        background-color: #eef2ff !important;
    }
    button[kind="segmented_control"] {
        border-color: #e5e7eb !important;
        color: #4b5563 !important;
        background-color: #ffffff !important;
    }

    /* Encabezados de página y tarjeta */
    .page-title {
        font-size: 1.75rem;
        font-weight: 700;
        color: #111827;
        letter-spacing: -0.025em;
        margin: 0;
        line-height: 1.2;
    }
    .page-subtitle {
        font-size: 0.88rem;
        color: #6b7280;
        margin: 4px 0 0 0;
    }
    .section-title {
        font-size: 1.02rem;
        font-weight: 600;
        color: #111827;
        margin: 18px 0 10px 0;
        letter-spacing: -0.01em;
    }
    .card-title {
        font-size: 0.96rem;
        font-weight: 600;
        color: #111827;
        margin: 0;
        line-height: 1.3;
    }
    .card-subtitle {
        font-size: 0.80rem;
        color: #6b7280;
        margin: 2px 0 10px 0;
    }
    .badge-pill {
        display: inline-block;
        padding: 3px 10px;
        border-radius: 999px;
        font-size: 0.76rem;
        font-weight: 500;
        background-color: #f3f4f6;
        color: #4b5563;
        border: 1px solid #e5e7eb;
    }
    .badge-live {
        display: inline-block;
        padding: 3px 10px;
        border-radius: 999px;
        font-size: 0.76rem;
        font-weight: 500;
        background-color: #ecfdf5;
        color: #047857;
        border: 1px solid #a7f3d0;
    }
</style>
""", unsafe_allow_html=True)

# -----------------------------------------------------------------------------
# 2. CONEXIÓN AIRTABLE (AUTOMÁTICA CON SECRETS)
# -----------------------------------------------------------------------------
try:
    AIRTABLE_TOKEN = str(st.secrets["AIRTABLE_TOKEN"]).strip()
    BASE_ID = str(st.secrets.get("BASE_ID", "appbIyul1xnxLGRzQ")).strip()
    TABLE_NAME = str(st.secrets.get("TABLE_NAME", "tblYgpRRf4Aizis7X")).strip()
except Exception:
    AIRTABLE_TOKEN = "patqTt1u8aKBkDaG9.d71763d45b0e9a0ceeaf39166fbe59f0f297a576c0eba40a293ae7807e6074d6"
    BASE_ID = "appbIyul1xnxLGRzQ"
    TABLE_NAME = "tblYgpRRf4Aizis7X"

with st.sidebar:
    st.markdown("**Configuración de datos**")
    if AIRTABLE_TOKEN:
        st.caption("Conectado mediante Streamlit Secrets.")
    else:
        AIRTABLE_TOKEN = st.text_input("Airtable Access Token", type="password").strip()
        BASE_ID = st.text_input("Base ID", value=BASE_ID).strip()
        TABLE_NAME = st.text_input("Table ID / Name", value=TABLE_NAME).strip()
        st.divider()

    if st.button("Sincronizar Airtable", icon=":material/refresh:", use_container_width=True):
        st.cache_data.clear()
        st.rerun()

# -----------------------------------------------------------------------------
# 3. EXTRACCIÓN Y LIMPIEZA ROBUSTA DE DATOS
# -----------------------------------------------------------------------------
def clean_numeric_cell(val):
    if isinstance(val, dict):
        return 0.0
    if isinstance(val, list):
        return clean_numeric_cell(val[0]) if len(val) > 0 else 0.0
    if val is None or pd.isna(val):
        return 0.0
    if isinstance(val, (int, float)):
        return float(val)

    text = str(val).strip()
    if text.lower() in ["nan", "none", "", "#error!", "infinity", "-infinity"]:
        return 0.0

    for ch in ["€", "$", "%", "[", "]", "'", '"', " "]:
        text = text.replace(ch, "")

    if "," in text and "." in text:
        if text.rfind(",") > text.rfind("."):
            text = text.replace(".", "").replace(",", ".")
        else:
            text = text.replace(",", "")
    elif "," in text:
        text = text.replace(",", ".")

    try:
        return float(text)
    except ValueError:
        return 0.0

def find_col(df_cols, must_contain, exclude=None):
    exclude = exclude or []
    for col in df_cols:
        low = col.lower()
        if all(k in low for k in must_contain) and not any(e in low for e in exclude):
            return col
    return None

@st.cache_data(ttl=120)
def load_airtable_records(token, base, table):
    if not token:
        return pd.DataFrame()
    url = f"https://api.airtable.com/v0/{base.strip()}/{table.strip()}"
    headers = {"Authorization": f"Bearer {token.strip()}"}
    records = []
    offset = None

    while True:
        params = {"offset": offset} if offset else {}
        resp = requests.get(url, headers=headers, params=params)
        if resp.status_code != 200:
            st.error(f"Error {resp.status_code}: {resp.text}")
            break
        data = resp.json()
        records.extend([r["fields"] for r in data.get("records", [])])
        offset = data.get("offset")
        if not offset:
            break

    return pd.DataFrame(records)

df_raw = load_airtable_records(AIRTABLE_TOKEN, BASE_ID, TABLE_NAME)

if df_raw.empty:
    st.info("Abre el panel lateral e introduce tu Airtable Access Token para cargar la cartera.")
    st.stop()

df = df_raw.copy()

col_activo = find_col(df.columns, ["valor"]) or find_col(df.columns, ["empresa"]) or df.columns[0]
df[col_activo] = df[col_activo].apply(lambda x: x[0] if isinstance(x, list) and x else x).astype(str).str.strip()

c_inv_25 = find_col(df.columns, ["invertido", "2025"])
c_rec_25 = find_col(df.columns, ["recuperado", "2025"])
c_pnl_25 = find_col(df.columns, ["beneficio", "2025"])
c_ucomp_25 = find_col(df.columns, ["unidades", "comprad", "2025"])
c_uvend_25 = find_col(df.columns, ["unidades", "vendid", "2025"])

c_inv_26 = find_col(df.columns, ["invertido", "2026"])
c_rec_26 = find_col(df.columns, ["recuperado", "2026"])
c_pnl_26 = find_col(df.columns, ["beneficio", "2026"])
c_ucomp_26 = find_col(df.columns, ["unidades", "comprad", "2026"])
c_uvend_26 = find_col(df.columns, ["unidades", "vendid", "2026"])

c_pnl_global = find_col(df.columns, ["beneficio", "global"])
c_inv_open = find_col(df.columns, ["invertido", "open"])
c_pm_open = find_col(df.columns, ["precio", "open"])
c_u_actual = find_col(df.columns, ["unidades", "actual"])

if c_pnl_global:
    raw_global_valid = df_raw[c_pnl_global].apply(
        lambda v: not (
            v is None
            or isinstance(v, dict)
            or (isinstance(v, list) and len(v) == 0)
            or (not isinstance(v, list) and pd.isna(v))
            or str(v).strip().lower() in ["", "nan", "none"]
        )
    )
else:
    raw_global_valid = pd.Series(False, index=df.index)

cols_texto = {col_activo}
for col in df.columns:
    if any(k in col.lower() for k in ["isin", "ticker", "estado", "sector", "notas", "nombre"]):
        cols_texto.add(col)

for col in df.columns:
    if col not in cols_texto:
        muestra = df[col].dropna().head(5).tolist()
        es_enlace_rec = any(isinstance(v, list) and len(v) > 0 and isinstance(v[0], str) and v[0].startswith("rec") for v in muestra)
        if not es_enlace_rec:
            df[col] = df[col].apply(clean_numeric_cell)

def get_num_series(dataframe, col_name):
    if col_name and col_name in dataframe.columns:
        return dataframe[col_name].astype(float)
    return pd.Series(0.0, index=dataframe.index)

def apply_rounded_bars(fig, radius=4):
    try:
        fig.update_layout(barcornerradius=radius)
    except Exception:
        pass

def render_kpi(container, label, value, delta=None, delta_color="normal", help_text=None, sparkline=None, chart_type="area"):
    kwargs = {
        "label": label,
        "value": value,
        "delta": delta,
        "delta_color": delta_color,
        "help": help_text
    }
    if HAS_SPARKLINE and sparkline and len(sparkline) >= 2:
        kwargs["chart_data"] = sparkline
        if "chart_type" in METRIC_PARAMS:
            kwargs["chart_type"] = chart_type
    container.metric(**kwargs)

def selector_pill(label, options, default, key):
    if HAS_SEGMENTED:
        val = st.segmented_control(label, options, default=default, key=key, label_visibility="collapsed")
        return val if val is not None else default
    return st.radio(label, options, index=options.index(default), horizontal=True, key=key, label_visibility="collapsed")

def card_header(title, subtitle):
    st.markdown(
        f'<p class="card-title">{title}</p><p class="card-subtitle">{subtitle}</p>',
        unsafe_allow_html=True
    )

# -----------------------------------------------------------------------------
# 4. COMPONENTE DE ANÁLISIS (GLOBAL / 2025 / 2026)
# -----------------------------------------------------------------------------
def render_vista_analisis(df_filtrado, col_inv_vals, col_rec_vals, col_pnl_vals, titulo_vista, key_prefix, columnas_extra=None):
    if df_filtrado.empty:
        st.info(f"No hay operaciones con actividad registrada para {titulo_vista}.")
        return

    vista = df_filtrado.copy()
    vista["_inv"] = col_inv_vals.loc[vista.index]
    vista["_rec"] = col_rec_vals.loc[vista.index]
    vista["_pnl"] = col_pnl_vals.loc[vista.index]
    vista["_roi"] = vista.apply(
        lambda r: (r["_pnl"] / r["_inv"] * 100) if r["_inv"] > 0 else 0.0,
        axis=1
    )

    total_inv = float(vista["_inv"].sum())
    total_rec = float(vista["_rec"].sum())
    total_pnl = float(vista["_pnl"].sum())
    rent_neta = (total_pnl / total_inv * 100) if total_inv > 0 else 0.0

    cerradas = vista[vista["_pnl"] != 0]
    ganadoras = int((cerradas["_pnl"] > 0).sum())
    perdedoras = int((cerradas["_pnl"] < 0).sum())
    total_cerradas = len(cerradas)
    win_rate = (ganadoras / total_cerradas * 100) if total_cerradas > 0 else 0.0

    # Series consistentes para que las 5 tarjetas KPI mantengan equilibrio visual
    spark_inv = vista.sort_values("_inv", ascending=False)["_inv"].head(16).tolist()
    spark_rec = vista.sort_values("_rec", ascending=False)["_rec"].head(16).tolist()
    spark_pnl = vista["_pnl"].cumsum().tolist()
    spark_roi = vista.sort_values("_roi")["_roi"].tolist()
    spark_wl = [1 if v > 0 else -1 for v in cerradas.sort_values("_pnl", ascending=False)["_pnl"].head(20).tolist()]

    # Encabezado de sección
    sec_l, sec_r = st.columns([7, 3])
    with sec_l:
        st.markdown('<p class="section-title">Resumen de rendimiento</p>', unsafe_allow_html=True)
    with sec_r:
        st.markdown(
            f'<div style="text-align:right; padding-top:16px;">'
            f'<span class="badge-live">Sincronizado</span> '
            f'<span class="badge-pill">{len(vista)} empresas</span>'
            f'</div>',
            unsafe_allow_html=True
        )

    # 5 tarjetas KPI alineadas
    k1, k2, k3, k4, k5 = st.columns(5)
    render_kpi(k1, ":material/account_balance_wallet: Capital invertido", f"{total_inv:,.2f} €", delta=f"{len(vista)} activos", delta_color="off", sparkline=spark_inv, chart_type="bar")
    render_kpi(k2, ":material/savings: Capital recuperado", f"{total_rec:,.2f} €", delta=f"{(total_rec / total_inv * 100) if total_inv > 0 else 0:.1f}% del capital", delta_color="off", sparkline=spark_rec, chart_type="bar")
    render_kpi(k3, ":material/trending_up: P&L realizado", f"{total_pnl:+,.2f} €", delta=f"{total_pnl:+,.2f} €", sparkline=spark_pnl, chart_type="area")
    render_kpi(k4, ":material/percent: Rentabilidad neta", f"{rent_neta:+.2f}%", delta=f"{rent_neta:+.2f}%", sparkline=spark_roi, chart_type="line")
    render_kpi(k5, ":material/verified: Win rate", f"{win_rate:.1f}%", delta=f"{ganadoras} de {total_cerradas} positivas", delta_color="off", sparkline=spark_wl, chart_type="bar")

    st.markdown("<div style='height: 14px;'></div>", unsafe_allow_html=True)

    # --- GRÁFICOS: TOP 5 GANADORAS Y TOP 10 PÉRDIDAS ---
    g1, g2 = st.columns(2)

    with g1:
        with st.container(border=True):
            ch1_l, ch1_r = st.columns([7, 3])
            with ch1_l:
                card_header("Top 5 más rentables", "Mayor contribución positiva al resultado del periodo.")
            with ch1_r:
                modo_metrica = selector_pill("Unidad", ["€", "%"], "€", f"modo_{key_prefix}")

            col_y_metric = "_pnl" if modo_metrica == "€" else "_roi"
            sufijo = "€" if modo_metrica == "€" else "%"

            top5 = vista[vista[col_y_metric] > 0].sort_values(by=col_y_metric, ascending=True).tail(5)
            if not top5.empty:
                max_pos = float(top5[col_y_metric].max())
                fig_gan = go.Figure(go.Bar(
                    x=top5[col_y_metric],
                    y=top5[col_activo],
                    orientation="h",
                    width=0.58,
                    marker=dict(color=C_TEAL),
                    text=[f"+{v:,.2f} {sufijo}" for v in top5[col_y_metric]],
                    textposition="outside",
                    cliponaxis=False,
                    textfont=dict(color=C_TEXT, size=11.5, family="Inter"),
                    hovertemplate="<b>%{y}</b><br>Resultado: +%{x:,.2f} " + sufijo + "<extra></extra>"
                ))
                fig_gan.update_layout(
                    template="plotly_white",
                    paper_bgcolor="#ffffff",
                    plot_bgcolor="#ffffff",
                    height=330,
                    margin=dict(l=145, r=85, t=6, b=10),
                    yaxis=dict(tickfont=dict(color=C_TEXT, size=11.5), showgrid=False),
                    xaxis=dict(
                        gridcolor=C_GRID,
                        zerolinecolor="#e5e7eb",
                        tickfont=dict(color=C_MUTED, size=11),
                        range=[0, max_pos * 1.28]
                    )
                )
                apply_rounded_bars(fig_gan, 4)
                st.plotly_chart(fig_gan, use_container_width=True, config={"displayModeBar": False})
            else:
                st.caption("No hay operaciones positivas registradas en este periodo.")

    with g2:
        with st.container(border=True):
            card_header("Top 10 mayores pérdidas", f"Posiciones con mayor impacto negativo ({sufijo}).")

            top10 = vista[vista[col_y_metric] < 0].sort_values(by=col_y_metric, ascending=False).tail(10)
            if not top10.empty:
                max_neg = float(top10[col_y_metric].abs().max())
                fig_perd = go.Figure(go.Bar(
                    x=top10[col_y_metric],
                    y=top10[col_activo],
                    orientation="h",
                    width=0.62,
                    marker=dict(color=C_CORAL),
                    text=[f"{v:,.2f} {sufijo}" for v in top10[col_y_metric]],
                    textposition="outside",
                    cliponaxis=False,
                    textfont=dict(color=C_TEXT, size=11.5, family="Inter"),
                    hovertemplate="<b>%{y}</b><br>Resultado: %{x:,.2f} " + sufijo + "<extra></extra>"
                ))
                fig_perd.update_layout(
                    template="plotly_white",
                    paper_bgcolor="#ffffff",
                    plot_bgcolor="#ffffff",
                    height=330,
                    margin=dict(l=145, r=88, t=6, b=10),
                    yaxis=dict(tickfont=dict(color=C_TEXT, size=11.5), showgrid=False),
                    xaxis=dict(
                        gridcolor=C_GRID,
                        zerolinecolor="#e5e7eb",
                        tickfont=dict(color=C_MUTED, size=11),
                        range=[0, -max_neg * 1.30]
                    )
                )
                apply_rounded_bars(fig_perd, 4)
                st.plotly_chart(fig_perd, use_container_width=True, config={"displayModeBar": False})
            else:
                st.caption("No hay operaciones con pérdida en este periodo.")

    st.markdown("<div style='height: 12px;'></div>", unsafe_allow_html=True)

    # --- TABLA DE OPERACIONES USADAS ---
    with st.container(border=True):
        tb_l, tb_r = st.columns([7, 3])
        with tb_l:
            card_header("Operaciones incluidas en el análisis", f"Ordenadas por P&L realizado · {ganadoras} positivas y {perdedoras} negativas.")
        with tb_r:
            filtro_tabla = st.text_input("Buscar", placeholder="Filtrar empresa...", label_visibility="collapsed", key=f"search_{key_prefix}")

        peso_pct = (vista["_inv"] / total_inv * 100) if total_inv > 0 else pd.Series(0.0, index=vista.index)
        estado_txt = vista["_pnl"].apply(lambda x: "Positiva" if x > 0 else ("Negativa" if x < 0 else "Neutra"))

        resumen = pd.DataFrame({
            "Empresa": vista[col_activo],
            "Resultado": estado_txt,
            "Capital invertido": vista["_inv"],
            "Peso capital": peso_pct,
            "Capital recuperado": vista["_rec"],
            "P&L realizado": vista["_pnl"],
            "Rentabilidad": vista["_roi"]
        })

        if columnas_extra:
            for etiqueta, col_real in columnas_extra.items():
                if col_real and col_real in vista.columns:
                    resumen[etiqueta] = vista[col_real]

        if filtro_tabla:
            resumen = resumen[resumen["Empresa"].str.contains(filtro_tabla, case=False, na=False)]

        resumen = resumen.sort_values(by="P&L realizado", ascending=False)
        max_peso = max(float(resumen["Peso capital"].max()), 1.0) if not resumen.empty else 100.0

        col_cfg = {
            "Capital invertido": st.column_config.NumberColumn(format="%.2f €"),
            "Peso capital": st.column_config.ProgressColumn(format="%.1f%%", min_value=0.0, max_value=max_peso),
            "Capital recuperado": st.column_config.NumberColumn(format="%.2f €"),
            "P&L realizado": st.column_config.NumberColumn(format="%+.2f €"),
            "Rentabilidad": st.column_config.NumberColumn(format="%+.2f %%"),
        }
        for col_name in resumen.columns:
            if "Unidades" in col_name:
                col_cfg[col_name] = st.column_config.NumberColumn(format="%.2f")
            elif "P&L " in col_name:
                col_cfg[col_name] = st.column_config.NumberColumn(format="%+.2f €")

        st.dataframe(
            resumen,
            column_config=col_cfg,
            use_container_width=True,
            hide_index=True,
            height=400
        )

# -----------------------------------------------------------------------------
# 5. CABECERA LIMPIA Y NAVEGACIÓN PRINCIPAL
# -----------------------------------------------------------------------------
top_l, top_r = st.columns([8, 2])
with top_l:
    st.markdown(
        f'<p class="page-title">Resumen de cartera</p>'
        f'<p class="page-subtitle">Seguimiento de posiciones cerradas, cartera abierta y escenarios · {len(df)} registros en Airtable</p>',
        unsafe_allow_html=True
    )
with top_r:
    st.markdown("<div style='height: 6px;'></div>", unsafe_allow_html=True)
    if st.button("Actualizar", icon=":material/refresh:", use_container_width=True):
        st.cache_data.clear()
        st.rerun()

st.markdown("<div style='height: 12px;'></div>", unsafe_allow_html=True)

SECCIONES = [
    ":material/public: Inversión Global",
    ":material/calendar_today: Ejercicio 2025",
    ":material/trending_up: Ejercicio 2026",
    ":material/work_outline: Cartera Viva (OPEN)",
    ":material/query_stats: Proyección",
    ":material/table_rows: Base de Datos"
]

vista_activa = selector_pill("Navegación", SECCIONES, SECCIONES[0], "nav_principal")

# -----------------------------------------------------------------------------
# 6. RENDERIZADO DE CADA VISTA
# -----------------------------------------------------------------------------
if vista_activa == SECCIONES[0]:  # Inversión Global
    inv_global = get_num_series(df, c_inv_25) + get_num_series(df, c_inv_26)
    rec_global = get_num_series(df, c_rec_25) + get_num_series(df, c_rec_26)
    pnl_global = get_num_series(df, c_pnl_global) if c_pnl_global else (get_num_series(df, c_pnl_25) + get_num_series(df, c_pnl_26))

    mask_global = raw_global_valid & (pnl_global != 0)
    if not mask_global.any():
        mask_global = pnl_global != 0

    render_vista_analisis(
        df[mask_global],
        inv_global,
        rec_global,
        pnl_global,
        "Inversión Global",
        "global",
        columnas_extra={"P&L 2025": c_pnl_25, "P&L 2026": c_pnl_26}
    )

elif vista_activa == SECCIONES[1]:  # Ejercicio 2025
    inv_25 = get_num_series(df, c_inv_25)
    rec_25 = get_num_series(df, c_rec_25)
    pnl_25 = get_num_series(df, c_pnl_25)
    ucomp_25 = get_num_series(df, c_ucomp_25)
    uvend_25 = get_num_series(df, c_uvend_25)

    st.markdown("<div style='height: 6px;'></div>", unsafe_allow_html=True)
    solo_ambas_25 = st.toggle("Solo operaciones con compra y venta dentro de 2025", value=False, key="tgl_2025")

    tiene_compra_25 = (ucomp_25 != 0) if c_ucomp_25 else (inv_25 > 0)
    tiene_venta_25 = (uvend_25 != 0) if c_uvend_25 else (rec_25 > 0)
    mask_2025 = (tiene_compra_25 & tiene_venta_25) if solo_ambas_25 else (tiene_compra_25 | tiene_venta_25)

    render_vista_analisis(
        df[mask_2025],
        inv_25,
        rec_25,
        pnl_25,
        "Ejercicio 2025",
        "2025",
        columnas_extra={"Unidades compradas 2025": c_ucomp_25, "Unidades vendidas 2025": c_uvend_25}
    )

elif vista_activa == SECCIONES[2]:  # Ejercicio 2026
    inv_26 = get_num_series(df, c_inv_26)
    rec_26 = get_num_series(df, c_rec_26)
    pnl_26 = get_num_series(df, c_pnl_26)
    ucomp_26 = get_num_series(df, c_ucomp_26)
    uvend_26 = get_num_series(df, c_uvend_26)

    st.markdown("<div style='height: 6px;'></div>", unsafe_allow_html=True)
    solo_ambas_26 = st.toggle("Solo operaciones con compra y venta dentro de 2026", value=False, key="tgl_2026")

    tiene_compra_26 = (ucomp_26 != 0) if c_ucomp_26 else (inv_26 > 0)
    tiene_venta_26 = (uvend_26 != 0) if c_uvend_26 else (rec_26 > 0)
    mask_2026 = (tiene_compra_26 & tiene_venta_26) if solo_ambas_26 else (tiene_compra_26 | tiene_venta_26)

    render_vista_analisis(
        df[mask_2026],
        inv_26,
        rec_26,
        pnl_26,
        "Ejercicio 2026",
        "2026",
        columnas_extra={"Unidades compradas 2026": c_ucomp_26, "Unidades vendidas 2026": c_uvend_26}
    )

elif vista_activa == SECCIONES[3]:  # Cartera Viva (OPEN)
    inv_open = get_num_series(df, c_inv_open)
    cols_vivas = [c for c in [col_activo, c_u_actual, c_inv_open, c_pm_open] if c and c in df.columns]
    df_vivas = df[inv_open > 0][cols_vivas].copy()

    st.markdown('<p class="section-title">Posiciones abiertas</p>', unsafe_allow_html=True)

    if not df_vivas.empty:
        df_vivas = df_vivas.sort_values(by=c_inv_open, ascending=False)
        capital_open = float(df_vivas[c_inv_open].sum())
        posicion_media = capital_open / len(df_vivas)
        mayor_pos = df_vivas.iloc[0][col_activo]
        mayor_peso = float(df_vivas.iloc[0][c_inv_open] / capital_open * 100)

        o1, o2, o3, o4 = st.columns(4)
        render_kpi(o1, ":material/account_balance: Capital activo", f"{capital_open:,.2f} €", delta="En mercado", delta_color="off", sparkline=df_vivas[c_inv_open].tolist(), chart_type="bar")
        render_kpi(o2, ":material/layers: Posiciones abiertas", f"{len(df_vivas)}", delta="Activos con saldo > 0 €", delta_color="off")
        render_kpi(o3, ":material/equalizer: Posición media", f"{posicion_media:,.2f} €", delta="Por compañía", delta_color="off")
        render_kpi(o4, ":material/pie_chart: Mayor exposición", mayor_pos, delta=f"{mayor_peso:.1f}% del OPEN", delta_color="off")

        st.markdown("<div style='height: 14px;'></div>", unsafe_allow_html=True)

        df_vivas["Peso OPEN"] = df_vivas[c_inv_open] / capital_open * 100
        max_p_open = max(float(df_vivas["Peso OPEN"].max()), 1.0)

        with st.container(border=True):
            card_header("Detalle de cartera viva", "Posiciones actualmente abiertas ordenadas por capital invertido.")
            cfg_open = {
                "Peso OPEN": st.column_config.ProgressColumn("Peso en cartera", format="%.1f%%", min_value=0.0, max_value=max_p_open)
            }
            if c_inv_open:
                cfg_open[c_inv_open] = st.column_config.NumberColumn("Invertido OPEN", format="%.2f €")
            if c_pm_open:
                cfg_open[c_pm_open] = st.column_config.NumberColumn("Precio medio OPEN", format="%.2f €")
            if c_u_actual:
                cfg_open[c_u_actual] = st.column_config.NumberColumn("Unidades actuales", format="%.2f")

            st.dataframe(df_vivas, column_config=cfg_open, use_container_width=True, hide_index=True, height=440)
    else:
        st.info("No hay posiciones abiertas con capital invertido actualmente.")

elif vista_activa == SECCIONES[4]:  # Proyección
    cap_open_actual = float(get_num_series(df, c_inv_open).sum())
    cap_default = round(cap_open_actual, 2) if cap_open_actual > 0 else 10000.0

    st.markdown('<p class="section-title">Escenarios y proyección de capital</p>', unsafe_allow_html=True)

    with st.container(border=True):
        card_header("Parámetros de simulación", "Ajusta el punto de partida, aportaciones y rentabilidad esperada.")
        p1, p2, p3, p4, p5 = st.columns(5)
        cap_inicial = p1.number_input("Capital inicial (€)", min_value=0.0, value=cap_default, step=500.0)
        aportacion_mes = p2.number_input("Aportación mensual (€)", min_value=0.0, value=300.0, step=50.0)
        horizonte_anos = p3.slider("Horizonte (años)", min_value=1, max_value=15, value=5)
        rent_base = p4.slider("Rentabilidad base (%)", min_value=0.0, max_value=35.0, value=12.0, step=0.5)
        margen_banda = p5.slider("Banda de escenarios (±%)", min_value=2.0, max_value=15.0, value=5.0, step=1.0)

    meses = horizonte_anos * 12
    hoy = datetime.date.today()

    r_base_m = (1 + rent_base / 100.0) ** (1 / 12) - 1
    r_opt_m = (1 + (rent_base + margen_banda) / 100.0) ** (1 / 12) - 1
    r_pes_m = (1 + max(rent_base - margen_banda, -20.0) / 100.0) ** (1 / 12) - 1

    fechas, s_aportado, s_base, s_opt, s_pes = [], [], [], [], []
    v_ap = v_base = v_opt = v_pes = cap_inicial

    for m in range(meses + 1):
        anio = hoy.year + (hoy.month - 1 + m) // 12
        mes = (hoy.month - 1 + m) % 12 + 1
        fechas.append(datetime.date(anio, mes, 1))
        s_aportado.append(v_ap)
        s_base.append(v_base)
        s_opt.append(v_opt)
        s_pes.append(v_pes)

        v_ap += aportacion_mes
        v_base = v_base * (1 + r_base_m) + aportacion_mes
        v_opt = v_opt * (1 + r_opt_m) + aportacion_mes
        v_pes = v_pes * (1 + r_pes_m) + aportacion_mes

    beneficio_proy = s_base[-1] - s_aportado[-1]
    roi_proy = (beneficio_proy / s_aportado[-1] * 100) if s_aportado[-1] > 0 else 0.0

    st.markdown("<div style='height: 12px;'></div>", unsafe_allow_html=True)

    f1, f2, f3, f4 = st.columns(4)
    render_kpi(f1, f":material/flag: Valor base (año {horizonte_anos})", f"{s_base[-1]:,.0f} €", delta=f"+{roi_proy:.1f}% sobre aportado", sparkline=s_base[::max(1, meses // 15)], chart_type="area")
    render_kpi(f2, ":material/payments: Total aportado", f"{s_aportado[-1]:,.0f} €", delta=f"{aportacion_mes:,.0f} €/mes", delta_color="off")
    render_kpi(f3, ":material/show_chart: Beneficio compuesto", f"+{beneficio_proy:,.0f} €", delta=f"{rent_base:.1f}% anual")
    render_kpi(f4, ":material/unfold_more: Rango estimado", f"{s_pes[-1]:,.0f} €", delta=f"Hasta {s_opt[-1]:,.0f} €", delta_color="off")

    st.markdown("<div style='height: 12px;'></div>", unsafe_allow_html=True)

    # Tabla resumen de los 3 escenarios (estilo Scenarios)
    with st.container(border=True):
        card_header("Comparativa de escenarios", f"Resultado acumulado al finalizar el año {hoy.year + horizonte_anos}.")
        df_escenarios = pd.DataFrame([
            {
                "Escenario": "Conservador",
                "Tasa anual": rent_base - margen_banda,
                "Total aportado": s_aportado[-1],
                "Valor final": s_pes[-1],
                "Beneficio neto": s_pes[-1] - s_aportado[-1],
                "Curva": s_pes[::max(1, meses // 12)]
            },
            {
                "Escenario": "Base",
                "Tasa anual": rent_base,
                "Total aportado": s_aportado[-1],
                "Valor final": s_base[-1],
                "Beneficio neto": s_base[-1] - s_aportado[-1],
                "Curva": s_base[::max(1, meses // 12)]
            },
            {
                "Escenario": "Optimista",
                "Tasa anual": rent_base + margen_banda,
                "Total aportado": s_aportado[-1],
                "Valor final": s_opt[-1],
                "Beneficio neto": s_opt[-1] - s_aportado[-1],
                "Curva": s_opt[::max(1, meses // 12)]
            }
        ])
        st.dataframe(
            df_escenarios,
            column_config={
                "Tasa anual": st.column_config.NumberColumn(format="%.1f%%"),
                "Total aportado": st.column_config.NumberColumn(format="%.0f €"),
                "Valor final": st.column_config.NumberColumn(format="%.0f €"),
                "Beneficio neto": st.column_config.NumberColumn(format="%+.0f €"),
                "Curva": st.column_config.LineChartColumn("Evolución")
            },
            use_container_width=True,
            hide_index=True
        )

    st.markdown("<div style='height: 12px;'></div>", unsafe_allow_html=True)

    with st.container(border=True):
        card_header("Curva de evolución proyectada", "Comparativa mensual entre escenarios y capital acumulado.")
        fig_fc = go.Figure()
        fig_fc.add_trace(go.Scatter(
            x=fechas, y=s_opt, mode="lines",
            line=dict(width=1.5, color=C_TEAL),
            name=f"Optimista ({rent_base + margen_banda:.1f}%)",
            hovertemplate="%{y:,.0f} €"
        ))
        fig_fc.add_trace(go.Scatter(
            x=fechas, y=s_pes, mode="lines",
            fill="tonexty", fillcolor="rgba(91, 92, 230, 0.08)",
            line=dict(width=1.5, color=C_CORAL),
            name=f"Conservador ({rent_base - margen_banda:.1f}%)",
            hovertemplate="%{y:,.0f} €"
        ))
        fig_fc.add_trace(go.Scatter(
            x=fechas, y=s_base, mode="lines",
            line=dict(width=2.5, color=C_INDIGO),
            name=f"Base ({rent_base:.1f}%)",
            hovertemplate="%{y:,.0f} €"
        ))
        fig_fc.add_trace(go.Scatter(
            x=fechas, y=s_aportado, mode="lines",
            line=dict(width=1.5, dash="dot", color="#9ca3af"),
            name="Aportado",
            hovertemplate="%{y:,.0f} €"
        ))

        fig_fc.update_layout(
            template="plotly_white",
            paper_bgcolor="#ffffff",
            plot_bgcolor="#ffffff",
            height=380,
            hovermode="x unified",
            margin=dict(l=15, r=15, t=10, b=10),
            yaxis=dict(gridcolor=C_GRID, tickformat=",.0f", tickfont=dict(color=C_MUTED, size=11)),
            xaxis=dict(showgrid=False, tickfont=dict(color=C_MUTED, size=11)),
            legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0, font=dict(size=11.5))
        )
        st.plotly_chart(fig_fc, use_container_width=True, config={"displayModeBar": False})

elif vista_activa == SECCIONES[5]:  # Base de Datos
    st.markdown('<p class="section-title">Base de datos completa</p>', unsafe_allow_html=True)
    with st.container(border=True):
        db_l, db_r = st.columns([7, 3])
        with db_l:
            card_header("Registros sincronizados de Airtable", f"{len(df)} compañías en total.")
        with db_r:
            busq = st.text_input("Buscar", placeholder="Buscar empresa...", label_visibility="collapsed", key="search_db")

        cols_limpias = [
            c for c in df.columns
            if not any(isinstance(v, list) for v in df[c].dropna().head(5))
        ]
        df_db = df[cols_limpias].copy()

        if busq:
            df_db = df_db[df_db[col_activo].str.contains(busq, case=False, na=False)]

        st.dataframe(df_db, use_container_width=True, hide_index=True, height=500)

        csv_data = df_db.to_csv(index=False).encode("utf-8")
        st.download_button(
            label="Exportar CSV",
            icon=":material/download:",
            data=csv_data,
            file_name="cartera_airtable.csv",
            mime="text/csv"
        )
