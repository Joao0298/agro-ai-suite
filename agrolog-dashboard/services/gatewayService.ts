/**
 * Typed client for the unified AgroLog OS FastAPI Gateway (v3.0.0).
 */

const RAW_BASE_URL = (import.meta.env.VITE_GATEWAY_URL as string | undefined) || '';
const BASE_URL = RAW_BASE_URL.replace(/\/+$/, '');

export interface GatewayAuthConfig {
  apiKey?: string;
  bearerToken?: string;
  actorId?: string;
  tenantId?: string;
}

let defaultAuth: GatewayAuthConfig = {};

export function configureGatewayAuth(auth: GatewayAuthConfig): void {
  defaultAuth = { ...auth };
}

export function getConfiguredGatewayAuth(): GatewayAuthConfig {
  return { ...defaultAuth };
}

function buildHeaders(auth?: GatewayAuthConfig, extra?: HeadersInit): Headers {
  const headers = new Headers(extra);
  if (!headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json');
  }
  const apiKey = auth?.apiKey ?? defaultAuth.apiKey;
  const bearerToken = auth?.bearerToken ?? defaultAuth.bearerToken;
  const actorId = auth?.actorId ?? defaultAuth.actorId;
  const tenantId = auth?.tenantId ?? defaultAuth.tenantId;
  if (apiKey) headers.set('X-API-Key', apiKey);
  if (bearerToken) headers.set('Authorization', `Bearer ${bearerToken}`);
  if (actorId) headers.set('X-Actor-Id', actorId);
  if (tenantId) headers.set('X-Tenant-Id', tenantId);
  return headers;
}

async function requestJson<T>(
  path: string,
  options: RequestInit = {},
  auth?: GatewayAuthConfig
): Promise<T> {
  const res = await fetch(`${BASE_URL}${path}`, {
    ...options,
    headers: buildHeaders(auth, options.headers),
  });
  const text = await res.text();
  let data: any = null;
  if (text) {
    try {
      data = JSON.parse(text);
    } catch {
      data = null;
    }
  }
  if (!res.ok) {
    throw new Error(data?.detail || text || `HTTP ${res.status}`);
  }
  return (data ?? {}) as T;
}

export interface GatewayHealth {
  status: string;
  version: string;
  storage_backend?: string;
  ai_configured: boolean;
}

export interface GatewayStatus {
  status: string;
  version: string;
  tenant_id?: string;
  storage_backend?: string;
  auth_enforced: boolean;
  jwt_configured?: boolean;
  ai_configured: boolean;
  whatsapp_webhook_hmac?: boolean;
  alert_webhook_configured?: boolean;
  alerts_recorded?: number;
  skills_loaded: number;
  sandbox_files: number;
  ledger_blocks: number;
  dossiers_stored: number;
  learning_events: number;
}

export interface AlertRecord {
  alert_id: string;
  timestamp_utc: string;
  tenant_id: string;
  event_type: string;
  severity: 'low' | 'medium' | 'high' | 'critical';
  title: string;
  message: string;
  metadata?: Record<string, unknown>;
  delivery_status: string;
  http_status?: number | null;
  delivery_error?: string | null;
}

export interface ActorIdentity {
  actor_id: string;
  role: string;
  authenticated: boolean;
  auth_method: string;
  tenant_id?: string;
}

export interface SkillSummary {
  name: string;
  agent: string;
  mcp_server: string;
  human_gate: boolean;
  description: string;
}

export interface SandboxFile {
  name: string;
  relative_path: string;
  size_bytes: number;
  format: string;
}

export interface ApprovalRecord {
  approval_id: string;
  agent: string;
  skill: string;
  mcp_server: string;
  tool: string;
  status: 'PENDING' | 'APPROVED' | 'REJECTED';
  requested_by?: string | null;
  decided_by?: string | null;
  created_at: string;
  tenant_id?: string;
}

export interface LearningInsights {
  tenant_id?: string;
  total_events: number;
  approval_rate_pct: number | null;
  top_alerts: { tag: string; count: number }[];
  recommendations: string[];
  persisted: boolean;
}

export interface RoiSummary {
  tenant_id: string;
  dossiers_audited: number;
  erp_orders_ingested: number;
  iot_readings_ingested: number;
  high_moisture_alerts: number;
  weight_divergences_caught: number;
  eudr_validations: number;
  approvals_pending: number;
  approvals_approved: number;
  approvals_rejected: number;
  approvals_decided: number;
  approval_rate_pct: number | null;
  protected_value_brl: number;
  breakdown_brl: Record<string, number>;
  indicative_estimate: boolean;
}

export interface ArbitrageRankingRow {
  rank: number;
  porto_id: string;
  porto_nome: string;
  uf: string;
  distancia_km: number;
  frete_viagem_brl: number;
  piso_minimo_antt_brl: number;
  abaixo_piso_antt: boolean;
  fila_estimada_h: number;
  paridade_liquida_brl_saca: number;
  receita_liquida_lote_brl: number;
}

export interface ArbitrageResult {
  origem: string;
  cambio_brl_usd_utilizado: number;
  ganho_vs_pior_brl_saca: number;
  ganho_total_lote_brl: number;
  melhor_corredor: ArbitrageRankingRow;
  ranking: ArbitrageRankingRow[];
  sensitivity: {
    grid_3x3: {
      cambio_delta_pct: number;
      fob_delta_pct: number;
      cambio_brl_usd: number;
      fob_usd_tonelada: number;
      paridade_liquida_brl_saca: number;
    }[];
    stress_frete_plus_10_pct_brl_saca: number;
  };
  note: string;
}

export interface VrpSolveResult {
  deterministic: boolean;
  algorithm: string;
  vehicles_used: number;
  baseline_distance_km: number;
  optimized_distance_km: number;
  savings_km: number;
  savings_percentage: number;
  estimated_cost_brl: number;
  antt_floor_total_brl: number;
  explanation?: string;
  routes: {
    route_id: string;
    vehicle_id: string;
    load_ton: number;
    utilization_pct: number;
    distance_km: number;
    duration_hours: number;
    antt_floor_brl: number;
    stops: { sequence: number; order_id: string; address: string; demand_ton: number; on_time: boolean }[];
  }[];
}

export const getGatewayHealth = (auth?: GatewayAuthConfig) => requestJson<GatewayHealth>('/health', {}, auth);
export const getGatewayStatus = (auth?: GatewayAuthConfig) => requestJson<GatewayStatus>('/api/v1/status', {}, auth);
export const getAuthMe = (auth?: GatewayAuthConfig) => requestJson<ActorIdentity>('/api/v1/auth/me', {}, auth);
export const getSkills = (auth?: GatewayAuthConfig) => requestJson<{ skills: SkillSummary[] }>('/skills', {}, auth);
export const getSandboxFiles = (auth?: GatewayAuthConfig) =>
  requestJson<{ files: SandboxFile[]; count: number }>('/api/v1/sandbox/files', {}, auth);
export const getApprovals = (status?: string, auth?: GatewayAuthConfig) =>
  requestJson<{ approvals: ApprovalRecord[]; tenant_id?: string }>(
    status ? `/approvals?status=${encodeURIComponent(status)}` : '/approvals',
    {},
    auth
  );
export const decideApproval = (
  approvalId: string,
  action: 'approve' | 'reject',
  decidedBy: string,
  note = '',
  auth?: GatewayAuthConfig
) =>
  requestJson<Record<string, unknown>>(
    `/approvals/${encodeURIComponent(approvalId)}/${action}`,
    {
      method: 'POST',
      body: JSON.stringify({ decided_by: decidedBy, note }),
    },
    auth
  );
export const runExportDossier = (payload: Record<string, unknown>, auth?: GatewayAuthConfig) =>
  requestJson<Record<string, unknown>>(
    '/api/v1/dossier/run',
    { method: 'POST', body: JSON.stringify(payload) },
    auth
  );
export const exportDossierHtml = async (loteId: string, auth?: GatewayAuthConfig): Promise<string> => {
  const res = await fetch(
    `${BASE_URL}/api/v1/dossier/${encodeURIComponent(loteId)}/export?format=html`,
    { headers: buildHeaders(auth, { Accept: 'text/html' }) }
  );
  const text = await res.text();
  if (!res.ok) {
    let detail = text || `HTTP ${res.status}`;
    try {
      const parsed = JSON.parse(text);
      if (parsed?.detail) detail = parsed.detail;
    } catch {
      // plain text error response
    }
    throw new Error(detail);
  }
  return text;
};
export const downloadEudrPackageZip = async (loteId: string, auth?: GatewayAuthConfig): Promise<Blob> => {
  const res = await fetch(
    `${BASE_URL}/api/v1/dossier/${encodeURIComponent(loteId)}/eudr-package`,
    { headers: buildHeaders(auth, { Accept: 'application/zip' }) }
  );
  if (!res.ok) {
    const text = await res.text();
    let detail = text || `HTTP ${res.status}`;
    try {
      const parsed = JSON.parse(text);
      if (parsed?.detail) detail = parsed.detail;
    } catch {
      // plain text error
    }
    throw new Error(detail);
  }
  return res.blob();
};
export const getDossiers = (auth?: GatewayAuthConfig) =>
  requestJson<{ dossiers: Record<string, unknown>[]; count: number }>('/api/v1/dossiers', {}, auth);
export const getAdaptersStatus = (auth?: GatewayAuthConfig) =>
  requestJson<Record<string, unknown>>('/api/v1/adapters/status', {}, auth);
export const dispatchAgent = (payload: Record<string, unknown>, auth?: GatewayAuthConfig) =>
  requestJson<Record<string, unknown>>(
    '/orchestrate',
    { method: 'POST', body: JSON.stringify(payload) },
    auth
  );
export const invokeMcpTool = (
  server: string,
  tool: string,
  args: Record<string, unknown>,
  auth?: GatewayAuthConfig
) =>
  requestJson<Record<string, unknown>>(
    '/api/v1/mcp/invoke',
    { method: 'POST', body: JSON.stringify({ server, tool, arguments: args }) },
    auth
  );
export const getLedger = (auth?: GatewayAuthConfig) =>
  requestJson<{ blocks: Record<string, unknown>[]; count: number }>('/api/v1/ledger', {}, auth);
export const verifyLedger = (auth?: GatewayAuthConfig) =>
  requestJson<{ valid: boolean; total_blocks: number; broken_at_index: number | null }>('/api/v1/ledger/verify', {}, auth);
export const validateEudr = (payload: Record<string, unknown>, auth?: GatewayAuthConfig) =>
  requestJson<Record<string, unknown>>(
    '/api/v1/eudr/validate',
    { method: 'POST', body: JSON.stringify(payload) },
    auth
  );
export const runHierarchy = (payload: Record<string, unknown>, auth?: GatewayAuthConfig) =>
  requestJson<Record<string, unknown>>(
    '/api/v1/hierarchy/run',
    { method: 'POST', body: JSON.stringify(payload) },
    auth
  );
export const getLearningInsights = (auth?: GatewayAuthConfig) =>
  requestJson<LearningInsights>('/api/v1/learning/insights', {}, auth);
export const submitLearningFeedback = (payload: Record<string, unknown>, auth?: GatewayAuthConfig) =>
  requestJson<Record<string, unknown>>(
    '/api/v1/learning/feedback',
    { method: 'POST', body: JSON.stringify(payload) },
    auth
  );

export const extractOrderAI = <T = Record<string, unknown>>(documentText: string, auth?: GatewayAuthConfig) =>
  requestJson<T>(
    '/api/v1/ai/extract-order',
    { method: 'POST', body: JSON.stringify({ document_text: documentText }) },
    auth
  );
export const ocrWeighbillMedia = (
  payload: { content_base64: string; mime_type: string; filename?: string; lote_id?: string },
  auth?: GatewayAuthConfig
) =>
  requestJson<Record<string, unknown>>(
    '/api/v1/ai/ocr-weighbill',
    { method: 'POST', body: JSON.stringify(payload) },
    auth
  );
export const predictRouteAI = <T = Record<string, unknown>>(orders: Record<string, unknown>[], auth?: GatewayAuthConfig) =>
  requestJson<T>(
    '/api/v1/ai/predict-route',
    { method: 'POST', body: JSON.stringify({ orders }) },
    auth
  );
export const getCropPredictionAI = <T = Record<string, unknown>>(region: string, cropType: string, auth?: GatewayAuthConfig) =>
  requestJson<T>(
    '/api/v1/ai/crop-prediction',
    { method: 'POST', body: JSON.stringify({ region, crop_type: cropType }) },
    auth
  );

export const runMultiPortArbitrage = (payload: Record<string, unknown>, auth?: GatewayAuthConfig) =>
  requestJson<ArbitrageResult>(
    '/api/v1/arbitrage/multi-port',
    { method: 'POST', body: JSON.stringify(payload) },
    auth
  );

export const solveVrpDeterministic = (payload: Record<string, unknown>, auth?: GatewayAuthConfig) =>
  requestJson<VrpSolveResult>(
    '/api/v1/vrp/solve',
    { method: 'POST', body: JSON.stringify(payload) },
    auth
  );

export const getRoiAnalytics = (auth?: GatewayAuthConfig) =>
  requestJson<RoiSummary>('/api/v1/analytics/roi', {}, auth);

export const exportRoiCsv = async (auth?: GatewayAuthConfig): Promise<string> => {
  const res = await fetch(`${BASE_URL}/api/v1/analytics/roi/export?format=csv`, {
    headers: buildHeaders(auth, { Accept: 'text/csv' }),
  });
  const text = await res.text();
  if (!res.ok) {
    throw new Error(text || `HTTP ${res.status}`);
  }
  return text;
};

export const uploadSandboxFile = (
  filename: string,
  contentBase64: string,
  auth?: GatewayAuthConfig
) =>
  requestJson<{ uploaded: boolean; relative_path: string; size_bytes: number; format: string }>(
    '/api/v1/sandbox/upload',
    { method: 'POST', body: JSON.stringify({ filename, content_base64: contentBase64 }) },
    auth
  );

export const ingestSiloTelemetry = (payload: Record<string, unknown>, auth?: GatewayAuthConfig) =>
  requestJson<Record<string, unknown>>(
    '/api/v1/iot/telemetry',
    { method: 'POST', body: JSON.stringify(payload) },
    auth
  );

export const getIotSilos = (auth?: GatewayAuthConfig) =>
  requestJson<Record<string, unknown>>('/api/v1/iot/silos', {}, auth);

export const ingestErpOrder = (payload: Record<string, unknown>, auth?: GatewayAuthConfig) =>
  requestJson<Record<string, unknown>>(
    '/api/v1/erp/orders/ingest',
    { method: 'POST', body: JSON.stringify(payload) },
    auth
  );

export const getErpOrders = (auth?: GatewayAuthConfig) =>
  requestJson<{ orders: Record<string, unknown>[]; count: number }>('/api/v1/erp/orders', {}, auth);

export const getAlerts = (limit = 50, auth?: GatewayAuthConfig) =>
  requestJson<{ tenant_id: string; webhook_configured: boolean; alerts: AlertRecord[]; count: number }>(
    `/api/v1/alerts?limit=${encodeURIComponent(String(limit))}`,
    {},
    auth
  );

export const sendTestAlert = (
  payload: { title?: string; message?: string; severity?: 'low' | 'medium' | 'high' | 'critical' } = {},
  auth?: GatewayAuthConfig
) =>
  requestJson<AlertRecord>(
    '/api/v1/alerts/test',
    { method: 'POST', body: JSON.stringify(payload) },
    auth
  );
