import datetime
import inspect
import requests
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

# -----------------------------------------------------------------------------
# 1. CONFIGURACIÓN Y DISEÑO SAAS MODULAR (MODO CLARO DE ALTO CONTRASTE)
# -----------------------------------------------------------------------------
st.set_page_config(
    page_title="Portfolio Alpha Terminal",
    page_icon="💼",
    layout="wide",
    initial_sidebar_state="collapsed"
)

METRIC_PARAMS = inspect.signature(st.metric).parameters
HAS_SPARKLINE = "chart_data" in METRIC_PARAMS
HAS_SEGMENTED = hasattr(st, "segmented_control")

st.markdown("""
<style>
    @import url('https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@500;700&family=Inter:wght@400;500;600;700&display=swap');

    html, body, [class*="css"] {
        font-family: 'Inter', sans-serif;
    }
    .stApp {
        background-color: #f8fafc;
        color: #0f172a;
    }
    /* Tarjetas contenedoras estilo Dashboard Avanzado */
    [data-testid="stVerticalBlockBorderWrapper"] {
        background-color: #ffffff;
        border-radius: 14px !important;
        border-color: #e2e8f0 !important;
        box-shadow: 0 1px 3px rgba(15, 23, 42, 0.04);
    }
    /* Tarjetas KPI */
    div[data-testid="stMetric"] {
        background-color: #ffffff !important;
        border: 1px solid #e2e8f0 !important;
        padding: 16px 18px !important;
        border-radius: 14px !important;
        box-shadow: 0 1px 3px rgba(15, 23, 42, 0.05) !important;
    }
    div[data-testid="stMetricValue"] {
        font-family: 'JetBrains Mono', monospace !important;
        color: #0f172a !important;
        font-size: 1.65rem !important;
        font-weight: 700 !important;
    }
    div[data-testid="stMetricLabel"] {
        color: #64748b !important;
        font-size: 0.78rem !important;
        font-weight: 600 !important;
        text-transform: uppercase !important;
        letter-spacing: 0.5px !important;
    }
    h1, h2, h3 {
        color: #0f172a !important;
        font-weight: 700 !important;
        letter-spacing: -0.3px;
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
    st.header("⚙️ Control")
    if AIRTABLE_TOKEN:
        st.success("🔒 Conectado automáticamente")
    else:
        AIRTABLE_TOKEN = st.text_input("Airtable Access Token", type="password").strip()
        BASE_ID = st.text_input("Base ID", value=BASE_ID).strip()
        TABLE_NAME = st.text_input("Table ID / Name", value=TABLE_NAME).strip()
        st.markdown("---")

    if st.button("🔄 Sincronizar Airtable", use_container_width=True):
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
    st.info("👋 Abre la barra lateral izquierda (`>`) e introduce tu **Airtable Access Token** para cargar tu cartera.")
    st.stop()

df = df_raw.copy()

col_activo = find_col(df.columns, ["valor"]) or find_col(df.columns, ["empresa"]) or df.columns[0]
df[col_activo] = df[col_activo].apply(lambda x: x[0] if isinstance(x, list) and x else x).astype(str).str.strip()

# Detección dinámica de columnas contables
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

def render_kpi(container, label, value, delta=None, help_text=None, sparkline=None, chart_type="area"):
    kwargs = {"label": label, "value": value, "delta": delta, "help": help_text}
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

# -----------------------------------------------------------------------------
# 4. COMPONENTE MODULAR DE VISTAS ANALÍTICAS (GLOBAL / 2025 / 2026)
# -----------------------------------------------------------------------------
def render_vista_analisis(df_filtrado, col_inv_vals, col_rec_vals, col_pnl_vals, titulo_vista, key_prefix, columnas_extra=None):
    if df_filtrado.empty:
        st.info(f"No hay operaciones con actividad registrada para **{titulo_vista}**.")
        return

    vista = df_filtrado.copy()
    vista["_inv"] = col_inv_vals.loc[vista.index]
    vista["_rec"] = col_rec_vals.loc[vista.index]
    vista["_pnl"] = col_pnl_vals.loc[vista.index]
    vista["_roi"] = vista.apply(
        lambda r: (r["_pnl"] / r["_inv"] * 100) if r["_inv"] > 0 else 0.0,
        axis=1
    )

    total_inv = vista["_inv"].sum()
    total_rec = vista["_rec"].sum()
    total_pnl = vista["_pnl"].sum()
    rent_neta = (total_pnl / total_inv * 100) if total_inv > 0 else 0.0

    cerradas = vista[vista["_pnl"] != 0]
    ganadoras = int((cerradas["_pnl"] > 0).sum())
    total_cerradas = len(cerradas)
    win_rate = (ganadoras / total_cerradas * 100) if total_cerradas > 0 else 0.0

    # Mini-series para sparklines en las tarjetas KPI
    spark_inv = vista.sort_values("_inv", ascending=False)["_inv"].head(12).tolist()
    spark_pnl = vista["_pnl"].cumsum().tolist()
    spark_roi = vista.sort_values("_roi")["_roi"].tolist()

    # --- FILA DE KPIS ---
    k1, k2, k3, k4, k5 = st.columns(5)
    render_kpi(k1, "Capital Invertido", f"{total_inv:,.2f} €", sparkline=spark_inv, chart_type="bar")
    render_kpi(k2, "Capital Recuperado", f"{total_rec:,.2f} €")
    render_kpi(k3, "P&L Realizado", f"{total_pnl:+,.2f} €", delta=f"{total_pnl:+,.2f} €", sparkline=spark_pnl, chart_type="area")
    render_kpi(k4, "Rentabilidad Neta", f"{rent_neta:+.2f}%", delta=f"{rent_neta:+.2f}%", sparkline=spark_roi, chart_type="line")
    render_kpi(k5, "Win Rate", f"{win_rate:.1f}%", help_text=f"{ganadoras} ganadoras de {total_cerradas} cerradas")

    st.markdown("<div style='height: 12px;'></div>", unsafe_allow_html=True)

    # --- CONTROL RÁPIDO PARA MÉTRICA DE GRÁFICOS ---
    ctrl_col1, ctrl_col2 = st.columns([6, 4])
    with ctrl_col1:
        st.caption(f"Mostrando **{len(vista)} empresas** filtradas en {titulo_vista} · {ganadoras} en positivo / {total_cerradas - ganadoras} en negativo")
    with ctrl_col2:
        modo_metrica = selector_pill("Métrica gráficos", ["Ver en Euros (€)", "Ver en Rentabilidad (%)"], "Ver en Euros (€)", f"modo_{key_prefix}")

    col_y_metric = "_pnl" if modo_metrica == "Ver en Euros (€)" else "_roi"
    sufijo = "€" if modo_metrica == "Ver en Euros (€)" else "%"

    # --- GRÁFICOS EN TARJETAS CON BORDE ---
    g1, g2 = st.columns(2)

    with g1:
        with st.container(border=True):
            st.subheader(f"🏆 Top 5 Más Rentables ({sufijo})")
            top5 = vista[vista[col_y_metric] > 0].sort_values(by=col_y_metric, ascending=True).tail(5)
            if not top5.empty:
                fig_gan = go.Figure(go.Bar(
                    x=top5[col_y_metric],
                    y=top5[col_activo],
                    orientation="h",
                    marker=dict(color="#16a34a", line=dict(width=0)),
                    text=[f"+{v:,.2f} {sufijo}" for v in top5[col_y_metric]],
                    textposition="outside",
                    cliponaxis=False,
                    textfont=dict(color="#0f172a", size=12, family="JetBrains Mono"),
                    hovertemplate="<b>%{y}</b><br>Resultado: +%{x:,.2f} " + sufijo + "<extra></extra>"
                ))
                fig_gan.update_layout(
                    template="plotly_white",
                    paper_bgcolor="#ffffff",
                    plot_bgcolor="#ffffff",
                    height=350,
                    margin=dict(l=160, r=90, t=10, b=10),
                    yaxis=dict(tickfont=dict(color="#0f172a", size=12)),
                    xaxis=dict(gridcolor="#f1f5f9", title=f"Beneficio ({sufijo})", rangemode="tozero")
                )
                st.plotly_chart(fig_gan, use_container_width=True)
            else:
                st.info("No hay operaciones en positivo en esta vista.")

    with g2:
        with st.container(border=True):
            st.subheader(f"📉 Top 10 Mayores Pérdidas ({sufijo})")
            top10 = vista[vista[col_y_metric] < 0].sort_values(by=col_y_metric, ascending=False).tail(10)
            if not top10.empty:
                fig_perd = go.Figure(go.Bar(
                    x=top10[col_y_metric],
                    y=top10[col_activo],
                    orientation="h",
                    marker=dict(color="#dc2626", line=dict(width=0)),
                    text=[f"{v:,.2f} {sufijo}" for v in top10[col_y_metric]],
                    textposition="outside",
                    cliponaxis=False,
                    textfont=dict(color="#0f172a", size=12, family="JetBrains Mono"),
                    hovertemplate="<b>%{y}</b><br>Resultado: %{x:,.2f} " + sufijo + "<extra></extra>"
                ))
                fig_perd.update_layout(
                    template="plotly_white",
                    paper_bgcolor="#ffffff",
                    plot_bgcolor="#ffffff",
                    height=350,
                    margin=dict(l=160, r=20, t=10, b=10),
                    yaxis=dict(tickfont=dict(color="#0f172a", size=12)),
                    xaxis=dict(gridcolor="#f1f5f9", title=f"Pérdida ({sufijo})", autorange="reversed")
                )
                st.plotly_chart(fig_perd, use_container_width=True)
            else:
                st.info("No hay operaciones con pérdida en esta vista.")

    # --- RESUMEN VISUAL DE OPERACIONES USADAS ---
    with st.container(border=True):
        st.subheader(f"📑 Resumen de Operaciones Usadas ({len(vista)} empresas)")

        peso_pct = (vista["_inv"] / total_inv * 100) if total_inv > 0 else pd.Series(0.0, index=vista.index)
        estado_badge = vista["_pnl"].apply(lambda x: "🟢 Ganancia" if x > 0 else ("🔴 Pérdida" if x < 0 else "⚪ Neutra"))

        resumen = pd.DataFrame({
            "Empresa": vista[col_activo],
            "Estado": estado_badge,
            "Capital Invertido (€)": vista["_inv"],
            "Peso Capital (%)": peso_pct,
            "Capital Recuperado (€)": vista["_rec"],
            "P&L Realizado (€)": vista["_pnl"],
            "Rentabilidad (%)": vista["_roi"]
        })

        if columnas_extra:
            for etiqueta, col_real in columnas_extra.items():
                if col_real and col_real in vista.columns:
                    resumen[etiqueta] = vista[col_real]

        resumen = resumen.sort_values(by="P&L Realizado (€)", ascending=False)
        max_peso = max(float(resumen["Peso Capital (%)"].max()), 1.0)

        col_cfg = {
            "Capital Invertido (€)": st.column_config.NumberColumn(format="%.2f €"),
            "Peso Capital (%)": st.column_config.ProgressColumn(
                "Peso Capital",
                format="%.1f%%",
                min_value=0.0,
                max_value=max_peso
            ),
            "Capital Recuperado (€)": st.column_config.NumberColumn(format="%.2f €"),
            "P&L Realizado (€)": st.column_config.NumberColumn(format="%+.2f €"),
            "Rentabilidad (%)": st.column_config.NumberColumn(format="%+.2f %%"),
        }
        for col_name in resumen.columns:
            if "Unidades" in col_name:
                col_cfg[col_name] = st.column_config.NumberColumn(format="%.2f")

        st.dataframe(
            resumen,
            column_config=col_cfg,
            use_container_width=True,
            hide_index=True,
            height=400
        )

# -----------------------------------------------------------------------------
# 5. CABECERA Y MENÚ SUPERIOR TIPO PILLS / SEGMENTED CONTROL
# -----------------------------------------------------------------------------
h_col1, h_col2 = st.columns([7, 3])
with h_col1:
    st.title("💼 Portfolio Intelligence Terminal")
with h_col2:
    st.markdown("<div style='height: 14px;'></div>", unsafe_allow_html=True)
    if st.button("🔄 Actualizar datos", use_container_width=True):
        st.cache_data.clear()
        st.rerun()

SECCIONES = [
    "🌍 Inversión Global",
    "📅 Ejercicio 2025",
    "🚀 Ejercicio 2026",
    "🎯 Cartera Viva (OPEN)",
    "🔮 Proyección",
    "📋 Base de Datos"
]

vista_activa = selector_pill("Menú Principal", SECCIONES, SECCIONES[0], "nav_principal")
st.markdown("<div style='height: 8px;'></div>", unsafe_allow_html=True)

# -----------------------------------------------------------------------------
# 6. RENDERIZADO SEGÚN LA VISTA SELECCIONADA
# -----------------------------------------------------------------------------
if vista_activa == "🌍 Inversión Global":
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
        columnas_extra={"P&L 2025 (€)": c_pnl_25, "P&L 2026 (€)": c_pnl_26}
    )

elif vista_activa == "📅 Ejercicio 2025":
    inv_25 = get_num_series(df, c_inv_25)
    rec_25 = get_num_series(df, c_rec_25)
    pnl_25 = get_num_series(df, c_pnl_25)
    ucomp_25 = get_num_series(df, c_ucomp_25)
    uvend_25 = get_num_series(df, c_uvend_25)

    solo_ambas_25 = st.toggle(
        "Exigir compras Y ventas realizadas dentro de 2025",
        value=False,
        key="tgl_2025"
    )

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
        columnas_extra={"Unidades Compradas 2025": c_ucomp_25, "Unidades Vendidas 2025": c_uvend_25}
    )

elif vista_activa == "🚀 Ejercicio 2026":
    inv_26 = get_num_series(df, c_inv_26)
    rec_26 = get_num_series(df, c_rec_26)
    pnl_26 = get_num_series(df, c_pnl_26)
    ucomp_26 = get_num_series(df, c_ucomp_26)
    uvend_26 = get_num_series(df, c_uvend_26)

    solo_ambas_26 = st.toggle(
        "Exigir compras Y ventas realizadas dentro de 2026",
        value=False,
        key="tgl_2026"
    )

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
        columnas_extra={"Unidades Compradas 2026": c_ucomp_26, "Unidades Vendidas 2026": c_uvend_26}
    )

elif vista_activa == "🎯 Cartera Viva (OPEN)":
    inv_open = get_num_series(df, c_inv_open)
    cols_vivas = [c for c in [col_activo, c_u_actual, c_inv_open, c_pm_open] if c and c in df.columns]
    df_vivas = df[inv_open > 0][cols_vivas].copy()

    if not df_vivas.empty:
        df_vivas = df_vivas.sort_values(by=c_inv_open, ascending=False)
        capital_open = float(df_vivas[c_inv_open].sum())
        posicion_media = capital_open / len(df_vivas)
        mayor_pos = df_vivas.iloc[0][col_activo]
        mayor_peso = float(df_vivas.iloc[0][c_inv_open] / capital_open * 100)

        o1, o2, o3, o4 = st.columns(4)
        render_kpi(o1, "Capital Activo (OPEN)", f"{capital_open:,.2f} €", sparkline=df_vivas[c_inv_open].tolist(), chart_type="bar")
        render_kpi(o2, "Posiciones Reales", f"{len(df_vivas)}")
        render_kpi(o3, "Tamaño Medio Posición", f"{posicion_media:,.2f} €")
        render_kpi(o4, "Mayor Exposición", mayor_pos, delta=f"{mayor_peso:.1f}% del OPEN")

        st.markdown("<div style='height: 12px;'></div>", unsafe_allow_html=True)

        df_vivas["Peso OPEN (%)"] = (df_vivas[c_inv_open] / capital_open * 100)
        max_p_open = max(float(df_vivas["Peso OPEN (%)"].max()), 1.0)

        with st.container(border=True):
            st.subheader("Posiciones Abiertas en Mercado")
            cfg_open = {
                "Peso OPEN (%)": st.column_config.ProgressColumn(
                    "Peso en Cartera",
                    format="%.1f%%",
                    min_value=0.0,
                    max_value=max_p_open
                )
            }
            if c_inv_open:
                cfg_open[c_inv_open] = st.column_config.NumberColumn("Invertido OPEN (€)", format="%.2f €")
            if c_pm_open:
                cfg_open[c_pm_open] = st.column_config.NumberColumn("Precio Medio OPEN (€)", format="%.2f €")
            if c_u_actual:
                cfg_open[c_u_actual] = st.column_config.NumberColumn("Unidades Actuales", format="%.2f")

            st.dataframe(
                df_vivas,
                column_config=cfg_open,
                use_container_width=True,
                hide_index=True,
                height=440
            )
    else:
        st.info("No hay posiciones abiertas con capital invertido actualmente.")

elif vista_activa == "🔮 Proyección":
    # Punto de partida real tomado de tu cartera OPEN (o 10.000 € si está vacía)
    cap_open_actual = float(get_num_series(df, c_inv_open).sum())
    cap_default = round(cap_open_actual, 2) if cap_open_actual > 0 else 10000.0

    with st.container(border=True):
        st.subheader("⚙️ Parámetros de Simulación (What-If)")
        p1, p2, p3, p4, p5 = st.columns(5)
        cap_inicial = p1.number_input("Capital Inicial (€)", min_value=0.0, value=cap_default, step=500.0)
        aportacion_mes = p2.number_input("Aportación Mensual (€)", min_value=0.0, value=300.0, step=50.0)
        horizonte_anos = p3.slider("Horizonte (Años)", min_value=1, max_value=15, value=5)
        rent_base = p4.slider("Rentabilidad Anual Base (%)", min_value=0.0, max_value=35.0, value=12.0, step=0.5)
        margen_banda = p5.slider("Banda Escenarios (±%)", min_value=2.0, max_value=15.0, value=5.0, step=1.0)

    # Cálculo mes a mes para 3 escenarios + capital aportado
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

    st.markdown("<div style='height: 10px;'></div>", unsafe_allow_html=True)

    f1, f2, f3, f4 = st.columns(4)
    render_kpi(f1, f"Capital Base (Año {horizonte_anos})", f"{s_base[-1]:,.0f} €", delta=f"+{roi_proy:.1f}% sobre aportado", sparkline=s_base[::max(1, meses // 15)], chart_type="area")
    render_kpi(f2, "Total Aportado", f"{s_aportado[-1]:,.0f} €")
    render_kpi(f3, "Beneficio Compuesto Base", f"+{beneficio_proy:,.0f} €", delta=f"{rent_base:.1f}% anual")
    render_kpi(f4, "Rango Pesimista / Optimista", f"{s_pes[-1]:,.0f} €", delta=f"Hasta {s_opt[-1]:,.0f} €")

    st.markdown("<div style='height: 12px;'></div>", unsafe_allow_html=True)

    with st.container(border=True):
        st.subheader("📈 Curva de Proyección con Banda de Escenarios")
        fig_fc = go.Figure()

        # Límite superior (Optimista)
        fig_fc.add_trace(go.Scatter(
            x=fechas,
            y=s_opt,
            mode="lines",
            line=dict(width=1, color="rgba(22, 163, 74, 0.45)"),
            name=f"Optimista ({rent_base + margen_banda:.1f}%)",
            hovertemplate="%{y:,.0f} €"
        ))
        # Límite inferior (Pesimista) con relleno sombreado hasta Optimista
        fig_fc.add_trace(go.Scatter(
            x=fechas,
            y=s_pes,
            mode="lines",
            fill="tonexty",
            fillcolor="rgba(2, 132, 199, 0.12)",
            line=dict(width=1, color="rgba(220, 38, 38, 0.45)"),
            name=f"Pesimista ({rent_base - margen_banda:.1f}%)",
            hovertemplate="%{y:,.0f} €"
        ))
        # Escenario Base
        fig_fc.add_trace(go.Scatter(
            x=fechas,
            y=s_base,
            mode="lines",
            line=dict(width=3, color="#0284c7"),
            name=f"Escenario Base ({rent_base:.1f}%)",
            hovertemplate="%{y:,.0f} €"
        ))
        # Capital Aportado
        fig_fc.add_trace(go.Scatter(
            x=fechas,
            y=s_aportado,
            mode="lines",
            line=dict(width=2, dash="dot", color="#64748b"),
            name="Capital Aportado",
            hovertemplate="%{y:,.0f} €"
        ))

        fig_fc.update_layout(
            template="plotly_white",
            paper_bgcolor="#ffffff",
            plot_bgcolor="#ffffff",
            height=420,
            hovermode="x unified",
            margin=dict(l=20, r=20, t=15, b=20),
            yaxis=dict(gridcolor="#f1f5f9", title="Valor de Cartera (€)", tickformat=",.0f"),
            xaxis=dict(gridcolor="#f1f5f9"),
            legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1)
        )
        st.plotly_chart(fig_fc, use_container_width=True)

    with st.container(border=True):
        st.subheader("🗓️ Desglose Anual Proyectado")
        filas_anuales = []
        for yr in range(1, horizonte_anos + 1):
            idx = yr * 12
            filas_anuales.append({
                "Año": hoy.year + yr,
                "Total Aportado (€)": s_aportado[idx],
                "Pesimista (€)": s_pes[idx],
                "Escenario Base (€)": s_base[idx],
                "Optimista (€)": s_opt[idx],
                "Beneficio Base (€)": s_base[idx] - s_aportado[idx]
            })
        df_fc_yr = pd.DataFrame(filas_anuales)
        st.dataframe(
            df_fc_yr,
            column_config={
                "Año": st.column_config.NumberColumn(format="%d"),
                "Total Aportado (€)": st.column_config.NumberColumn(format="%.0f €"),
                "Pesimista (€)": st.column_config.NumberColumn(format="%.0f €"),
                "Escenario Base (€)": st.column_config.NumberColumn(format="%.0f €"),
                "Optimista (€)": st.column_config.NumberColumn(format="%.0f €"),
                "Beneficio Base (€)": st.column_config.NumberColumn(format="%+.0f €"),
            },
            use_container_width=True,
            hide_index=True
        )

elif vista_activa == "📋 Base de Datos":
    with st.container(border=True):
        st.subheader("Base de Datos Completa")
        busq = st.text_input("🔍 Buscar empresa:", "")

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
            label="📥 Descargar tabla completa (CSV)",
            data=csv_data,
            file_name="cartera_airtable.csv",
            mime="text/csv"
        )
