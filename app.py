import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import requests

# -----------------------------------------------------------------------------
# 1. CONFIGURACIÓN VISUAL (ESTILO TERMINAL PROFESIONAL)
# -----------------------------------------------------------------------------
st.set_page_config(
    page_title="Portfolio Alpha Terminal",
    page_icon="⚡",
    layout="wide",
    initial_sidebar_state="collapsed"
)

# Paleta oscura refinada (Dark Slate / FinTech)
st.markdown("""
<style>
    @import url('https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@400;600;700&family=Inter:wght@400;500;600;700&display=swap');
    
    html, body, [class*="css"] {
        font-family: 'Inter', sans-serif;
    }
    .stApp {
        background-color: #0d1117;
        color: #e6edf3;
    }
    /* Tarjetas de Métricas KPI */
    div[data-testid="stMetric"] {
        background: #161b22;
        border: 1px solid #30363d;
        padding: 18px 22px;
        border-radius: 10px;
        box-shadow: 0 4px 14px rgba(0,0,0,0.25);
    }
    div[data-testid="stMetricValue"] {
        font-family: 'JetBrains Mono', monospace;
        font-size: 1.85rem !important;
        font-weight: 700;
        letter-spacing: -0.5px;
    }
    div[data-testid="stMetricLabel"] {
        color: #8b949e;
        font-size: 0.82rem;
        font-weight: 600;
        text-transform: uppercase;
        letter-spacing: 0.7px;
    }
    /* Pestañas */
    .stTabs [data-baseweb="tab-list"] {
        gap: 12px;
        border-bottom: 1px solid #30363d;
        padding-bottom: 2px;
    }
    .stTabs [data-baseweb="tab"] {
        background: transparent;
        border: none;
        color: #8b949e;
        font-weight: 600;
        padding: 10px 16px;
    }
    .stTabs [aria-selected="true"] {
        color: #58a6ff !important;
        border-bottom: 3px solid #58a6ff !important;
    }
</style>
""", unsafe_allow_html=True)

# -----------------------------------------------------------------------------
# 2. PANEL LATERAL DE CONFIGURACIÓN
# -----------------------------------------------------------------------------
with st.sidebar:
    st.header("⚙️ Configuración")
    AIRTABLE_TOKEN = st.text_input("Airtable Access Token", type="password")
    BASE_ID = st.text_input("Base ID", value="appbIyul1xnxLGRzQ")
    TABLE_NAME = st.text_input("Table ID / Name", value="tblYgpRRf4Aizis7X")
    
    if st.button("🔄 Forzar Recarga de Datos", use_container_width=True):
        st.cache_data.clear()

# -----------------------------------------------------------------------------
# 3. EXTRACCIÓN Y LIMPIEZA RIGUROSA DE DATOS
# -----------------------------------------------------------------------------
def clean_numeric_cell(val):
    """Limpia listas, strings con símbolos monetarios y nulos de Airtable."""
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
    st.info("👋 Introduce tu **Airtable Access Token** en la barra lateral izquierda para cargar tu cartera.")
    st.stop()

df = df_raw.copy()

# Nombre de la columna de activo
col_activo = "VALOR (Empresa)" if "VALOR (Empresa)" in df.columns else df.columns[0]
df[col_activo] = df[col_activo].astype(str)

# Limpieza exhaustiva de todas las columnas numéricas
for c in df.columns:
    if c != col_activo:
        df[c] = df[c].apply(clean_numeric_cell)

# Cálculo de totales globales fiables
df["Total_Invertido_Global"] = df.get("Total Invertido € 2025", 0) + df.get("Total Invertido € 2026", 0) + df.get("Total Invertido € OPEN", 0)
df["Total_Recuperado_Global"] = df.get("Total Recuperado € 2025", 0) + df.get("Total Recuperado € 2026", 0)

# Si el campo de P&L Global viene a cero de Airtable, lo calculamos por suma de ejercicios
df["P&L_Realizado_Calc"] = df.get("Beneficio / Pérdida Realizado 2025", 0) + df.get("Beneficio / Pérdida Realizado 2026", 0)
if "Beneficio / Pérdida Realizado Global €" in df.columns and df["Beneficio / Pérdida Realizado Global €"].sum() != 0:
    df["P&L_Final_Global"] = df["Beneficio / Pérdida Realizado Global €"]
else:
    df["P&L_Final_Global"] = df["P&L_Realizado_Calc"]

# Rentabilidad calculada por posición
df["ROI_Posicion_%"] = df.apply(
    lambda r: (r["P&L_Final_Global"] / r["Total_Invertido_Global"] * 100) if r["Total_Invertido_Global"] > 0 else 0.0,
    axis=1
)

# -----------------------------------------------------------------------------
# 4. TARJETAS DE RENDIMIENTO CLAVE (KPIS CABECERA)
# -----------------------------------------------------------------------------
total_desplegado = df["Total_Invertido_Global"].sum()
total_recuperado = df["Total_Recuperado_Global"].sum()
pnl_global = df["P&L_Final_Global"].sum()
rentabilidad_ponderada = (pnl_global / total_desplegado * 100) if total_desplegado > 0 else 0.0

pos_cerradas = df[df["P&L_Final_Global"] != 0]
win_trades = len(pos_cerradas[pos_cerradas["P&L_Final_Global"] > 0])
total_trades = len(pos_cerradas)
win_rate = (win_trades / total_trades * 100) if total_trades > 0 else 0.0

st.title("💼 Portfolio Intelligence Terminal")

k1, k2, k3, k4, k5 = st.columns(5)
k1.metric("Capital Desplegado", f"{total_desplegado:,.2f} €")
k2.metric("Capital Recuperado", f"{total_recuperado:,.2f} €")
k3.metric("P&L Realizado Global", f"{pnl_global:+,.2f} €", delta=f"{pnl_global:,.2f} €")
k4.metric("Rentabilidad Ponderada", f"{rentabilidad_ponderada:+.2f}%", delta=f"{rentabilidad_ponderada:+.2f}%")
k5.metric("Win Rate Histórico", f"{win_rate:.1f}%", help=f"{win_trades} ganadoras de {total_trades} cerradas")

st.markdown("<br>", unsafe_allow_html=True)

# -----------------------------------------------------------------------------
# 5. PESTAÑAS ANALÍTICAS
# -----------------------------------------------------------------------------
tab1, tab2, tab3, tab4 = st.tabs([
    "📈 Rendimiento Global",
    "⚡ Ejercicio 2026",
    "🎯 Posiciones Abiertas (OPEN)",
    "📋 Base de Datos"
])

# ------------------- TAB 1: RENDIMIENTO GLOBAL -------------------
with tab1:
    col_g1, col_g2 = st.columns([6, 4])
    
    with col_g1:
        st.subheader("Top 10 Ganadoras vs Top 10 Perdedoras")
        # Filtrar y ordenar
        pnl_df = df[df["P&L_Final_Global"] != 0].sort_values(by="P&L_Final_Global", ascending=True)
        
        # Tomar los 10 peores y los 10 mejores
        top_ganadoras = pnl_df.tail(10)
        top_perdedoras = pnl_df.head(10)
        df_ranking = pd.concat([top_perdedoras, top_ganadoras]).drop_duplicates()
        df_ranking["Color"] = df_ranking["P&L_Final_Global"].apply(lambda x: "#238636" if x >= 0 else "#da3633")
        
        fig_bars = go.Figure()
        fig_bars.add_trace(go.Bar(
            y=df_ranking[col_activo],
            x=df_ranking["P&L_Final_Global"],
            orientation='h',
            marker=dict(color=df_ranking["Color"]),
            hovertemplate="<b>%{y}</b><br>P&L: %{x:,.2f} €<extra></extra>"
        ))
        fig_bars.update_layout(
            template="plotly_dark",
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
            height=460,
            margin=dict(l=10, r=20, t=10, b=10),
            xaxis=dict(gridcolor="#21262d", zerolinecolor="#30363d", title="Euros (€)"),
            yaxis=dict(gridcolor="rgba(0,0,0,0)")
        )
        st.plotly_chart(fig_bars, use_container_width=True)

    with col_g2:
        st.subheader("Asignación de Capital (Top 7 + Otros)")
        # Evitar el gráfico de código de barras agrupando los activos pequeños
        df_inv = df[df["Total_Invertido_Global"] > 0].sort_values(by="Total_Invertido_Global", ascending=False)
        top_7 = df_inv.head(7)
        otros_sum = df_inv.iloc[7:]["Total_Invertido_Global"].sum()
        
        pie_labels = list(top_7[col_activo]) + (["Otros Activos"] if otros_sum > 0 else [])
        pie_values = list(top_7["Total_Invertido_Global"]) + ([otros_sum] if otros_sum > 0 else [])
        
        fig_donut = go.Figure(data=[go.Pie(
            labels=pie_labels,
            values=pie_values,
            hole=0.6,
            textinfo="percent",
            hovertemplate="<b>%{label}</b><br>Invertido: %{value:,.2f} €<br>%{percent}<extra></extra>",
            marker=dict(colors=["#58a6ff", "#3fb950", "#d29922", "#f778ba", "#bc8cff", "#2ea043", "#79c0ff", "#484f58"])
        )])
        fig_donut.update_layout(
            template="plotly_dark",
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
            height=460,
            margin=dict(l=10, r=10, t=10, b=10),
            legend=dict(orientation="v", x=1.05, y=0.5)
        )
        st.plotly_chart(fig_donut, use_container_width=True)

    st.markdown("---")
    st.subheader("Matriz de Eficiencia: Retorno (%) vs Capital Desplegado (€)")
    st.caption("Pasa el cursor sobre los círculos para ver el detalle de cada compañía.")
    
    df_scatter = df[df["Total_Invertido_Global"] > 50].copy()
    fig_scatter = px.scatter(
        df_scatter,
        x="Total_Invertido_Global",
        y="ROI_Posicion_%",
        size="Total_Invertido_Global",
        color="P&L_Final_Global",
        color_continuous_scale=["#da3633", "#d29922", "#238636"],
        hover_name=col_activo,
        hover_data={"Total_Invertido_Global": ":,.2f €", "P&L_Final_Global": ":,.2f €", "ROI_Posicion_%": ":.2f%"},
        template="plotly_dark"
    )
    fig_scatter.update_layout(
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        height=400,
        margin=dict(l=10, r=10, t=20, b=20),
        xaxis=dict(gridcolor="#21262d", title="Capital Total Invertido (€)"),
        yaxis=dict(gridcolor="#21262d", zerolinecolor="#30363d", title="Rentabilidad de la Posición (%)")
    )
    st.plotly_chart(fig_scatter, use_container_width=True)

# ------------------- TAB 2: EJERCICIO 2026 -------------------
with tab2:
    inv_26 = df.get("Total Invertido € 2026", 0).sum()
    rec_26 = df.get("Total Recuperado € 2026", 0).sum()
    pnl_26 = df.get("Beneficio / Pérdida Realizado 2026", 0).sum()
    roi_26 = (pnl_26 / inv_26 * 100) if inv_26 > 0 else 0.0

    c26_1, c26_2, c26_3, c26_4 = st.columns(4)
    c26_1.metric("Inversión 2026", f"{inv_26:,.2f} €")
    c26_2.metric("Recuperado 2026", f"{rec_26:,.2f} €")
    c26_3.metric("P&L Realizado 2026", f"{pnl_26:+,.2f} €", delta=f"{pnl_26:,.2f} €")
    c26_4.metric("Rentabilidad 2026", f"{roi_26:+.2f}%", delta=f"{roi_26:+.2f}%")

    st.markdown("<br>", unsafe_allow_html=True)
    
    col_26_a, col_26_b = st.columns(2)
    with col_26_a:
        st.subheader("Desglose de Resultados 2026 (€)")
        df_26_bars = df[df.get("Beneficio / Pérdida Realizado 2026", 0) != 0].sort_values(by="Beneficio / Pérdida Realizado 2026", ascending=True)
        if not df_26_bars.empty:
            df_26_bars["Col"] = df_26_bars["Beneficio / Pérdida Realizado 2026"].apply(lambda x: "#238636" if x >= 0 else "#da3633")
            fig_26 = go.Figure(go.Bar(
                y=df_26_bars[col_activo],
                x=df_26_bars["Beneficio / Pérdida Realizado 2026"],
                orientation='h',
                marker=dict(color=df_26_bars["Col"]),
                hovertemplate="<b>%{y}</b>: %{x:,.2f} €<extra></extra>"
            ))
            fig_26.update_layout(template="plotly_dark", paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)", height=500, margin=dict(l=10, r=10, t=10, b=10))
            st.plotly_chart(fig_26, use_container_width=True)
            
    with col_26_b:
        st.subheader("Distribución de Capital 2026 (Top 7)")
        df_26_inv = df[df.get("Total Invertido € 2026", 0) > 0].sort_values(by="Total Invertido € 2026", ascending=False)
        if not df_26_inv.empty:
            top_7_26 = df_26_inv.head(7)
            otros_26 = df_26_inv.iloc[7:]["Total Invertido € 2026"].sum()
            labels_26 = list(top_7_26[col_activo]) + (["Otros Activos"] if otros_26 > 0 else [])
            vals_26 = list(top_7_26["Total Invertido € 2026"]) + ([otros_26] if otros_26 > 0 else [])
            
            fig_26_pie = go.Figure(go.Pie(
                labels=labels_26,
                values=vals_26,
                hole=0.6,
                textinfo="percent",
                hovertemplate="<b>%{label}</b>: %{value:,.2f} €<extra></extra>"
            ))
            fig_26_pie.update_layout(template="plotly_dark", paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)", height=500, margin=dict(l=10, r=10, t=10, b=10))
            st.plotly_chart(fig_26_pie, use_container_width=True)

# ------------------- TAB 3: POSICIONES ABIERTAS -------------------
with tab3:
    st.subheader("Posiciones Abiertas en Cartera")
    open_cols = [c for c in [col_activo, "Unidades Actuales", "Total Invertido € OPEN", "Precio Medio de Compra OPEN"] if c in df.columns]
    df_open = df[(df.get("Total Invertido € OPEN", 0) > 0) | (df.get("Unidades Actuales", 0) > 0)][open_cols].copy()
    
    if not df_open.empty:
        col_op1, col_op2 = st.columns([3, 7])
        capital_open_total = df_open["Total Invertido € OPEN"].sum() if "Total Invertido € OPEN" in df_open.columns else 0.0
        with col_op1:
            st.metric("Capital Comprometido en OPEN", f"{capital_open_total:,.2f} €")
            st.metric("Total Activos Abiertos", len(df_open))
        with col_op2:
            st.dataframe(
                df_open.style.format({
                    "Total Invertido € OPEN": "{:,.2f} €",
                    "Precio Medio de Compra OPEN": "{:,.2f} €",
                    "Unidades Actuales": "{:,.2f}"
                }, na_rep="-"),
                use_container_width=True,
                height=300
            )
    else:
        st.info("No hay posiciones abiertas con capital activo actualmente.")

# ------------------- TAB 4: BASE DE DATOS COMPLETA -------------------
with tab4:
    st.subheader("Explorador de Registros")
    filtro_txt = st.text_input("🔍 Filtrar por nombre de activo", "")
    df_view = df.copy()
    if filtro_txt:
        df_view = df_view[df_view[col_activo].str.contains(filtro_txt, case=False, na=False)]
    
    # Excluir columnas técnicas auxiliares
    cols_mostrar = [c for c in df_view.columns if not c.startswith("_") and "Calc" not in c and "Final" not in c]
    st.dataframe(
        df_view[cols_mostrar].style.format({
            c: "{:,.2f} €" for c in cols_mostrar if any(k in c.lower() for k in ["total", "beneficio", "precio", "p&l", "recuperado"])
        }, na_rep="-"),
        use_container_width=True,
        height=500
    )
