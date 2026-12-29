# Hierarquia Multi-Agente & Aprendizado Contínuo — AgroLog OS

Este documento detalha o funcionamento da camada hierárquica implementada em [`agents/hierarchy.py`](../agents/hierarchy.py) e [`agents/learning.py`](../agents/learning.py), inspirada no padrão **Plan-Execute-Verify-Replan** e **Verifier/Critic Loops** (tendência global de *Agentic AI in Supply Chain 2026*).

## Arquitetura da Hierarquia

```text
Objetivo + Contexto (NF-e/CT-e, FOB, EUDR, Umidade)
                  │
                  ▼
      1. ResearchAgent (Pesquisa)
         - Cruza tendências globais aplicáveis (EUDR >4 ha, CBS/IBS shadow, pós-colheita)
         - Consulta insights e recomendações anteriores no ContinuousLearningEngine
                  │
                  ▼
      2. ArchitectAgent (Projeto)
         - Define specialists_plan (skills necessárias)
         - Define invariantes de validação obrigatórios
                  │
                  ▼
      3. Specialist Execution (8 Skills SKILL.md)
         - agro-ingest-romaneio (XML NF-e/CT-e + Sandbox)
         - agro-contrato-romaneio (quebra escalonada configurável)
         - agro-paridade-fob (PTAX + paridade determinística)
         - agro-despacho-vrp (Open-Meteo + prazo OLS)
         - agro-auditoria-eudr (CAR + GeoJSON >4 ha + pré-DDS)
         - agro-controle-perdas (IoT + baseline 15–20%)
         - agro-rastreabilidade-lote (hash SHA-256 + AuditLedger)
         - agro-aprendizado-continuo (insights e calibração)
                  │
                  ▼
      4. ValidatorCriticAgent (Validação em Loop, até max_rounds=3)
         - Checa invariantes (umidade >14%, EUDR pendente, cálculo contratual ausente)
         - Se houver gap remediável: convoca especialista adicional e re-valida!
                  │
                  ▼
      5. HumanGate (Fail-Closed + SQLite + Segregação de Funções)
         - Bloqueia ações commit_action=true até aprovação de papel approver/admin
                  │
                  ▼
      6. ContinuousLearningEngine (SQLite)
         - Persiste desfechos, tags de alerta, feedback humano e latência
         - Gera recomendações priorizadas para o próximo ciclo do ResearchAgent
```

## Endpoints no Gateway v2.0

| Método | Rota | Descrição |
| :--- | :--- | :--- |
| `POST` | `/api/v1/hierarchy/run` | Executa o ciclo completo Pesquisa → Arquiteto → Especialistas → Crítico → Aprendizado |
| `GET` | `/api/v1/learning/insights` | Retorna métricas de aprovação, alertas recorrentes e recomendações evolutivas |
| `POST` | `/api/v1/learning/feedback` | Registra feedback humano explícito no motor de aprendizado |
| `POST` | `/api/v1/eudr/validate` | Valida código CAR, GeoJSON (>4 ha) e gera pré-DDS SHA-256 |
| `GET` | `/api/v1/adapters/status` | Exibe status dos adaptadores plugáveis (ERP, Silos IoT, Tax Shadow, EUDR) |
| `GET` | `/api/v1/dossier/{lote_id}/export?format=html\|json` | Exporta dossiê com selo SHA-256 (HTML imprimível para PDF ou JSON) |

## Auditoria Independente

A verificação automatizada combina:
- **Suíte Pytest** cobrindo todos os módulos (`agrolob-mcp`, `agrolog-mcp`, `arquivos-baixados-mcp`, `agrolog-copilot`, `agents`).
- **Build & Typecheck** do `agrolog-dashboard` (React 19 + TypeScript + Vite).
- **CI no GitHub Actions** (`.github/workflows/ci.yml`).
- **Regras *fail-closed***: XML XXE/DTD bloqueado, sandbox sem path traversal/symlinks, conectores live honestos e segregação de funções no `HumanGate`.
