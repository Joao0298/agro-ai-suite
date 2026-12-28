"""Pipeline ETL + ML do projeto AgroChain Insights (versão corrigida)."""

import io
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.linear_model import LinearRegression
from sklearn.metrics import mean_squared_error
from sklearn.model_selection import train_test_split

OUT_DIR = Path(__file__).resolve().parent / "outputs"
OUT_DIR.mkdir(parents=True, exist_ok=True)

# 1. Simulação de notas fiscais (PDF extraído)
pdf_data = """Nota Fiscal: 12345 | Produto: Soja | Quantidade: 1000kg | Data: 2025-09-01 | Fornecedor: Toledo Agro | Valor: R$5000
Nota Fiscal: 12346 | Produto: Milho | Quantidade: 800kg | Data: 2025-09-02 | Fornecedor: Cooperativa PR | Valor: R$4000
Nota Fiscal: 12347 | Produto: Suínos | Quantidade: 1200kg | Data: 2025-09-03 | Fornecedor: Fazenda Toledo | Valor: R$6000
"""

df_notas = pd.read_csv(
    io.StringIO(pdf_data),
    sep="|",
    names=["ID", "Produto", "Qtde", "Data", "Fornecedor", "Valor"],
)
df_notas["ID"] = df_notas["ID"].str.replace("Nota Fiscal:", "", regex=False).str.strip()
df_notas["Produto"] = df_notas["Produto"].str.replace("Produto:", "", regex=False).str.strip()
df_notas["Fornecedor"] = df_notas["Fornecedor"].str.replace("Fornecedor:", "", regex=False).str.strip()
# Correção: extrair YYYY-MM-DD antes de converter para datetime
df_notas["Data"] = pd.to_datetime(
    df_notas["Data"].str.extract(r"(\d{4}-\d{2}-\d{2})")[0],
    errors="coerce",
)
df_notas["Qtde"] = df_notas["Qtde"].str.extract(r"(\d+)").astype(float)
df_notas["Valor_Monetario"] = df_notas["Valor"].str.extract(r"(\d+)").astype(float)

# 2. Simulação de sensores IoT
np.random.seed(42)
datas = pd.date_range(start="2025-09-01", end="2025-10-01", freq="D")
df_iot = pd.DataFrame({
    "Data": np.tile(datas, 5),
    "Sensor": np.repeat(
        ["Estoque_Soja", "Estoque_Milho", "Clima_Temp", "Clima_Umidade", "Rota_Atraso"],
        len(datas),
    ),
    "Valor_Sensor": np.random.uniform(500, 2000, len(datas) * 5).round(2),
})

# 3. ETL: integração e limpeza
df_iot_subset = df_iot[df_iot["Sensor"].isin(["Estoque_Soja", "Estoque_Milho"])]
df_integrado = pd.merge(df_notas, df_iot_subset, on="Data", how="outer").drop_duplicates()
df_integrado["Qtde"] = df_integrado["Qtde"].fillna(0.0)
df_integrado["Valor_Monetario"] = df_integrado["Valor_Monetario"].fillna(0.0)
df_integrado["Produto"] = df_integrado["Produto"].fillna("Sem Nota")
df_integrado["Fornecedor"] = df_integrado["Fornecedor"].fillna("—")
df_integrado["ID"] = df_integrado["ID"].fillna("—")

media_estoque = float(df_iot["Valor_Sensor"].mean())
df_integrado["Previsao_Perda"] = (df_integrado["Qtde"] * (media_estoque / 1000.0)).round(2)

# 4. Modelo de ML
X = df_integrado[["Qtde", "Valor_Monetario"]]
y = df_integrado["Previsao_Perda"]
X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42)

model = LinearRegression()
model.fit(X_train, y_train)
y_pred = model.predict(X_test)
mse = float(mean_squared_error(y_test, y_pred))

df_com_nota = df_integrado[df_integrado["Produto"] != "Sem Nota"]
perda_media = float(df_com_nota["Previsao_Perda"].mean()) if not df_com_nota.empty else 0.0

# Salvar artefatos para o dashboard Streamlit
df_integrado.to_csv(OUT_DIR / "dados_integrados.csv", index=False)

# Gráfico 1: Real vs Previsto
plt.figure(figsize=(8, 4.5))
plt.scatter(y_test, y_pred, color="#2563EB", alpha=0.8)
min_v, max_v = min(y_test.min(), y_pred.min()), max(y_test.max(), y_pred.max())
plt.plot([min_v, max_v], [min_v, max_v], "r--", lw=2)
plt.xlabel("Perdas Reais Simuladas (kg)")
plt.ylabel("Perdas Previstas (kg)")
plt.title("Previsão de Perdas Logísticas – AgroChain Insights")
plt.grid(True, alpha=0.3)
plt.tight_layout()
plt.savefig(OUT_DIR / "previsao_perdas.png", dpi=120)
plt.close()

# Gráfico 2: Perdas por produto
perdas_por_prod = df_com_nota.groupby("Produto")["Previsao_Perda"].mean()
plt.figure(figsize=(8, 4.5))
perdas_por_prod.plot(kind="bar", color=["#16A34A", "#CA8A04", "#EA580C"])
plt.xlabel("Produto")
plt.ylabel("Perda Média Prevista (kg)")
plt.title("Perdas Médias por Produto – AgroChain Insights")
plt.xticks(rotation=0)
plt.tight_layout()
plt.savefig(OUT_DIR / "perdas_por_produto.png", dpi=120)
plt.close()

# ROI simulado (1.000 ton/mês, R$5/kg, 15% redução)
toneladas_mes = 1000
preco_kg = 5.0
reducao_perdas = 0.15
roi_anual = toneladas_mes * 1000 * 12 * reducao_perdas * preco_kg

metrics = {
    "total_linhas": int(len(df_integrado)),
    "linhas_com_nota": int(len(df_com_nota)),
    "media_estoque_sensor": round(media_estoque, 2),
    "mse": round(mse, 6),
    "perda_media_com_nota_kg": round(perda_media, 2),
    "roi_anual_simulado_brl": roi_anual,
    "coeficientes": [round(float(c), 6) for c in model.coef_],
}
(OUT_DIR / "metrics.json").write_text(json.dumps(metrics, ensure_ascii=False, indent=2), encoding="utf-8")

print("Pipeline concluído:", json.dumps(metrics, ensure_ascii=False))
