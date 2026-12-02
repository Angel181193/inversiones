import streamlit as st
import pandas as pd
import plotly.express as px
import requests

# 1. Configuración visual del panel
st.set_page_config(page_title="Investment Portfolio Tracker", layout="wide")
st.title("🎯 Monitor de Estrategias & Inversiones")

# 2. Credenciales (puedes introducirlas en la barra lateral o fijarlas en código)
st.sidebar.header("Conexión con Airtable")
AIRTABLE_TOKEN = st.sidebar.text_input("Airtable Access Token", type="password")
BASE_ID = st.sidebar.text_input("Base ID", value="appTkdT1wqCcAxImc")
TABLE_NAME = st.sidebar.text_input("Table Name", value="Cartera")

@st.cache_data(ttl=300)
def cargar_datos(token, base, table):
    if not token:
        return pd.DataFrame()
    url = f"https://api.airtable.com/v0/{base}/{table}"
    headers = {"Authorization": f"Bearer {token}"}
    response = requests.get(url, headers=headers)
    if response.status_code == 200:
        records = response.json().get("records", [])
        data = [r["fields"] for r in records]
        return pd.DataFrame(data)
    else:
        st.error(f"Error {response.status_code} al conectar con Airtable.")
        return pd.DataFrame()

df = cargar_datos(AIRTABLE_TOKEN, BASE_ID, TABLE_NAME)

if df.empty:
    st.info("Introduce tu Token en la barra lateral izquierda para cargar los datos.")
else:
    # 3. Métricas rápidas (KPIs)
    col1, col2, col3 = st.columns(3)
    col1.metric("Total Posiciones", len(df))
    if "confianza_porcentaje" in df.columns:
        col2.metric("Confianza Media", f"{df['confianza_porcentaje'].mean():.1f}%")
    if "precio_actual_mercado" in df.columns and "precio_entrada" in df.columns:
        rendimiento = ((df["precio_actual_mercado"] - df["precio_entrada"]) / df["precio_entrada"]).mean() * 100
        col3.metric("Retorno Medio Estimado", f"{rendimiento:+.2f}%")

    # 4. Filtro interactivo
    col_filtro, col_vacia = st.columns([1, 3])
    if "tipo_aprobacion" in df.columns:
        opciones = ["Todos"] + list(df["tipo_aprobacion"].dropna().unique())
        seleccion = col_filtro.selectbox("Filtrar por Categoría:", opciones)
        if seleccion != "Todos":
            df = df[df["tipo_aprobacion"] == seleccion]

    # 5. Gráfico interactivo con Plotly
    st.subheader("Distribución Riesgo / Retorno")
    if all(c in df.columns for c in ["ticker", "precio_entrada", "precio_objetivo", "stop_loss"]):
        fig = px.scatter(
            df,
            x="precio_entrada",
            y="precio_objetivo",
            size="confianza_porcentaje" if "confianza_porcentaje" in df.columns else None,
            color="tipo_aprobacion" if "tipo_aprobacion" in df.columns else None,
            hover_name="ticker",
            text="ticker",
            labels={"precio_entrada": "Precio Entrada ($)", "precio_objetivo": "Precio Objetivo ($)"}
        )
        fig.update_traces(textposition="top center")
        st.plotly_chart(fig, use_container_width=True)

    # 6. Tabla detallada
    st.subheader("Detalle de Operaciones")
    st.dataframe(df, use_container_width=True)
