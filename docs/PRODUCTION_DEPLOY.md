# Guia de Deploy em Produção — AgroLog OS v3.2

Este guia cobre a operação multi-tenant, multi-instância e multi-usuário do AgroLog OS com **PostgreSQL 16+ / Supabase**, autenticação **JWT/OAuth2**, **rate limiting**, **roteamento WhatsApp**, **alertas outbound (anti-SSRF + HMAC)** e observabilidade **Prometheus**.

## 1. Docker Compose com PostgreSQL (Auto-hospedado)

```bash
cp .env.production.example .env
# Preencha POSTGRES_PASSWORD, AGROLOG_JWT_SECRET, AGROLOG_METRICS_TOKEN e GEMINI_API_KEY
docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build
```

Para bancos novos, o Postgres executa automaticamente os arquivos em `migrations/` (`001`, `002`, `003`). Para bancos existentes ou upgrades contínuos, use o runner idempotente:

```bash
# Inspecionar sem conectar
python scripts/apply_migrations.py --dry-run

# Aplicar migrações pendentes (usa env DATABASE_URL)
python scripts/apply_migrations.py
```

## 2. Supabase (PostgreSQL + Auth JWT)

1. Execute `python scripts/apply_migrations.py` com a `DATABASE_URL` do projeto (ou rode em ordem no SQL Editor: `migrations/001_initial_postgres.sql`, `migrations/002_iot_and_erp.sql` e `migrations/003_multitenant_and_roi.sql`).
2. Configure no backend do Gateway:
   - `AGROLOG_ENV=production`
   - `DATABASE_URL=postgresql://postgres.<ref>:<senha>@<pooler>:5432/postgres`
   - `SUPABASE_JWT_SECRET=<jwt-secret-do-projeto>`
   - `AGROLOG_RATE_LIMIT_RPM=120`
3. Por padrão, usuários autenticados no Supabase (`role: "authenticated"`) recebem o papel `operator`. Para elevar para `approver` ou `admin` e isolar por cooperativa/tenant, defina `app_metadata.role` e `app_metadata.tenant_id` no usuário do Supabase.

## 3. Canal WhatsApp Multi-Tenant (Meta Cloud API)

Configure as variáveis opcionais:
- `AGROLOG_WHATSAPP_VERIFY_TOKEN`: token usado no desafio `GET /api/v1/channels/whatsapp/webhook`.
- `AGROLOG_WHATSAPP_APP_SECRET`: ativa validação HMAC `X-Hub-Signature-256` em `POST /api/v1/channels/whatsapp/webhook`.
- `AGROLOG_WHATSAPP_TENANT_MAP`: JSON `{"<phone_number_id>": "<tenant_id>"}` para rotear automaticamente cada número WhatsApp para o tenant correto.

## 4. Cloud Templates

- **Render.com**: use [`deploy/render.yaml`](../deploy/render.yaml) (Blueprint com Gateway Docker + Postgres gerenciado + Dashboard estático).
- **Google Cloud Run**: ajuste `PROJECT_ID`, `REGION` e `IMAGE_TAG` em [`deploy/cloudrun-service.yaml`](../deploy/cloudrun-service.yaml), crie os segredos no Secret Manager e execute `gcloud run services replace deploy/cloudrun-service.yaml --region=REGION`.

## 5. Endpoints de Operação e Observabilidade

| Endpoint | Autenticação | Uso |
| :--- | :--- | :--- |
| `GET /health` | Público (isento de rate limit) | Liveness probe leve (`status`, `version`, `storage_backend`, `ai_configured`). |
| `GET /ready` | Público (isento de rate limit) | Readiness probe validando conectividade do banco (`200` ou `503`). |
| `GET /metrics` | `X-Metrics-Token` ou RBAC (isento de rate limit) | Scraping Prometheus (`text/plain; version=0.0.4`). |
| `GET /api/v1/auth/me` | API Key ou JWT | Retorna `actor_id`, `role`, `tenant_id`, `authenticated` e `auth_method`. |
| `GET /api/v1/status` | API Key ou JWT | Telemetria interna isolada por tenant (skills, sandbox, dossiês, blocos do ledger, alertas, aprendizado). |
| `GET /api/v1/alerts` | API Key ou JWT | Histórico recente de alertas outbound do tenant. |
| `POST /api/v1/alerts/test` | `approver` ou `admin` | Dispara alerta de teste para validação do webhook configurado. |

Alertas outbound (`AGROLOG_ALERT_WEBHOOK_URL` + `AGROLOG_ALERT_WEBHOOK_SECRET`) exigem **HTTPS** em produção, bloqueiam IPs privados/loopback/metadata (**anti-SSRF**) e enviam assinatura `X-AgroLog-Signature-256` (HMAC-SHA256).

Todas as respostas incluem `X-Request-ID`, correlacionado aos logs JSON estruturados (`agrolog.gateway`), nos quais chaves sensíveis (`api_key`, `token`, `authorization`, `secret`, `password`, `database_url`) são automaticamente redigidas. Quando `AGROLOG_RATE_LIMIT_RPM > 0`, respostas também incluem `X-RateLimit-Remaining` e retornam `429` com `Retry-After` ao exceder a janela.

## 6. Política Fail-Closed & Isolamento Multi-Tenant

Quando `AGROLOG_ENV=production` (ou `prod`), `RBACManager` ativa `enforce=True` automaticamente e `rate_limit_rpm` assume padrão `120` rpm. O isolamento por `tenant_id` abrange `store`, `HumanGate`, `ContinuousLearningEngine`, `AuditLedger`/`PostgresAuditLedger`, sandbox de arquivos (tenants não-default ficam em diretório irmão fora do sandbox `default`) e `/orchestrate`.
