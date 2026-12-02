import streamlit as st
import pandas as pd
import plotly.express as px
import requests

# 1. Configuración de página e identidad visual
st.set_page_config(page_title="Portfolio Analytics", layout="wide", page_icon="📈")

# Estilos CSS para tarjetas limpias
st.markdown("""
<style>
    div[data-testid="stMetricValue"] { font-size: 1.8rem; font-weight: bold; }
    .stDataFrame { border-radius: 8px; }
</style>
""", unsafe_allow_html=True)

st.title("📊 Panel de Rendimiento de Cartera")

# 2. Barra lateral con credenciales
st.sidebar.header("⚙️ Configuración")
AIRTABLE_TOKEN = st.sidebar.text_input("Airtable Access Token", type="password")
BASE_ID = st.sidebar.text_input("Base ID", value="appTkdT1wqCcAxImc")
TABLE_NAME = st.sidebar.text_input("Table Name / ID", value="Cartera")

@st.cache_data(ttl=120)
def cargar_datos(token, base, table):
    if not token:
        return pd.DataFrame()
    url = f"https://api.airtable.com/v0/{base.strip()}/{table.strip()}"
    headers = {"Authorization": f"Bearer {token.strip()}"}
    
    registros = []
    offset = None
    # Paginación para traer todos los registros sin límite de 100
    while True:
        params = {"offset": offset} if offset else {}
        resp = requests.get(url, headers=headers, params=params)
        if resp.status_code != 200:
            st.error(f"Error {resp.status_code}: {resp.text}")
            break
        data = resp.json()
        registros.extend([r["fields"] for r in data.get("records", [])])
        offset = data.get("offset")
        if not offset:
            break
            
    return pd.DataFrame(registros)

df_raw = cargar_datos(AIRTABLE_TOKEN, BASE_ID, TABLE_NAME)

if df_raw.empty:
    st.info("Introduce tu Token en la barra lateral para sincronizar los datos.")
else:
    df = df_raw.copy()

    # 3. Limpieza y formateo de datos
    # Columnas numéricas clave detectadas en tu base
    cols_numericas = [
        "Total Invertido € 2025", 
        "Total Recuperado € 2025", 
        "Beneficio / Pérdida Realizado 2025",
        "Total Invertido € OPEN",
        "Unidades Compradas OPEN",
        "Unidades Vendidas 2025"
    ]
    for col in cols_numericas:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0.0)

    # Identificador del activo (ISIN o nombre)
    col_activo = "ISIN" if "ISIN" in df.columns else df.columns[0]
    df[col_activo] = df[col_activo].astype(str)

    # Eliminar columnas con IDs internos de Airtable (listas 'rec...')
    columnas_validas = [c for c in df.columns if not any(isinstance(v, list) for v in df[c].dropna())]
    df = df[columnas_validas]

    # Filtro para ignorar activos sin actividad
    st.sidebar.subheader("Filtros")
    solo_activos = st.sidebar.checkbox("Ocultar activos con inversión = 0 €", value=True)
    if solo_activos and "Total Invertido € 2025" in df.columns:
        df_filtrado = df[(df["Total Invertido € 2025"] > 0) | (df.get("Total Invertido € OPEN", 0) > 0)]
    else:
        df_filtrado = df.copy()

    # 4. Tarjetas de métricas principales (KPIs)
    total_invertido = df["Total Invertido € 2025"].sum() if "Total Invertido € 2025" in df.columns else 0
    total_recuperado = df["Total Recuperado € 2025"].sum() if "Total Recuperado € 2025" in df.columns else 0
    total_beneficio = df["Beneficio / Pérdida Realizado 2025"].sum() if "Beneficio / Pérdida Realizado 2025" in df.columns else 0
    retorno_pct = (total_beneficio / total_invertido * 100) if total_invertido > 0 else 0

    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Capital Invertido 2025", f"{total_invertido:,.2f} €")
    col2.metric("Capital Recuperado 2025", f"{total_recuperado:,.2f} €")
    col3.metric("Beneficio Realizado", f"{total_beneficio:,.2f} €", delta=f"{total_beneficio:,.2f} €")
    col4.metric("Rentabilidad Neta", f"{retorno_pct:+.2f}%", delta=f"{retorno_pct:+.2f}%")

    st.markdown("---")

    # 5. Gráficos interactivos
    g_col1, g_col2 = st.columns(2)

    with g_col1:
        st.subheader("Top Beneficios / Pérdidas por Activo")
        if "Beneficio / Pérdida Realizado 2025" in df_filtrado.columns:
            top_pl = df_filtrado.sort_values(by="Beneficio / Pérdida Realizado 2025", ascending=False).head(15)
            # Asignar color condicional: Verde para positivo, Rojo para negativo
            top_pl["Resultado"] = top_pl["Beneficio / Pérdida Realizado 2025"].apply(lambda x: "Ganancia" if x >= 0 else "Pérdida")
            
            fig_bar = px.bar(
                top_pl,
                x=col_activo,
                y="Beneficio / Pérdida Realizado 2025",
                color="Resultado",
                color_discrete_map={"Ganancia": "#2ecc71", "Pérdida": "#e74c3c"},
                text_auto=".2f",
                labels={"Beneficio / Pérdida Realizado 2025": "P&L (€)", col_activo: "Activo"}
            )
            fig_bar.update_layout(xaxis_tickangle=-45, showlegend=False, margin=dict(t=10, b=10))
            st.plotly_chart(fig_bar, use_container_width=True)

    with g_col2:
        st.subheader("Distribución de Capital Invertido")
        if "Total Invertido € 2025" in df_filtrado.columns:
            top_inv = df_filtrado.sort_values(by="Total Invertido € 2025", ascending=False).head(10)
            fig_pie = px.pie(
                top_inv,
                names=col_activo,
                values="Total Invertido € 2025",
                hole=0.45
            )
            fig_pie.update_traces(textinfo="percent+label")
            fig_pie.update_layout(showlegend=False, margin=dict(t=10, b=10))
            st.plotly_chart(fig_pie, use_container_width=True)

    # 6. Tabla detallada
    st.subheader(f"📋 Desglose de Activos ({len(df_filtrado)} registros)")
    
    # Formateo de visualización para que los números tengan formato €
    formato_cols = {col: "{:,.2f} €".format for col in cols_numericas if col in df_filtrado.columns}
    st.dataframe(
        df_filtrado.style.format(formato_cols, na_rep="-"),
        use_container_width=True,
        height=400
    )
