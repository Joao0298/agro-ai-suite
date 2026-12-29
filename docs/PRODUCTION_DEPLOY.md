# Guia de Deploy em Produção — AgroLog OS v2.2

Este guia cobre a operação multi-instância e multi-usuário do AgroLog OS com **PostgreSQL 16+ / Supabase**, autenticação **JWT/OAuth2** e observabilidade **Prometheus**.

## 1. Docker Compose com PostgreSQL (Auto-hospedado)

```bash
cp .env.production.example .env
# Preencha POSTGRES_PASSWORD, AGROLOG_JWT_SECRET, AGROLOG_METRICS_TOKEN e GEMINI_API_KEY
docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build
```

O banco inicializa automaticamente com [migrations/001_initial_postgres.sql](../migrations/001_initial_postgres.sql).

## 2. Supabase (PostgreSQL + Auth JWT)

1. No SQL Editor do Supabase, execute `migrations/001_initial_postgres.sql`.
2. Configure no backend do Gateway:
   - `AGROLOG_ENV=production`
   - `DATABASE_URL=postgresql://postgres.<ref>:<senha>@<pooler>:5432/postgres`
   - `SUPABASE_JWT_SECRET=<jwt-secret-do-projeto>`
3. Por padrão, usuários autenticados no Supabase (`role: "authenticated"`) recebem o papel `operator`. Para elevar para `approver` ou `admin`, defina `app_metadata.role` no usuário do Supabase.

## 3. Cloud Templates

- **Render.com**: use [`deploy/render.yaml`](../deploy/render.yaml) (Blueprint com Gateway Docker + Postgres gerenciado + Dashboard estático).
- **Google Cloud Run**: ajuste `PROJECT_ID`, `REGION` e `IMAGE_TAG` em [`deploy/cloudrun-service.yaml`](../deploy/cloudrun-service.yaml), crie os segredos no Secret Manager e execute `gcloud run services replace deploy/cloudrun-service.yaml --region=REGION`.

## 4. Endpoints de Operação e Observabilidade

| Endpoint | Autenticação | Uso |
| :--- | :--- | :--- |
| `GET /health` | Público | Liveness probe leve (`status`, `version`, `storage_backend`, `ai_configured`). |
| `GET /ready` | Público | Readiness probe validando conectividade do banco (`200` ou `503`). |
| `GET /metrics` | `X-Metrics-Token` ou RBAC | Scraping Prometheus (`text/plain; version=0.0.4`). |
| `GET /api/v1/auth/me` | API Key ou JWT | Retorna `actor_id`, `role`, `authenticated` e `auth_method`. |
| `GET /api/v1/status` | API Key ou JWT | Telemetria interna (skills, sandbox, dossiês, blocos do ledger, aprendizado). |

Todas as respostas incluem o header `X-Request-ID`, correlacionado aos logs JSON estruturados (`agrolog.gateway`), nos quais chaves sensíveis (`api_key`, `token`, `authorization`, `secret`, `password`, `database_url`) são automaticamente redigidas.

## 5. Política Fail-Closed em Produção

Quando `AGROLOG_ENV=production` (ou `prod`), `RBACManager` ativa `enforce=True` automaticamente mesmo se `AGROLOG_ENFORCE_AUTH` não for definida. Nenhum endpoint operacional responde sem `X-API-Key` ou `Authorization: Bearer <JWT>` válido.
