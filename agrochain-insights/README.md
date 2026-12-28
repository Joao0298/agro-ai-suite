# AgroChain Insights

## Demanda que Atende
No agronegócio regional (como no oeste do Paraná / Toledo), o PDR de referência do projeto aponta perdas logísticas estimadas em **15–20%** em cadeias de grãos e suínos, agravadas por dados desestruturados (notas fiscais em PDF, leituras IoT isoladas) e baixa previsibilidade.

## Solução Proposta
Um pipeline **ETL + Machine Learning** acompanhado de um **dashboard Streamlit** que:
1. Padroniza e limpa notas fiscais extraídas de texto/PDF (`ID`, `Produto`, `Fornecedor`, `Data`, `Qtde`, `Valor_Monetario`).
2. Integra os pedidos aos dados simulados de sensores IoT (estoque e clima).
3. Treina um modelo de **regressão linear** (`scikit-learn`) para estimar perdas logísticas e gera métricas (`MSE`) e gráficos em `outputs/`.
4. Disponibiliza visualização interativa com filtro por produto e simulação de impacto econômico em `app.py`.

## Como Executar

```bash
cd agrochain-insights
pip install -r requirements.txt
python etl_ml_pipeline.py
streamlit run app.py
```

## Melhorias Já Aplicadas na Versão Atual

- Extração de datas `YYYY-MM-DD` antes do `pd.to_datetime` (evitando conversão para `NaT` e falha no `merge`).
- Limpeza dos prefixos `Nota Fiscal:` e `Fornecedor:`.
- Separação entre pipeline (`etl_ml_pipeline.py`), artefatos gerados (`outputs/`) e interface (`app.py`).

## Nota sobre Métricas

Todos os registros de notas fiscais e sensores IoT são **simulados** para prototipagem. A fórmula de economia anual no código (1.000 ton/mês, 15% de redução, R\$ 5/kg) serve apenas como exemplo paramétrico e deve ser calibrada com custos reais da operação.
