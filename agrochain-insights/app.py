"""Dashboard Streamlit do AgroChain Insights."""

import json
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd
import streamlit as st

BASE_DIR = Path(__file__).resolve().parent
OUT_DIR = BASE_DIR / "outputs"

st.set_page_config(page_title="AgroChain Insights", layout="wide")
st.title("AgroChain Insights - Otimização de Supply Chain")
st.caption("ETL de Notas Fiscais + Sensores IoT + Previsão de Perdas Logísticas (Toledo/PR)")

csv_path = OUT_DIR / "dados_integrados.csv"
metrics_path = OUT_DIR / "metrics.json"

if not csv_path.exists() or not metrics_path.exists():
    st.error("Execute primeiro: `python etl_ml_pipeline.py` para gerar os dados em `outputs/`.")
    st.stop()

df = pd.read_csv(csv_path)
metrics = json.loads(metrics_path.read_text(encoding="utf-8"))

st.sidebar.header("Filtros")
opcoes = ["Todos"] + sorted(df["Produto"].dropna().unique().tolist())
produto_filtro = st.sidebar.selectbox("Produto:", opcoes)
df_filtrado = df if produto_filtro == "Todos" else df[df["Produto"] == produto_filtro]

c1, c2, c3 = st.columns(3)
c1.metric("Registros integrados", metrics["total_linhas"])
c2.metric("Perda média (com nota)", f"{metrics['perda_media_com_nota_kg']:.2f} kg")
c3.metric("MSE do modelo", f"{metrics['mse']:.4f}")

st.subheader("Dados Integrados (ETL)")
st.dataframe(df_filtrado, use_container_width=True)

col1, col2 = st.columns(2)
with col1:
    img_prod = OUT_DIR / "perdas_por_produto.png"
    if img_prod.exists():
        st.image(str(img_prod), caption="Perdas médias por produto")
with col2:
    img_prev = OUT_DIR / "previsao_perdas.png"
    if img_prev.exists():
        st.image(str(img_prev), caption="Previsão vs. real (simulado)")

if st.button("Gerar Relatório para Cooperativa (Simulado)"):
    st.success(
        f"Relatório pronto! Economia anual simulada (1.000 t/mês, -15% perdas): "
        f"R$ {metrics['roi_anual_simulado_brl']:,.2f}."
    )
