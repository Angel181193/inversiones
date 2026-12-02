import streamlit as st
import pandas as pd
import plotly.graph_objects as go
import requests

# -----------------------------------------------------------------------------
# 1. CONFIGURACIÓN Y DISEÑO CLARO DE ALTO CONTRASTE
# -----------------------------------------------------------------------------
st.set_page_config(
    page_title="Portfolio Alpha Terminal",
    page_icon="💼",
    layout="wide",
    initial_sidebar_state="collapsed"
)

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
    /* Tarjetas KPI */
    div[data-testid="stMetric"] {
        background-color: #ffffff !important;
        border: 1px solid #e2e8f0 !important;
        padding: 16px 20px !important;
        border-radius: 12px !important;
        box-shadow: 0 1px 3px rgba(0, 0, 0, 0.05) !important;
    }
    div[data-testid="stMetricValue"] {
        font-family: 'JetBrains Mono', monospace !important;
        color: #0f172a !important;
        font-size: 1.75rem !important;
        font-weight: 700 !important;
    }
    div[data-testid="stMetricLabel"] {
        color: #475569 !important;
        font-size: 0.80rem !important;
        font-weight: 600 !important;
        text-transform: uppercase !important;
        letter-spacing: 0.5px !important;
    }
    /* Menú superior de pestañas */
    .stTabs [data-baseweb="tab-list"] {
        gap: 8px;
        border-bottom: 2px solid #e2e8f0;
        margin-bottom: 16px;
    }
    .stTabs [data-baseweb="tab"] {
        color: #64748b !important;
        font-weight: 600 !important;
        padding: 10px 18px !important;
        background-color: transparent !important;
        font-size: 0.95rem !important;
    }
    .stTabs [aria-selected="true"] {
        color: #0284c7 !important;
        border-bottom: 3px solid #0284c7 !important;
    }
    h1, h2, h3 {
        color: #0f172a !important;
        font-weight: 700 !important;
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

    if st.button("🔄 Recargar datos desde Airtable", use_container_width=True):
        st.cache_data.clear()
        st.rerun()
# -----------------------------------------------------------------------------
# 3. EXTRACCIÓN Y LIMPIEZA ROBUSTA DE DATOS
# -----------------------------------------------------------------------------
def clean_numeric_cell(val):
    """Convierte valores de Airtable (listas, dicts NaN, monedas US/EU) a float."""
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

    # Gestión inteligente de separadores decimales y de miles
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
    """Localiza una columna en Airtable ignorando mayúsculas o símbolos extra."""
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

# Identificar columna principal de empresa
col_activo = find_col(df.columns, ["valor"]) or find_col(df.columns, ["empresa"]) or df.columns[0]
df[col_activo] = df[col_activo].apply(lambda x: x[0] if isinstance(x, list) and x else x).astype(str).str.strip()

# Identificar columnas clave dinámicamente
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
c_roi_global = find_col(df.columns, ["rentabilidad", "global"])

c_inv_open = find_col(df.columns, ["invertido", "open"])
c_pm_open = find_col(df.columns, ["precio", "open"])
c_u_actual = find_col(df.columns, ["unidades", "actual"])
c_ucomp_open = find_col(df.columns, ["unidades", "comprad", "open"])

# Guardar máscara de filas que realmente tienen dato informado en P&L Global antes de rellenar nulos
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

# Convertir todas las columnas numéricas (excepto texto como empresa o ISIN)
cols_texto = {col_activo}
for col in df.columns:
    if any(k in col.lower() for k in ["isin", "ticker", "estado", "sector", "notas", "nombre"]):
        cols_texto.add(col)

for col in df.columns:
    if col not in cols_texto:
        # Descartar columnas que son enlaces internos de Airtable ['rec...']
        muestra = df[col].dropna().head(5).tolist()
        es_enlace_rec = any(isinstance(v, list) and len(v) > 0 and isinstance(v[0], str) and v[0].startswith("rec") for v in muestra)
        if not es_enlace_rec:
            df[col] = df[col].apply(clean_numeric_cell)

def get_num_series(dataframe, col_name):
    if col_name and col_name in dataframe.columns:
        return dataframe[col_name].astype(float)
    return pd.Series(0.0, index=dataframe.index)

# -----------------------------------------------------------------------------
# 4. COMPONENTE REUTILIZABLE PARA VISTAS DE ANÁLISIS (GLOBAL, 2025, 2026)
# -----------------------------------------------------------------------------
def render_vista_analisis(df_filtrado, col_inv_vals, col_rec_vals, col_pnl_vals, titulo_vista, columnas_extra=None):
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

    # --- KPIs ---
    total_inv = vista["_inv"].sum()
    total_rec = vista["_rec"].sum()
    total_pnl = vista["_pnl"].sum()
    rent_neta = (total_pnl / total_inv * 100) if total_inv > 0 else 0.0

    cerradas = vista[vista["_pnl"] != 0]
    ganadoras = int((cerradas["_pnl"] > 0).sum())
    total_cerradas = len(cerradas)
    win_rate = (ganadoras / total_cerradas * 100) if total_cerradas > 0 else 0.0

    k1, k2, k3, k4, k5 = st.columns(5)
    k1.metric("Capital Invertido", f"{total_inv:,.2f} €")
    k2.metric("Capital Recuperado", f"{total_rec:,.2f} €")
    k3.metric("P&L Realizado", f"{total_pnl:+,.2f} €", delta=f"{total_pnl:+,.2f} €")
    k4.metric("Rentabilidad Neta", f"{rent_neta:+.2f}%", delta=f"{rent_neta:+.2f}%")
    k5.metric("Win Rate", f"{win_rate:.1f}%", help=f"{ganadoras} ganadoras de {total_cerradas} operaciones con resultado")

    st.markdown("<br>", unsafe_allow_html=True)

    # --- GRÁFICOS: TOP 5 MÁS RENTABLES Y TOP 10 PÉRDIDAS ---
    g1, g2 = st.columns(2)

    with g1:
        st.subheader("🏆 Top 5 Más Rentables (€)")
        top5 = vista[vista["_pnl"] > 0].sort_values(by="_pnl", ascending=True).tail(5)
        if not top5.empty:
            fig_gan = go.Figure(go.Bar(
                x=top5["_pnl"],
                y=top5[col_activo],
                orientation="h",
                marker_color="#16a34a",
                text=[f"+{v:,.2f} €" for v in top5["_pnl"]],
                textposition="outside",
                cliponaxis=False,
                textfont=dict(color="#0f172a", size=12, family="JetBrains Mono"),
                hovertemplate="<b>%{y}</b><br>Beneficio: +%{x:,.2f} €<extra></extra>"
            ))
            fig_gan.update_layout(
                template="plotly_white",
                paper_bgcolor="#ffffff",
                plot_bgcolor="#ffffff",
                height=380,
                margin=dict(l=170, r=90, t=15, b=20),
                yaxis=dict(tickfont=dict(color="#0f172a", size=12)),
                xaxis=dict(gridcolor="#e2e8f0", title="Beneficio (€)", rangemode="tozero")
            )
            st.plotly_chart(fig_gan, use_container_width=True)
        else:
            st.info("No hay operaciones con beneficio positivo en este periodo.")

    with g2:
        st.subheader("📉 Top 10 Mayores Pérdidas (€)")
        top10 = vista[vista["_pnl"] < 0].sort_values(by="_pnl", ascending=False).tail(10)
        if not top10.empty:
            fig_perd = go.Figure(go.Bar(
                x=top10["_pnl"],
                y=top10[col_activo],
                orientation="h",
                marker_color="#dc2626",
                text=[f"{v:,.2f} €" for v in top10["_pnl"]],
                textposition="outside",
                cliponaxis=False,
                textfont=dict(color="#0f172a", size=12, family="JetBrains Mono"),
                hovertemplate="<b>%{y}</b><br>Pérdida: %{x:,.2f} €<extra></extra>"
            ))
            fig_perd.update_layout(
                template="plotly_white",
                paper_bgcolor="#ffffff",
                plot_bgcolor="#ffffff",
                height=380,
                margin=dict(l=170, r=20, t=15, b=20),
                yaxis=dict(tickfont=dict(color="#0f172a", size=12)),
                xaxis=dict(gridcolor="#e2e8f0", title="Pérdida (€)", autorange="reversed")
            )
            st.plotly_chart(fig_perd, use_container_width=True)
        else:
            st.info("No hay operaciones con pérdidas registradas en este periodo.")

    # --- RESUMEN DE LAS OPERACIONES USADAS ---
    st.markdown("---")
    st.subheader(f"📑 Resumen de Operaciones Usadas ({len(vista)} empresas)")

    resumen = pd.DataFrame({
        "Empresa": vista[col_activo],
        "Capital Invertido (€)": vista["_inv"],
        "Capital Recuperado (€)": vista["_rec"],
        "P&L Realizado (€)": vista["_pnl"],
        "Rentabilidad (%)": vista["_roi"]
    })

    if columnas_extra:
        for etiqueta, col_real in columnas_extra.items():
            if col_real and col_real in vista.columns:
                resumen[etiqueta] = vista[col_real]

    resumen = resumen.sort_values(by="P&L Realizado (€)", ascending=False)

    col_cfg = {
        "Capital Invertido (€)": st.column_config.NumberColumn(format="%.2f €"),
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
# 5. ENCABEZADO Y MENÚ PRINCIPAL DE VISTAS
# -----------------------------------------------------------------------------
st.title("💼 Portfolio Intelligence Terminal")

tab_global, tab_2025, tab_2026, tab_open, tab_db = st.tabs([
    "🌍 Inversión Global",
    "📅 Ejercicio 2025",
    "🚀 Ejercicio 2026",
    "🎯 Cartera Viva (OPEN)",
    "📋 Base de Datos"
])

# --- VISTA 1: INVERSIÓN GLOBAL ---
with tab_global:
    inv_global = get_num_series(df, c_inv_25) + get_num_series(df, c_inv_26)
    rec_global = get_num_series(df, c_rec_25) + get_num_series(df, c_rec_26)
    pnl_global = get_num_series(df, c_pnl_global) if c_pnl_global else (get_num_series(df, c_pnl_25) + get_num_series(df, c_pnl_26))

    # Todas las empresas que tienen datos de Beneficio/Pérdida Realizado Global
    mask_global = raw_global_valid & (pnl_global != 0)
    if not mask_global.any():
        mask_global = pnl_global != 0

    render_vista_analisis(
        df[mask_global],
        inv_global,
        rec_global,
        pnl_global,
        "Inversión Global",
        columnas_extra={
            "P&L 2025 (€)": c_pnl_25,
            "P&L 2026 (€)": c_pnl_26
        }
    )

# --- VISTA 2: EJERCICIO 2025 ---
with tab_2025:
    inv_25 = get_num_series(df, c_inv_25)
    rec_25 = get_num_series(df, c_rec_25)
    pnl_25 = get_num_series(df, c_pnl_25)
    ucomp_25 = get_num_series(df, c_ucomp_25)
    uvend_25 = get_num_series(df, c_uvend_25)

    solo_ambas_25 = st.checkbox(
        "Filtrar estrictamente por compras Y ventas realizadas dentro de 2025",
        value=False,
        key="chk_2025"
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
        columnas_extra={
            "Unidades Compradas 2025": c_ucomp_25,
            "Unidades Vendidas 2025": c_uvend_25
        }
    )

# --- VISTA 3: EJERCICIO 2026 ---
with tab_2026:
    inv_26 = get_num_series(df, c_inv_26)
    rec_26 = get_num_series(df, c_rec_26)
    pnl_26 = get_num_series(df, c_pnl_26)
    ucomp_26 = get_num_series(df, c_ucomp_26)
    uvend_26 = get_num_series(df, c_uvend_26)

    solo_ambas_26 = st.checkbox(
        "Filtrar estrictamente por compras Y ventas realizadas dentro de 2026",
        value=False,
        key="chk_2026"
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
        columnas_extra={
            "Unidades Compradas 2026": c_ucomp_26,
            "Unidades Vendidas 2026": c_uvend_26
        }
    )

# --- VISTA 4: CARTERA VIVA (OPEN) ---
with tab_open:
    st.subheader("Posiciones Abiertas en Mercado")
    inv_open = get_num_series(df, c_inv_open)
    cols_vivas = [c for c in [col_activo, c_u_actual, c_inv_open, c_pm_open] if c and c in df.columns]
    df_vivas = df[inv_open > 0][cols_vivas].copy()

    if not df_vivas.empty:
        df_vivas = df_vivas.sort_values(by=c_inv_open, ascending=False)
        col_v1, col_v2 = st.columns([3, 7])
        capital_open = df_vivas[c_inv_open].sum()

        with col_v1:
            st.metric("Capital Activo en Mercado", f"{capital_open:,.2f} €")
            st.metric("Posiciones Abiertas Reales", len(df_vivas))

        with col_v2:
            cfg_open = {}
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
                height=420
            )
    else:
        st.info("No hay posiciones abiertas con capital invertido actualmente.")

# --- VISTA 5: BASE DE DATOS COMPLETA ---
with tab_db:
    st.subheader("Base de Datos Completa")
    busq = st.text_input("🔍 Buscar empresa:", "")

    # Excluir columnas de enlaces internos 'rec...'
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
