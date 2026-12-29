import React, { useEffect, useState } from 'react';
import {
  ActorIdentity,
  ApprovalRecord,
  GatewayHealth,
  GatewayStatus,
  LearningInsights,
  SandboxFile,
  configureGatewayAuth,
  decideApproval,
  exportDossierHtml,
  getApprovals,
  getAuthMe,
  getConfiguredGatewayAuth,
  getGatewayHealth,
  getGatewayStatus,
  getLearningInsights,
  getSandboxFiles,
  runExportDossier,
  runHierarchy,
  uploadSandboxFile,
  validateEudr,
  verifyLedger,
} from '../services/gatewayService';

const DEFAULT_EUDR_GEOJSON = JSON.stringify(
  {
    type: 'Polygon',
    coordinates: [
      [
        [-53.75, -24.72],
        [-53.74, -24.72],
        [-53.74, -24.71],
        [-53.75, -24.71],
        [-53.75, -24.72],
      ],
    ],
  },
  null,
  2
);

const CopilotGatewayHub: React.FC = () => {
  const initialAuth = getConfiguredGatewayAuth();
  const [apiKeyInput, setApiKeyInput] = useState<string>(initialAuth.apiKey || '');
  const [bearerInput, setBearerInput] = useState<string>(initialAuth.bearerToken || '');
  const [actorInput, setActorInput] = useState<string>(initialAuth.actorId || '');
  const [identity, setIdentity] = useState<ActorIdentity | null>(null);
  const [health, setHealth] = useState<GatewayHealth | null>(null);
  const [status, setStatus] = useState<GatewayStatus | null>(null);
  const [offlineError, setOfflineError] = useState<string | null>(null);
  const [authError, setAuthError] = useState<string | null>(null);
  const [files, setFiles] = useState<SandboxFile[]>([]);
  const [approvals, setApprovals] = useState<ApprovalRecord[]>([]);
  const [insights, setInsights] = useState<LearningInsights | null>(null);
  const [ledgerStatus, setLedgerStatus] = useState<string>('Não verificado');
  const [operatorId, setOperatorId] = useState<string>('gestor.agrolog');

  // Dossier inputs
  const [loteId, setLoteId] = useState<string>('EXP-2026-PR01');
  const [nfePath, setNfePath] = useState<string>('');
  const [ctePath, setCtePath] = useState<string>('');
  const [weighbillPath, setWeighbillPath] = useState<string>('');
  const [perfil, setPerfil] = useState<string>('padrao_exportacao_soja');
  const [fobUsd, setFobUsd] = useState<number>(435);
  const [fxRate, setFxRate] = useState<number>(5.65);

  // EUDR inputs
  const [carCode, setCarCode] = useState<string>('PR-4127700-0123456789ABCDEF0123456789ABCDEF');
  const [eudrAreaHa, setEudrAreaHa] = useState<number>(25);
  const [eudrGeoJson, setEudrGeoJson] = useState<string>(DEFAULT_EUDR_GEOJSON);
  const [allowLiveSatellite, setAllowLiveSatellite] = useState<boolean>(false);

  // Hierarchy inputs
  const [objective, setObjective] = useState<string>(
    'Auditar NF-e de soja para exportação UE (EUDR), validar quebra contratual e risco pós-colheita'
  );
  const [outputJson, setOutputJson] = useState<string>('');
  const [loading, setLoading] = useState<boolean>(false);

  const refreshAll = async () => {
    try {
      const h = await getGatewayHealth();
      setHealth(h);
      setOfflineError(null);
    } catch (err: any) {
      setHealth(null);
      setStatus(null);
      setIdentity(null);
      setOfflineError(err?.message || 'Gateway offline');
      return;
    }

    try {
      const [me, st, f, a, l] = await Promise.all([
        getAuthMe(),
        getGatewayStatus(),
        getSandboxFiles(),
        getApprovals(),
        getLearningInsights(),
      ]);
      setIdentity(me);
      setStatus(st);
      setAuthError(null);
      setFiles(f.files || []);
      setApprovals((a.approvals || []).slice().reverse());
      setInsights(l);

      const nfe = f.files.find((x) => x.name.toLowerCase().includes('nfe') && x.format === 'xml');
      const cte = f.files.find((x) => x.name.toLowerCase().includes('cte') && x.format === 'xml');
      const wb = f.files.find((x) => x.format === 'csv' || x.format === 'xlsx');
      if (nfe && !nfePath) setNfePath(nfe.relative_path);
      if (cte && !ctePath) setCtePath(cte.relative_path);
      if (wb && !weighbillPath) setWeighbillPath(wb.relative_path);
    } catch (err: any) {
      setStatus(null);
      setIdentity(null);
      setAuthError(err?.message || 'Falha de autenticação ao consultar o Gateway.');
    }
  };

  useEffect(() => {
    refreshAll();
  }, []);

  const handleApplyAuth = async (e: React.FormEvent) => {
    e.preventDefault();
    configureGatewayAuth({
      apiKey: apiKeyInput.trim() || undefined,
      bearerToken: bearerInput.trim() || undefined,
      actorId: actorInput.trim() || undefined,
    });
    if (actorInput.trim()) {
      setOperatorId(actorInput.trim());
    }
    await refreshAll();
  };

  const handleSandboxUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setLoading(true);
    try {
      const buf = await file.arrayBuffer();
      const bytes = new Uint8Array(buf);
      let binary = '';
      for (let i = 0; i < bytes.length; i++) {
        binary += String.fromCharCode(bytes[i]);
      }
      const b64 = btoa(binary);
      const res = await uploadSandboxFile(file.name, b64);
      setOutputJson(JSON.stringify(res, null, 2));
      await refreshAll();
    } catch (err: any) {
      setOutputJson(JSON.stringify({ error: err?.message }, null, 2));
    } finally {
      setLoading(false);
      e.target.value = '';
    }
  };

  const handleRunDossier = async () => {
    setLoading(true);
    try {
      const data = await runExportDossier({
        lote_id: loteId,
        nfe_relative_path: nfePath || null,
        cte_relative_path: ctePath || null,
        weighbill_relative_path: weighbillPath || null,
        contrato_perfil: perfil,
        porto_id: 'paranagua',
        fob_usd_tonelada: fobUsd,
        cambio_brl_usd: fxRate,
        booking_confirmado: true,
        registrar_no_ledger: true,
      });
      setOutputJson(JSON.stringify(data, null, 2));
      await refreshAll();
    } catch (err: any) {
      setOutputJson(JSON.stringify({ error: err?.message }, null, 2));
    } finally {
      setLoading(false);
    }
  };

  const handleExportHtml = async () => {
    setLoading(true);
    try {
      const html = await exportDossierHtml(loteId);
      const blob = new Blob([html], { type: 'text/html;charset=utf-8' });
      const url = URL.createObjectURL(blob);
      window.open(url, '_blank', 'noopener,noreferrer');
      setTimeout(() => URL.revokeObjectURL(url), 60_000);
    } catch (err: any) {
      setOutputJson(JSON.stringify({ error: err?.message }, null, 2));
    } finally {
      setLoading(false);
    }
  };

  const handleValidateEudr = async () => {
    setLoading(true);
    try {
      const geom = JSON.parse(eudrGeoJson);
      const data = await validateEudr({
        car_code: carCode.trim(),
        geojson_geometry: geom,
        area_ha_declarada: eudrAreaHa,
        cultura: 'soja',
        lote_id: loteId,
        allow_live_satellite: allowLiveSatellite,
      });
      setOutputJson(JSON.stringify(data, null, 2));
    } catch (err: any) {
      setOutputJson(JSON.stringify({ error: err?.message }, null, 2));
    } finally {
      setLoading(false);
    }
  };

  const handleRunHierarchy = async () => {
    setLoading(true);
    try {
      const data = await runHierarchy({
        objective,
        payload: {
          lote_id: loteId,
          umidade_percentual: 15.2,
          impureza_percentual: 1.4,
          peso_bruto_kg: 38000,
          fob_usd_tonelada: fobUsd,
          cambio_brl_usd: fxRate,
        },
        commit_action: false,
      });
      setOutputJson(JSON.stringify(data, null, 2));
      await refreshAll();
    } catch (err: any) {
      setOutputJson(JSON.stringify({ error: err?.message }, null, 2));
    } finally {
      setLoading(false);
    }
  };

  const handleDecision = async (id: string, action: 'approve' | 'reject') => {
    try {
      const res = await decideApproval(
        id,
        action,
        operatorId,
        `Decidido via React Dashboard (${action})`
      );
      setOutputJson(JSON.stringify(res, null, 2));
      await refreshAll();
    } catch (err: any) {
      setOutputJson(JSON.stringify({ error: err?.message }, null, 2));
    }
  };

  const handleVerifyLedger = async () => {
    try {
      const res = await verifyLedger();
      setLedgerStatus(
        res.valid
          ? `Íntegro (${res.total_blocks} blocos)`
          : `Quebrado no bloco #${res.broken_at_index}`
      );
    } catch (err: any) {
      setLedgerStatus(`Erro: ${err?.message}`);
    }
  };

  return (
    <div className="p-6 space-y-6">
      <div className="bg-card border border-border rounded-lg p-5 flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-bold text-foreground">Copilot Gateway Hub (API Real v2.3)</h2>
          <p className="text-sm text-muted-foreground mt-1">
            Conecta o painel React aos servidores MCP, HumanGate (SQLite/PostgreSQL), RBAC (API Key/JWT), Gemini backend seguro, EUDR, Hierarquia e Ledger SHA-256.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <span
            className={`px-3 py-1 rounded-full text-xs font-semibold ${
              health ? 'bg-green-500/20 text-green-400' : 'bg-red-500/20 text-red-400'
            }`}
          >
            {health ? `Gateway Online v${health.version}` : 'Gateway Offline'}
          </span>
          {health?.storage_backend && (
            <span className="px-3 py-1 rounded-full text-xs font-semibold bg-blue-500/20 text-blue-300">
              DB: {health.storage_backend}
            </span>
          )}
          {identity && (
            <span className="px-3 py-1 rounded-full text-xs font-semibold bg-muted text-foreground">
              {identity.actor_id} ({identity.role}/{identity.auth_method})
            </span>
          )}
          {health && (
            <span
              className={`px-3 py-1 rounded-full text-xs font-semibold ${
                health.ai_configured
                  ? 'bg-emerald-500/20 text-emerald-300'
                  : 'bg-yellow-500/20 text-yellow-300'
              }`}
            >
              {health.ai_configured ? 'IA Backend Ativa' : 'IA Backend sem chave'}
            </span>
          )}
          <button
            type="button"
            onClick={refreshAll}
            className="px-3 py-1.5 text-xs font-semibold rounded-md border border-border bg-muted hover:opacity-90"
          >
            Atualizar
          </button>
        </div>
      </div>

      {/* RBAC Auth Configuration */}
      <form
        onSubmit={handleApplyAuth}
        className="bg-card border border-border rounded-lg p-4 flex flex-wrap items-end gap-3 text-sm"
      >
        <label className="space-y-1 flex-1 min-w-[180px]">
          <span className="text-xs text-muted-foreground">API Key RBAC (opcional)</span>
          <input
            type="password"
            autoComplete="off"
            value={apiKeyInput}
            onChange={(e) => setApiKeyInput(e.target.value)}
            placeholder="X-API-Key"
            className="w-full px-3 py-2 rounded border border-border bg-background"
          />
        </label>
        <label className="space-y-1 flex-1 min-w-[180px]">
          <span className="text-xs text-muted-foreground">Bearer JWT (OAuth2/Supabase)</span>
          <input
            type="password"
            autoComplete="off"
            value={bearerInput}
            onChange={(e) => setBearerInput(e.target.value)}
            placeholder="Authorization: Bearer ..."
            className="w-full px-3 py-2 rounded border border-border bg-background"
          />
        </label>
        <label className="space-y-1 w-48">
          <span className="text-xs text-muted-foreground">Actor ID (local)</span>
          <input
            type="text"
            autoComplete="username"
            value={actorInput}
            onChange={(e) => setActorInput(e.target.value)}
            placeholder="ex.: gestor.agrolog"
            className="w-full px-3 py-2 rounded border border-border bg-background"
          />
        </label>
        <button
          type="submit"
          className="px-4 py-2 rounded-md border border-border bg-muted text-xs font-semibold hover:opacity-90"
        >
          Aplicar Credenciais
        </button>
      </form>

      {offlineError && (
        <div className="bg-yellow-500/10 border border-yellow-500/30 rounded-lg p-4 text-sm text-yellow-200">
          Gateway não encontrado ({offlineError}). Inicie na raiz do repositório:
          <code className="block mt-2 font-mono text-xs bg-black/30 p-2 rounded">
            .venv/bin/uvicorn gateway.main:app --host 127.0.0.1 --port 8000
          </code>
        </div>
      )}

      {authError && (
        <div className="bg-red-500/10 border border-red-500/30 rounded-lg p-4 text-sm text-red-300" role="alert">
          Acesso restrito ({authError}). Informe uma API Key válida acima e clique em <strong>Aplicar Credenciais</strong>.
        </div>
      )}

      {status && (
        <div className="grid grid-cols-2 md:grid-cols-6 gap-3">
          <div className="bg-card border border-border rounded-lg p-3">
            <div className="text-xs text-muted-foreground">Auth RBAC</div>
            <div className="text-lg font-bold">{status.auth_enforced ? 'Ativo' : 'Local'}</div>
          </div>
          <div className="bg-card border border-border rounded-lg p-3">
            <div className="text-xs text-muted-foreground">Skills</div>
            <div className="text-lg font-bold">{status.skills_loaded}</div>
          </div>
          <div className="bg-card border border-border rounded-lg p-3">
            <div className="text-xs text-muted-foreground">Sandbox</div>
            <div className="text-lg font-bold">{status.sandbox_files} arq.</div>
          </div>
          <div className="bg-card border border-border rounded-lg p-3">
            <div className="text-xs text-muted-foreground">Dossiês SQLite</div>
            <div className="text-lg font-bold">{status.dossiers_stored}</div>
          </div>
          <div className="bg-card border border-border rounded-lg p-3">
            <div className="text-xs text-muted-foreground">Blocos SHA-256</div>
            <div className="text-lg font-bold">{status.ledger_blocks}</div>
          </div>
          <div className="bg-card border border-border rounded-lg p-3">
            <div className="text-xs text-muted-foreground">Aprendizado</div>
            <div className="text-lg font-bold">{status.learning_events} ev.</div>
          </div>
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Dossier & Hierarchy Controls */}
        <div className="bg-card border border-border rounded-lg p-5 space-y-4">
          <h3 className="font-bold text-foreground">Dossiê de Exportação &amp; Perfil Contratual</h3>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-sm">
            <label className="space-y-1">
              <span className="text-xs text-muted-foreground">Lote ID</span>
              <input value={loteId} onChange={(e) => setLoteId(e.target.value)} className="w-full px-3 py-2 rounded border border-border bg-background" />
            </label>
            <label className="space-y-1">
              <span className="text-xs text-muted-foreground">Perfil Contratual</span>
              <select value={perfil} onChange={(e) => setPerfil(e.target.value)} className="w-full px-3 py-2 rounded border border-border bg-background">
                <option value="padrao_exportacao_soja">Padrão Exportação Soja</option>
                <option value="milho_cooperativa_pr">Milho Cooperativa PR</option>
                <option value="soja_premium_eudr">Soja Premium EUDR</option>
              </select>
            </label>
            <label className="space-y-1">
              <span className="text-xs text-muted-foreground">NF-e XML (sandbox)</span>
              <select value={nfePath} onChange={(e) => setNfePath(e.target.value)} className="w-full px-3 py-2 rounded border border-border bg-background">
                <option value="">(nenhum)</option>
                {files.filter((f) => f.format === 'xml').map((f) => (
                  <option key={f.relative_path} value={f.relative_path}>{f.relative_path}</option>
                ))}
              </select>
            </label>
            <label className="space-y-1">
              <span className="text-xs text-muted-foreground">CT-e XML (sandbox)</span>
              <select value={ctePath} onChange={(e) => setCtePath(e.target.value)} className="w-full px-3 py-2 rounded border border-border bg-background">
                <option value="">(nenhum)</option>
                {files.filter((f) => f.format === 'xml').map((f) => (
                  <option key={f.relative_path} value={f.relative_path}>{f.relative_path}</option>
                ))}
              </select>
            </label>
            <label className="space-y-1">
              <span className="text-xs text-muted-foreground">Planilha Balança (CSV/XLSX)</span>
              <select value={weighbillPath} onChange={(e) => setWeighbillPath(e.target.value)} className="w-full px-3 py-2 rounded border border-border bg-background">
                <option value="">(nenhum)</option>
                {files.filter((f) => f.format === 'csv' || f.format === 'xlsx').map((f) => (
                  <option key={f.relative_path} value={f.relative_path}>{f.relative_path}</option>
                ))}
              </select>
            </label>
            <div className="grid grid-cols-2 gap-2">
              <label className="space-y-1">
                <span className="text-xs text-muted-foreground">FOB USD/t</span>
                <input type="number" value={fobUsd} onChange={(e) => setFobUsd(Number(e.target.value))} className="w-full px-2 py-2 rounded border border-border bg-background" />
              </label>
              <label className="space-y-1">
                <span className="text-xs text-muted-foreground">Câmbio</span>
                <input type="number" step="0.01" value={fxRate} onChange={(e) => setFxRate(Number(e.target.value))} className="w-full px-2 py-2 rounded border border-border bg-background" />
              </label>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <button type="button" disabled={loading || !health} onClick={handleRunDossier} className="px-4 py-2 rounded-md bg-agrolog-green text-black font-semibold text-sm disabled:opacity-50">
              Gerar Dossiê Auditável
            </button>
            <button
              type="button"
              disabled={loading || !health}
              onClick={handleExportHtml}
              className="px-4 py-2 rounded-md border border-border text-sm font-medium hover:bg-muted disabled:opacity-50"
            >
              Exportar HTML/PDF
            </button>
            <button type="button" onClick={handleVerifyLedger} className="px-4 py-2 rounded-md border border-border text-sm font-medium hover:bg-muted">
              Verificar Ledger ({ledgerStatus})
            </button>
            <label className="px-3 py-2 rounded-md border border-border bg-muted text-xs font-semibold cursor-pointer hover:opacity-90">
              Enviar XML/CSV/XLSX
              <input type="file" accept=".xml,.csv,.xlsx" onChange={handleSandboxUpload} className="sr-only" disabled={loading || !health} />
            </label>
          </div>

          <div className="pt-4 border-t border-border space-y-2">
            <h4 className="font-semibold text-sm">Hierarquia Multi-Agente (Pesquisa → Arquiteto → Especialistas → Crítico → Aprendizado)</h4>
            <input value={objective} onChange={(e) => setObjective(e.target.value)} className="w-full px-3 py-2 text-sm rounded border border-border bg-background" />
            <button type="button" disabled={loading || !health} onClick={handleRunHierarchy} className="px-4 py-2 rounded-md bg-agrolog-blue text-white font-semibold text-sm disabled:opacity-50">
              Executar Ciclo Hierárquico
            </button>
          </div>
        </div>

        {/* HumanGate Queue, EUDR & Learning */}
        <div className="bg-card border border-border rounded-lg p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="font-bold text-foreground">Fila HumanGate (SQLite)</h3>
            <input
              value={operatorId}
              onChange={(e) => setOperatorId(e.target.value)}
              placeholder="Decisor"
              className="px-2.5 py-1 text-xs rounded border border-border bg-background w-40"
            />
          </div>
          <div className="space-y-2 max-h-48 overflow-y-auto">
            {approvals.length === 0 ? (
              <p className="text-sm text-muted-foreground">Nenhuma aprovação pendente ou registrada.</p>
            ) : (
              approvals.map((a) => (
                <div key={a.approval_id} className="p-3 rounded border border-border bg-muted/40 flex flex-wrap items-center justify-between gap-2 text-xs">
                  <div>
                    <div className="font-mono font-bold">{a.approval_id} — {a.skill}</div>
                    <div className="text-muted-foreground">Status: {a.status} {a.decided_by ? `(${a.decided_by})` : ''}</div>
                  </div>
                  {a.status === 'PENDING' && (
                    <div className="flex gap-1.5">
                      <button type="button" onClick={() => handleDecision(a.approval_id, 'approve')} className="px-2.5 py-1 rounded bg-agrolog-green text-black font-semibold">Aprovar</button>
                      <button type="button" onClick={() => handleDecision(a.approval_id, 'reject')} className="px-2.5 py-1 rounded border border-red-500/40 text-red-400 font-semibold">Rejeitar</button>
                    </div>
                  )}
                </div>
              ))
            )}
          </div>

          <div className="pt-3 border-t border-border space-y-2 text-sm">
            <h4 className="font-semibold text-sm">Validador EUDR (Pré-DDS)</h4>
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
              <input
                value={carCode}
                onChange={(e) => setCarCode(e.target.value)}
                placeholder="Código CAR"
                className="sm:col-span-2 px-2.5 py-1.5 text-xs rounded border border-border bg-background font-mono"
              />
              <input
                type="number"
                step="0.1"
                min="0.1"
                value={eudrAreaHa}
                onChange={(e) => setEudrAreaHa(Number(e.target.value))}
                placeholder="Área (ha)"
                className="px-2.5 py-1.5 text-xs rounded border border-border bg-background"
              />
            </div>
            <textarea
              value={eudrGeoJson}
              onChange={(e) => setEudrGeoJson(e.target.value)}
              rows={3}
              className="w-full px-2.5 py-1.5 text-xs rounded border border-border bg-background font-mono"
            />
            <label className="inline-flex items-center gap-2 text-xs text-muted-foreground cursor-pointer">
              <input
                type="checkbox"
                checked={allowLiveSatellite}
                onChange={(e) => setAllowLiveSatellite(e.target.checked)}
              />
              Consultar INPE TerraBrasilis WFS (live, fail-closed)
            </label>
            <button
              type="button"
              disabled={loading || !health}
              onClick={handleValidateEudr}
              className="px-3 py-1.5 rounded-md border border-border bg-muted text-xs font-semibold hover:opacity-90 disabled:opacity-50"
            >
              Validar Geometria EUDR
            </button>
          </div>

          {insights && (
            <div className="pt-3 border-t border-border space-y-2">
              <h4 className="font-semibold text-sm">Insights de Aprendizado Contínuo</h4>
              <ul className="list-disc pl-5 text-xs text-muted-foreground space-y-1">
                {insights.recommendations.map((rec, i) => (
                  <li key={i}>{rec}</li>
                ))}
              </ul>
            </div>
          )}
        </div>
      </div>

      {outputJson && (
        <div className="bg-card border border-border rounded-lg p-4">
          <h3 className="text-sm font-semibold mb-2">Último Retorno JSON do Gateway</h3>
          <pre className="text-xs font-mono bg-muted/50 p-3 rounded overflow-x-auto max-h-96">{outputJson}</pre>
        </div>
      )}
    </div>
  );
};

export default CopilotGatewayHub;
