import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import requests

# -----------------------------------------------------------------------------
# 1. DISEÑO VISUAL CLARO DE ALTA LEGIBILIDAD (LIGHT FINTECH)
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
    /* Fondo principal limpio */
    .stApp {
        background-color: #f8fafc;
        color: #0f172a;
    }
    /* Tarjetas KPI de fondo blanco nítido */
    div[data-testid="stMetric"] {
        background-color: #ffffff !important;
        border: 1px solid #e2e8f0 !important;
        padding: 16px 20px !important;
        border-radius: 12px !important;
        box-shadow: 0 1px 3px rgba(0, 0, 0, 0.05), 0 1px 2px rgba(0, 0, 0, 0.03) !important;
    }
    div[data-testid="stMetricValue"] {
        font-family: 'JetBrains Mono', monospace !important;
        color: #0f172a !important;
        font-size: 1.85rem !important;
        font-weight: 700 !important;
    }
    div[data-testid="stMetricLabel"] {
        color: #475569 !important;
        font-size: 0.85rem !important;
        font-weight: 600 !important;
        text-transform: uppercase !important;
        letter-spacing: 0.5px !important;
    }
    /* Pestañas de navegación */
    .stTabs [data-baseweb="tab-list"] {
        gap: 10px;
        border-bottom: 2px solid #e2e8f0;
    }
    .stTabs [data-baseweb="tab"] {
        color: #64748b !important;
        font-weight: 600 !important;
        padding: 10px 18px !important;
        background-color: transparent !important;
    }
    .stTabs [aria-selected="true"] {
        color: #0284c7 !important;
        border-bottom: 3px solid #0284c7 !important;
    }
    /* Títulos */
    h1, h2, h3 {
        color: #0f172a !important;
        font-weight: 700 !important;
    }
</style>
""", unsafe_allow_html=True)

# -----------------------------------------------------------------------------
# 2. PANEL LATERAL (CONFIGURACIÓN Y FILTROS)
# -----------------------------------------------------------------------------
with st.sidebar:
    st.header("⚙️ Configuración")
    AIRTABLE_TOKEN = st.text_input("Airtable Access Token", type="password")
    BASE_ID = st.text_input("Base ID", value="appbIyul1xnxLGRzQ")
    TABLE_NAME = st.text_input("Table ID / Name", value="tblYgpRRf4Aizis7X")
    
    st.markdown("---")
    min_inv_filter = st.slider("Filtrar inversión mínima en gráficos (€)", 0, 1000, 50, step=25)
    
    if st.button("🔄 Recargar datos desde Airtable", use_container_width=True):
        st.cache_data.clear()

# -----------------------------------------------------------------------------
# 3. EXTRACCIÓN Y LIMPIEZA DE DATOS
# -----------------------------------------------------------------------------
def clean_numeric_cell(val):
    if isinstance(val, list):
        val = val[0] if len(val) > 0 else 0.0
    if pd.isna(val) or val is None or str(val).strip().lower() in ["nan", "none", ""]:
        return 0.0
    if isinstance(val, (int, float)):
        return float(val)
    cleaned = (
        str(val)
        .replace("€", "")
        .replace("%", "")
        .replace(",", ".")
        .replace("[", "")
        .replace("]", "")
        .replace("'", "")
        .strip()
    )
    try:
        return float(cleaned)
    except:
        return 0.0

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
    st.info("👋 Introduce tu **Airtable Access Token** en la barra lateral para sincronizar el panel.")
    st.stop()

df = df_raw.copy()

col_activo = "VALOR (Empresa)" if "VALOR (Empresa)" in df.columns else df.columns[0]
df[col_activo] = df[col_activo].astype(str).str.strip()

for c in df.columns:
    if c != col_activo:
        df[c] = df[c].apply(clean_numeric_cell)

# Consolidación contable
df["Total_Invertido"] = df.get("Total Invertido € 2025", 0) + df.get("Total Invertido € 2026", 0) + df.get("Total Invertido € OPEN", 0)
df["Total_Recuperado"] = df.get("Total Recuperado € 2025", 0) + df.get("Total Recuperado € 2026", 0)
df["P&L_Total"] = df.get("Beneficio / Pérdida Realizado 2025", 0) + df.get("Beneficio / Pérdida Realizado 2026", 0)

df["ROI_%"] = df.apply(
    lambda r: (r["P&L_Total"] / r["Total_Invertido"] * 100) if r["Total_Invertido"] > 0 else 0.0,
    axis=1
)

# -----------------------------------------------------------------------------
# 4. TARJETAS DE RENDIMIENTO CLAVE (KPIS CABECERA)
# -----------------------------------------------------------------------------
total_desplegado = df["Total_Invertido"].sum()
total_recuperado = df["Total_Recuperado"].sum()
pnl_neto = df["P&L_Total"].sum()
rentabilidad_media = (pnl_neto / total_desplegado * 100) if total_desplegado > 0 else 0.0

pos_cerradas = df[df["P&L_Total"] != 0]
win_trades = len(pos_cerradas[pos_cerradas["P&L_Total"] > 0])
total_trades = len(pos_cerradas)
win_rate = (win_trades / total_trades * 100) if total_trades > 0 else 0.0

st.title("💼 Portfolio Intelligence Terminal")

k1, k2, k3, k4, k5 = st.columns(5)
k1.metric("Capital Invertido", f"{total_desplegado:,.2f} €")
k2.metric("Capital Recuperado", f"{total_recuperado:,.2f} €")
k3.metric("P&L Realizado", f"{pnl_neto:+,.2f} €", delta=f"{pnl_neto:,.2f} €")
k4.metric("Rentabilidad Neta", f"{rentabilidad_media:+.2f}%", delta=f"{rentabilidad_media:+.2f}%")
k5.metric("Win Rate", f"{win_rate:.1f}%", help=f"{win_trades} cerradas en positivo de {total_trades}")

st.markdown("<br>", unsafe_allow_html=True)

# -----------------------------------------------------------------------------
# 5. PESTAÑAS ANALÍTICAS
# -----------------------------------------------------------------------------
tab_mapa, tab_ranking, tab_open, tab_tabla = st.tabs([
    "🗺️ Mapa de Asignación",
    "🏆 Top Ganadoras & Perdedoras",
    "🎯 Cartera Viva (OPEN)",
    "📋 Base de Datos Analítica"
])

# --- PESTAÑA 1: MAPA DE ASIGNACIÓN (TREEMAP CLARO) ---
with tab_mapa:
    st.subheader("Distribución de Capital y Rendimiento")
    st.caption("Tamaño = Volumen Invertido | Color = Resultado P&L (Verde = Ganancia / Rojo = Pérdida)")
    
    df_map = df[df["Total_Invertido"] >= min_inv_filter].copy()
    
    if not df_map.empty:
        fig_tree = px.treemap(
            df_map,
            path=[col_activo],
            values="Total_Invertido",
            color="P&L_Total",
            color_continuous_scale=["#dc2626", "#e2e8f0", "#16a34a"],
            color_continuous_midpoint=0,
            template="plotly_white"
        )
        fig_tree.data[0].textinfo = 'label+value+percent root'
        fig_tree.update_traces(
            textfont=dict(size=14, color="#0f172a"),
            hovertemplate="<b>%{label}</b><br>Invertido: %{value:,.2f} €<br>P&L: %{color:+,.2f} €<extra></extra>"
        )
        fig_tree.update_layout(
            margin=dict(t=10, l=10, r=10, b=10),
            height=580,
            paper_bgcolor="#ffffff",
            plot_bgcolor="#ffffff"
        )
        st.plotly_chart(fig_tree, use_container_width=True)
    else:
        st.info("No hay activos que superen el filtro de inversión mínima.")

# --- PESTAÑA 2: RANKINGS P&L (BARRAS CLARAS) ---
with tab_ranking:
    col_r1, col_r2 = st.columns(2)
    
    with col_r1:
        st.subheader("Top 10 Más Rentables (€)")
        top_gan = df[df["P&L_Total"] > 0].sort_values(by="P&L_Total", ascending=True).tail(10)
        if not top_gan.empty:
            fig_gan = go.Figure(go.Bar(
                x=top_gan["P&L_Total"],
                y=top_gan[col_activo],
                orientation='h',
                marker_color='#16a34a',
                text=[f"+{v:,.2f} €" for v in top_gan["P&L_Total"]],
                textposition='inside',
                insidetextfont=dict(color="#ffffff", size=12, family="JetBrains Mono")
            ))
            fig_gan.update_layout(
                template="plotly_white",
                paper_bgcolor="#ffffff",
                plot_bgcolor="#ffffff",
                height=480,
                margin=dict(l=180, r=20, t=20, b=20),
                yaxis=dict(tickfont=dict(color="#0f172a", size=12, family="Inter")),
                xaxis=dict(gridcolor="#e2e8f0", title="Beneficio Neto (€)")
            )
            st.plotly_chart(fig_gan, use_container_width=True)
            
    with col_r2:
        st.subheader("Top 10 Mayores Pérdidas (€)")
        top_perd = df[df["P&L_Total"] < 0].sort_values(by="P&L_Total", ascending=False).tail(10)
        if not top_perd.empty:
            fig_perd = go.Figure(go.Bar(
                x=top_perd["P&L_Total"],
                y=top_perd[col_activo],
                orientation='h',
                marker_color='#dc2626',
                text=[f"{v:,.2f} €" for v in top_perd["P&L_Total"]],
                textposition='inside',
                insidetextfont=dict(color="#ffffff", size=12, family="JetBrains Mono")
            ))
            fig_perd.update_layout(
                template="plotly_white",
                paper_bgcolor="#ffffff",
                plot_bgcolor="#ffffff",
                height=480,
                margin=dict(l=180, r=20, t=20, b=20),
                yaxis=dict(tickfont=dict(color="#0f172a", size=12, family="Inter")),
                xaxis=dict(gridcolor="#e2e8f0", title="Pérdida Neta (€)")
            )
            st.plotly_chart(fig_perd, use_container_width=True)

# --- PESTAÑA 3: CARTERA VIVA (SOLO ACTIVOS CON CAPITAL REAL) ---
with tab_open:
    st.subheader("Posiciones Abiertas en Mercado")
    cols_vivas = [c for c in [col_activo, "Unidades Actuales", "Total Invertido € OPEN", "Precio Medio de Compra OPEN"] if c in df.columns]
    
    # Filtro estricto: requiere que el capital en OPEN sea mayor que 0 (elimina restos de 0.01 unidades a 0 €)
    df_vivas = df[df.get("Total Invertido € OPEN", 0) > 0][cols_vivas].copy()
    
    if not df_vivas.empty:
        col_v1, col_v2 = st.columns([3, 7])
        capital_open = df_vivas["Total Invertido € OPEN"].sum() if "Total Invertido € OPEN" in df_vivas.columns else 0.0
        with col_v1:
            st.metric("Capital Activo en Mercado", f"{capital_open:,.2f} €")
            st.metric("Número de Posiciones Reales", len(df_vivas))
        with col_v2:
            st.dataframe(
                df_vivas.style.format({
                    "Total Invertido € OPEN": "{:,.2f} €",
                    "Precio Medio de Compra OPEN": "{:,.2f} €",
                    "Unidades Actuales": "{:,.2f}"
                }, na_rep="-"),
                use_container_width=True,
                height=350
            )
    else:
        st.info("No hay posiciones abiertas con capital invertido actualmente.")

# --- PESTAÑA 4: BASE DE DATOS COMPLETA ---
with tab_tabla:
    st.subheader("Base de Registros Analítica")
    busq = st.text_input("🔍 Buscar activo por nombre:", "")
    df_t = df.copy()
    if busq:
        df_t = df_t[df_t[col_activo].str.contains(busq, case=False, na=False)]
        
    cols_show = [col_activo, "Total_Invertido", "Total_Recuperado", "P&L_Total", "ROI_%"]
    cols_extra = [c for c in ["Beneficio / Pérdida Realizado 2026", "Total Invertido € 2026", "Beneficio / Pérdida Realizado 2025"] if c in df_t.columns]
    df_t = df_t[cols_show + cols_extra]
    
    st.dataframe(
        df_t.style.format({
            "Total_Invertido": "{:,.2f} €",
            "Total_Recuperado": "{:,.2f} €",
            "P&L_Total": "{:+,.2f} €",
            "ROI_%": "{:+.2f}%",
            "Beneficio / Pérdida Realizado 2026": "{:+,.2f} €",
            "Total Invertido € 2026": "{:,.2f} €",
            "Beneficio / Pérdida Realizado 2025": "{:+,.2f} €"
        }, na_rep="-"),
        use_container_width=True,
        height=480
    )
