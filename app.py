import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import requests

# -----------------------------------------------------------------------------
# 1. CONFIGURACIÓN GENERAL Y ESTILO VISUAL
# -----------------------------------------------------------------------------
st.set_page_config(
    page_title="Portfolio Terminal | Real-time Analytics",
    page_icon="⚡",
    layout="wide",
    initial_sidebar_state="expanded"
)

st.markdown("""
<style>
    /* Tarjetas de métricas estilizadas */
    div[data-testid="stMetric"] {
        background-color: rgba(255, 255, 255, 0.04);
        padding: 14px 18px;
        border-radius: 10px;
        border: 1px solid rgba(255, 255, 255, 0.08);
    }
    div[data-testid="stMetricValue"] {
        font-size: 1.85rem !important;
        font-weight: 700;
    }
    div[data-testid="stMetricLabel"] {
        font-size: 0.82rem !important;
        text-transform: uppercase;
        letter-spacing: 0.6px;
    }
    .stTabs [data-baseweb="tab-list"] {
        gap: 10px;
    }
    .stTabs [data-baseweb="tab"] {
        height: 45px;
        padding-left: 20px;
        padding-right: 20px;
        font-weight: 600;
        border-radius: 6px;
    }
</style>
""", unsafe_allow_html=True)

# -----------------------------------------------------------------------------
# 2. CONTROL LATERAL & CONEXIÓN
# -----------------------------------------------------------------------------
st.sidebar.title("⚡ Terminal Financiero")
st.sidebar.caption("Sincronización directa con Airtable")

AIRTABLE_TOKEN = st.sidebar.text_input("Airtable Access Token", type="password", help="Personal Access Token (pat...)")
BASE_ID = st.sidebar.text_input("Base ID", value="appbIyul1xnxLGRzQ")
TABLE_NAME = st.sidebar.text_input("Table ID / Name", value="tblYgpRRf4Aizis7X")

st.sidebar.markdown("---")
if st.sidebar.button("🔄 Actualizar Datos", use_container_width=True):
    st.cache_data.clear()

# -----------------------------------------------------------------------------
# 3. EXTRACCIÓN Y LIMPIEZA DE DATOS
# -----------------------------------------------------------------------------
@st.cache_data(ttl=120)
def fetch_portfolio_data(token, base, table):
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
        records.extend([r.get("fields", {}) for r in data.get("records", [])])
        offset = data.get("offset")
        if not offset:
            break
    return pd.DataFrame(records)

raw_df = fetch_portfolio_data(AIRTABLE_TOKEN, BASE_ID, TABLE_NAME)

if raw_df.empty:
    st.info("👋 Introduce tu token de Airtable en la barra lateral izquierda para cargar el panel.")
    st.stop()

df = raw_df.copy()

# Conversión y desinfección de columnas numéricas reales de la base
def clean_num(series):
    return (
        series.astype(str)
        .str.replace("€", "", regex=False)
        .str.replace("%", "", regex=False)
        .str.replace(",", "", regex=False)
        .str.strip()
        .replace("NaN", "0")
        .replace("nan", "0")
        .pipe(pd.to_numeric, errors="coerce")
        .fillna(0.0)
    )

cols_dinero = [
    "Total Invertido € 2025", "Total Recuperado € 2025", "Beneficio / Pérdida Realizado 2025",
    "Total Invertido € 2026", "Total Recuperado € 2026", "Beneficio / Pérdida Realizado 2026",
    "Total Invertido € OPEN", "Beneficio / Pérdida Realizado Global €"
]

cols_pct = ["Rentabilidad %", "Rentabilidad Global %"]
cols_unidades = ["Unidades Actuales", "Unidades Compradas OPEN"]

for col in cols_dinero + cols_pct + cols_unidades:
    if col in df.columns:
        df[col] = clean_num(df[col])
    else:
        df[col] = 0.0

col_empresa = "VALOR (Empresa)" if "VALOR (Empresa)" in df.columns else df.columns[0]
df[col_empresa] = df[col_empresa].astype(str)

# Filtro en sidebar
st.sidebar.subheader("Filtros de Análisis")
solo_con_capital = st.sidebar.checkbox("Ocultar activos sin histórico de inversión", value=True)
if solo_con_capital:
    df = df[(df["Total Invertido € 2025"] > 0) | (df["Total Invertido € 2026"] > 0) | (df["Total Invertido € OPEN"] > 0)]

# -----------------------------------------------------------------------------
# 4. DASHBOARD MULTI-PESTAÑA
# -----------------------------------------------------------------------------
tab_global, tab_2026, tab_2025, tab_open, tab_datos = st.tabs([
    "🌐 Rendimiento Global",
    "🚀 Ejercicio 2026",
    "📜 Histórico 2025",
    "💼 Posiciones Abiertas (OPEN)",
    "📋 Base de Datos Completa"
])

# -----------------------------------------------------------------------------
# PESTAÑA 1: VISIÓN GLOBAL
# -----------------------------------------------------------------------------
with tab_global:
    inv_global = df["Total Invertido € 2025"].sum() + df["Total Invertido € 2026"].sum()
    rec_global = df["Total Recuperado € 2025"].sum() + df["Total Recuperado € 2026"].sum()
    pnl_global = df["Beneficio / Pérdida Realizado Global €"].sum()
    roi_global = (pnl_global / inv_global * 100) if inv_global > 0 else 0.0
    
    # Win Rate Global
    activos_con_pnl = df[df["Beneficio / Pérdida Realizado Global €"] != 0]
    win_rate = (len(activos_con_pnl[activos_con_pnl["Beneficio / Pérdida Realizado Global €"] > 0]) / len(activos_con_pnl) * 100) if len(activos_con_pnl) > 0 else 0.0

    k1, k2, k3, k4, k5 = st.columns(5)
    k1.metric("Capital Total Desplegado", f"{inv_global:,.2f} €")
    k2.metric("Capital Total Recuperado", f"{rec_global:,.2f} €")
    k3.metric("P&L Realizado Global", f"{pnl_global:,.2f} €", delta=f"{pnl_global:,.2f} €")
    k4.metric("Rentabilidad Media", f"{roi_global:+.2f}%", delta=f"{roi_global:+.2f}%")
    k5.metric("Win Rate Histórico", f"{win_rate:.1f}%", help="% de empresas cerradas en ganancia")

    st.markdown("---")

    g1, g2 = st.columns([6, 4])
    with g1:
        st.subheader("Beneficio / Pérdida Realizado Global (€)")
        df_pnl = df.sort_values(by="Beneficio / Pérdida Realizado Global €", ascending=False)
        df_pnl["Resultado"] = df_pnl["Beneficio / Pérdida Realizado Global €"].apply(lambda x: "Ganancia" if x >= 0 else "Pérdida")

        fig_pnl_global = px.bar(
            df_pnl,
            x=col_empresa,
            y="Beneficio / Pérdida Realizado Global €",
            color="Resultado",
            color_discrete_map={"Ganancia": "#00CC96", "Pérdida": "#EF553B"},
            text_auto=".2f",
            template="plotly_dark"
        )
        fig_pnl_global.update_layout(xaxis_tickangle=-45, showlegend=False, margin=dict(t=10, b=10))
        st.plotly_chart(fig_pnl_global, use_container_width=True)

    with g2:
        st.subheader("Concentración de Inversión (Top 10)")
        df["Inv_Total_Historica"] = df["Total Invertido € 2025"] + df["Total Invertido € 2026"]
        top_inv = df.sort_values(by="Inv_Total_Historica", ascending=False).head(10)
        fig_donut = px.pie(
            top_inv,
            names=col_empresa,
            values="Inv_Total_Historica",
            hole=0.5,
            template="plotly_dark"
        )
        fig_donut.update_traces(textinfo="percent+label")
        fig_donut.update_layout(showlegend=False, margin=dict(t=10, b=10))
        st.plotly_chart(fig_donut, use_container_width=True)

    st.subheader("Mapa de Eficiencia: Inversión vs Rentabilidad")
    fig_scatter = px.scatter(
        df,
        x="Inv_Total_Historica",
        y="Rentabilidad Global %",
        size=df["Beneficio / Pérdida Realizado Global €"].abs() + 1,
        color="Beneficio / Pérdida Realizado Global €",
        color_continuous_scale="RdYlGn",
        hover_name=col_empresa,
        text=col_empresa,
        template="plotly_dark"
    )
    fig_scatter.update_traces(textposition="top center")
    st.plotly_chart(fig_scatter, use_container_width=True)

# -----------------------------------------------------------------------------
# PESTAÑA 2: EJERCICIO 2026
# -----------------------------------------------------------------------------
with tab_2026:
    df_2026 = df[(df["Total Invertido € 2026"] > 0) | (df["Total Recuperado € 2026"] > 0)].copy()
    
    inv_26 = df_2026["Total Invertido € 2026"].sum()
    rec_26 = df_2026["Total Recuperado € 2026"].sum()
    pnl_26 = df_2026["Beneficio / Pérdida Realizado 2026"].sum()
    roi_26 = (pnl_26 / inv_26 * 100) if inv_26 > 0 else 0.0

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Inversión 2026", f"{inv_26:,.2f} €")
    c2.metric("Recuperado 2026", f"{rec_26:,.2f} €")
    c3.metric("P&L Realizado 2026", f"{pnl_26:,.2f} €", delta=f"{pnl_26:,.2f} €")
    c4.metric("Rentabilidad Neta 2026", f"{roi_26:+.2f}%", delta=f"{roi_26:+.2f}%")

    st.markdown("---")
    
    col_g26_1, col_g26_2 = st.columns(2)
    with col_g26_1:
        st.subheader("P&L Cerrado en 2026 por Empresa")
        df_sorted_26 = df_2026.sort_values(by="Beneficio / Pérdida Realizado 2026", ascending=False)
        fig_bar_26 = px.bar(
            df_sorted_26,
            x=col_empresa,
            y="Beneficio / Pérdida Realizado 2026",
            color=df_sorted_26["Beneficio / Pérdida Realizado 2026"] >= 0,
            color_discrete_map={True: "#00CC96", False: "#EF553B"},
            text_auto=".2f",
            template="plotly_dark"
        )
        fig_bar_26.update_layout(showlegend=False, xaxis_tickangle=-45)
        st.plotly_chart(fig_bar_26, use_container_width=True)

    with col_g26_2:
        st.subheader("Asignación de Capital 2026")
        fig_pie_26 = px.pie(
            df_2026[df_2026["Total Invertido € 2026"] > 0],
            names=col_empresa,
            values="Total Invertido € 2026",
            hole=0.45,
            template="plotly_dark"
        )
        st.plotly_chart(fig_pie_26, use_container_width=True)

# -----------------------------------------------------------------------------
# PESTAÑA 3: HISTÓRICO 2025
# -----------------------------------------------------------------------------
with tab_2025:
    df_2025 = df[(df["Total Invertido € 2025"] > 0) | (df["Total Recuperado € 2025"] > 0)].copy()

    inv_25 = df_2025["Total Invertido € 2025"].sum()
    rec_25 = df_2025["Total Recuperado € 2025"].sum()
    pnl_25 = df_2025["Beneficio / Pérdida Realizado 2025"].sum()
    roi_25 = (pnl_25 / inv_25 * 100) if inv_25 > 0 else 0.0

    p1, p2, p3, p4 = st.columns(4)
    p1.metric("Invertido 2025", f"{inv_25:,.2f} €")
    p2.metric("Recuperado 2025", f"{rec_25:,.2f} €")
    p3.metric("P&L Realizado 2025", f"{pnl_25:,.2f} €", delta=f"{pnl_25:,.2f} €")
    p4.metric("Rentabilidad Neta 2025", f"{roi_25:+.2f}%", delta=f"{roi_25:+.2f}%")

    st.markdown("---")
    df_sorted_25 = df_2025.sort_values(by="Beneficio / Pérdida Realizado 2025", ascending=False)
    fig_bar_25 = px.bar(
        df_sorted_25,
        x=col_empresa,
        y="Beneficio / Pérdida Realizado 2025",
        color=df_sorted_25["Beneficio / Pérdida Realizado 2025"] >= 0,
        color_discrete_map={True: "#00CC96", False: "#EF553B"},
        text_auto=".2f",
        template="plotly_dark"
    )
    fig_bar_25.update_layout(showlegend=False, xaxis_tickangle=-45)
    st.plotly_chart(fig_bar_25, use_container_width=True)

# -----------------------------------------------------------------------------
# PESTAÑA 4: POSICIONES ABIERTAS (OPEN)
# -----------------------------------------------------------------------------
with tab_open:
    df_open = df[(df["Unidades Actuales"] > 0) | (df["Total Invertido € OPEN"] > 0)].copy()

    total_open_inv = df_open["Total Invertido € OPEN"].sum()
    n_posiciones = len(df_open)

    o1, o2 = st.columns(2)
    o1.metric("Capital Comprometido en Cartera Abierta", f"{total_open_inv:,.2f} €")
    o2.metric("Número de Empresas en Cartera Activa", f"{n_posiciones}")

    st.markdown("---")
    if not df_open.empty:
        fig_open = px.treemap(
            df_open,
            path=[col_empresa],
            values="Total Invertido € OPEN" if total_open_inv > 0 else "Unidades Actuales",
            title="Distribución de Posiciones Abiertas",
            template="plotly_dark"
        )
        st.plotly_chart(fig_open, use_container_width=True)

        st.dataframe(
            df_open[[col_empresa, "Unidades Actuales", "Total Invertido € OPEN"]].style.format({
                "Unidades Actuales": "{:.2f}",
                "Total Invertido € OPEN": "{:,.2f} €"
            }),
            use_container_width=True
        )
    else:
        st.info("No hay posiciones abiertas actualmente registradas.")

# -----------------------------------------------------------------------------
# PESTAÑA 5: BASE DE DATOS Y EXPORTACIÓN
# -----------------------------------------------------------------------------
with tab_datos:
    st.subheader("Registro Detallado")
    
    filtro_nombre = st.text_input("🔍 Filtrar por nombre de activo:", "")
    df_view = df.copy()
    if filtro_nombre:
        df_view = df_view[df_view[col_empresa].str.contains(filtro_nombre, case=False, na=False)]

    # Formateo automático de monedas y porcentajes
    format_map = {c: "{:,.2f} €" for c in cols_dinero}
    for c in cols_pct:
        format_map[c] = "{:+.1f}%"
    for c in cols_unidades:
        format_map[c] = "{:.2f}"

    cols_a_mostrar = [c for c in df_view.columns if not c.startswith("_") and c in format_map or c == col_empresa]

    st.dataframe(
        df_view[cols_a_mostrar].style.format(format_map, na_rep="-"),
        use_container_width=True,
        height=500
    )

    csv_data = df_view.to_csv(index=False).encode("utf-8")
    st.download_button("📥 Descargar Tabla en CSV", data=csv_data, file_name="cartera_inversiones.csv", mime="text/csv")
