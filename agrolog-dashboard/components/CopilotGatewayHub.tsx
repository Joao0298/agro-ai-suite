import React, { useEffect, useState } from 'react';
import EudrGeoMap from './EudrGeoMap';
import {
  ActorIdentity,
  ApprovalRecord,
  ArbitrageResult,
  GatewayHealth,
  GatewayStatus,
  LearningInsights,
  RoiSummary,
  SandboxFile,
  VrpSolveResult,
  configureGatewayAuth,
  decideApproval,
  downloadEudrPackageZip,
  exportDossierHtml,
  exportRoiCsv,
  getApprovals,
  getAuthMe,
  getConfiguredGatewayAuth,
  getGatewayHealth,
  getGatewayStatus,
  getLearningInsights,
  getRoiAnalytics,
  getSandboxFiles,
  ocrWeighbillMedia,
  runExportDossier,
  runHierarchy,
  runMultiPortArbitrage,
  solveVrpDeterministic,
  uploadSandboxFile,
  validateEudr,
  verifyLedger,
} from '../services/gatewayService';

type HubTab = 'dossier' | 'arbitrage' | 'eudr' | 'saas';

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

const DEFAULT_VRP_STOPS = JSON.stringify(
  [
    { id: 'PED-01', name: 'Silo Toledo Norte', lat: -24.68, lon: -53.74, demand_ton: 18, window_start_h: 6, window_end_h: 14 },
    { id: 'PED-02', name: 'Armazém Cascavel', lat: -24.96, lon: -53.46, demand_ton: 16, window_start_h: 8, window_end_h: 18 },
    { id: 'PED-03', name: 'Cooperativa Marechal', lat: -24.56, lon: -54.06, demand_ton: 20, window_start_h: 7, window_end_h: 16 },
    { id: 'PED-04', name: 'Fazenda Palotina', lat: -24.28, lon: -53.84, demand_ton: 15, window_start_h: 6, window_end_h: 17 },
  ],
  null,
  2
);

const formatBrl = (value: number) =>
  new Intl.NumberFormat('pt-BR', { style: 'currency', currency: 'BRL' }).format(value);

const CopilotGatewayHub: React.FC = () => {
  const initialAuth = getConfiguredGatewayAuth();
  const [activeTab, setActiveTab] = useState<HubTab>('dossier');
  const [apiKeyInput, setApiKeyInput] = useState<string>(initialAuth.apiKey || '');
  const [bearerInput, setBearerInput] = useState<string>(initialAuth.bearerToken || '');
  const [actorInput, setActorInput] = useState<string>(initialAuth.actorId || '');
  const [tenantInput, setTenantInput] = useState<string>(initialAuth.tenantId || 'default');
  const [identity, setIdentity] = useState<ActorIdentity | null>(null);
  const [health, setHealth] = useState<GatewayHealth | null>(null);
  const [status, setStatus] = useState<GatewayStatus | null>(null);
  const [offlineError, setOfflineError] = useState<string | null>(null);
  const [authError, setAuthError] = useState<string | null>(null);
  const [files, setFiles] = useState<SandboxFile[]>([]);
  const [approvals, setApprovals] = useState<ApprovalRecord[]>([]);
  const [insights, setInsights] = useState<LearningInsights | null>(null);
  const [roi, setRoi] = useState<RoiSummary | null>(null);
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

  // Arbitrage & VRP inputs
  const [arbOrigin, setArbOrigin] = useState<string>('toledo_pr');
  const [arbMoisture, setArbMoisture] = useState<number>(15.2);
  const [arbWeightKg, setArbWeightKg] = useState<number>(38000);
  const [arbAxles, setArbAxles] = useState<number>(9);
  const [arbEmptyReturn, setArbEmptyReturn] = useState<boolean>(false);
  const [arbResult, setArbResult] = useState<ArbitrageResult | null>(null);
  const [vrpCapacity, setVrpCapacity] = useState<number>(37);
  const [vrpWeather, setVrpWeather] = useState<string>('bom');
  const [vrpStopsText, setVrpStopsText] = useState<string>(DEFAULT_VRP_STOPS);
  const [vrpResult, setVrpResult] = useState<VrpSolveResult | null>(null);

  // EUDR inputs
  const [carCode, setCarCode] = useState<string>('PR-4127700-0123456789ABCDEF0123456789ABCDEF');
  const [eudrAreaHa, setEudrAreaHa] = useState<number>(25);
  const [eudrGeoJson, setEudrGeoJson] = useState<string>(DEFAULT_EUDR_GEOJSON);
  const [allowLiveSatellite, setAllowLiveSatellite] = useState<boolean>(false);
  const [eudrLastMeta, setEudrLastMeta] = useState<{
    compliant?: boolean | null;
    verified?: boolean;
    satStatus?: string;
  }>({});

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
      const [me, st, f, a, l, r] = await Promise.all([
        getAuthMe(),
        getGatewayStatus(),
        getSandboxFiles(),
        getApprovals(),
        getLearningInsights(),
        getRoiAnalytics(),
      ]);
      setIdentity(me);
      setStatus(st);
      setAuthError(null);
      setFiles(f.files || []);
      setApprovals((a.approvals || []).slice().reverse());
      setInsights(l);
      setRoi(r);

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
      tenantId: tenantInput.trim() || undefined,
    });
    if (actorInput.trim()) setOperatorId(actorInput.trim());
    await refreshAll();
  };

  const fileToBase64 = async (file: File): Promise<string> => {
    const buf = await file.arrayBuffer();
    const bytes = new Uint8Array(buf);
    let binary = '';
    for (let i = 0; i < bytes.length; i++) binary += String.fromCharCode(bytes[i]);
    return btoa(binary);
  };

  const handleSandboxUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setLoading(true);
    try {
      const b64 = await fileToBase64(file);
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

  const handleOcrUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setLoading(true);
    try {
      const b64 = await fileToBase64(file);
      const res = await ocrWeighbillMedia({
        content_base64: b64,
        mime_type: file.type || 'image/jpeg',
        filename: file.name,
        lote_id: loteId,
      });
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
      const geom = (() => {
        try {
          return JSON.parse(eudrGeoJson);
        } catch {
          return null;
        }
      })();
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
        eudr_input: geom
          ? { car_code: carCode.trim(), geojson_geometry: geom, area_ha_declarada: eudrAreaHa, cultura: 'soja' }
          : null,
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

  const handleDownloadEudrZip = async () => {
    setLoading(true);
    try {
      const blob = await downloadEudrPackageZip(loteId);
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `eudr_traces_${loteId}.zip`;
      a.click();
      setTimeout(() => URL.revokeObjectURL(url), 30_000);
    } catch (err: any) {
      setOutputJson(JSON.stringify({ error: err?.message }, null, 2));
    } finally {
      setLoading(false);
    }
  };

  const handleRunArbitrage = async () => {
    setLoading(true);
    try {
      const res = await runMultiPortArbitrage({
        origem: arbOrigin,
        peso_bruto_kg: arbWeightKg,
        umidade_percentual: arbMoisture,
        impureza_percentual: 1.0,
        contrato_perfil: perfil,
        fob_usd_tonelada: fobUsd,
        cambio_brl_usd: fxRate,
        eixos: arbAxles,
        retorno_vazio: arbEmptyReturn,
      });
      setArbResult(res);
      setOutputJson(JSON.stringify(res, null, 2));
    } catch (err: any) {
      setOutputJson(JSON.stringify({ error: err?.message }, null, 2));
    } finally {
      setLoading(false);
    }
  };

  const handleSolveVrp = async () => {
    setLoading(true);
    try {
      const stops = JSON.parse(vrpStopsText);
      const res = await solveVrpDeterministic({
        depot: { id: 'DEPOT-TOLEDO', name: 'Toledo/PR', lat: -24.7136, lon: -53.7431 },
        stops,
        vehicle_capacity_ton: vrpCapacity,
        clima: vrpWeather,
        rain_days: vrpWeather === 'bom' ? 0 : 2,
        eixos: arbAxles,
        explain_with_ai: true,
      });
      setVrpResult(res);
      setOutputJson(JSON.stringify(res, null, 2));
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
      const sat = (data.satellite_check || {}) as Record<string, any>;
      setEudrLastMeta({
        compliant: Boolean(data.compliant_geometry),
        verified: Boolean(data.official_satellite_verified),
        satStatus: String(sat.status || ''),
      });
      setOutputJson(JSON.stringify(data, null, 2));
      await refreshAll();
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
          umidade_percentual: arbMoisture,
          impureza_percentual: 1.4,
          peso_bruto_kg: arbWeightKg,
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

  const handleExportRoiCsv = async () => {
    try {
      const csv = await exportRoiCsv();
      const blob = new Blob([csv], { type: 'text/csv;charset=utf-8' });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `agrolog_roi_${identity?.tenant_id || 'default'}.csv`;
      a.click();
      setTimeout(() => URL.revokeObjectURL(url), 30_000);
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
    <div className="p-6 space-y-5">
      {/* Header */}
      <div className="bg-card border border-border rounded-lg p-5 flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-bold text-foreground">Copilot Gateway Hub (API Real v3.0)</h2>
          <p className="text-sm text-muted-foreground mt-1">
            WhatsApp/OCR, Arbitragem ANTT 5 Portos, Solver VRP 2-opt, EUDR TRACES ZIP, Mapa WGS84 e SaaS Multi-Tenant com ROI.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <span
            className={`px-3 py-1 rounded-full text-xs font-semibold ${
              health ? 'bg-green-500/20 text-green-400' : 'bg-red-500/20 text-red-400'
            }`}
          >
            {health ? `Gateway v${health.version}` : 'Offline'}
          </span>
          {identity && (
            <span className="px-3 py-1 rounded-full text-xs font-semibold bg-blue-500/20 text-blue-300">
              Tenant: {identity.tenant_id || 'default'}
            </span>
          )}
          {identity && (
            <span className="px-3 py-1 rounded-full text-xs font-semibold bg-muted text-foreground">
              {identity.actor_id} ({identity.role})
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

      {/* RBAC + Tenant Auth Bar */}
      <form
        onSubmit={handleApplyAuth}
        className="bg-card border border-border rounded-lg p-4 flex flex-wrap items-end gap-3 text-sm"
      >
        <label className="space-y-1 flex-1 min-w-[150px]">
          <span className="text-xs text-muted-foreground">API Key RBAC</span>
          <input type="password" autoComplete="off" value={apiKeyInput} onChange={(e) => setApiKeyInput(e.target.value)} placeholder="X-API-Key" className="w-full px-3 py-1.5 rounded border border-border bg-background" />
        </label>
        <label className="space-y-1 flex-1 min-w-[150px]">
          <span className="text-xs text-muted-foreground">Bearer JWT</span>
          <input type="password" autoComplete="off" value={bearerInput} onChange={(e) => setBearerInput(e.target.value)} placeholder="Authorization" className="w-full px-3 py-1.5 rounded border border-border bg-background" />
        </label>
        <label className="space-y-1 w-40">
          <span className="text-xs text-muted-foreground">Actor ID (local)</span>
          <input type="text" value={actorInput} onChange={(e) => setActorInput(e.target.value)} placeholder="gestor.agrolog" className="w-full px-3 py-1.5 rounded border border-border bg-background" />
        </label>
        <label className="space-y-1 w-36">
          <span className="text-xs text-muted-foreground">Tenant ID (local)</span>
          <input type="text" value={tenantInput} onChange={(e) => setTenantInput(e.target.value)} placeholder="default" className="w-full px-3 py-1.5 rounded border border-border bg-background font-mono" />
        </label>
        <button type="submit" className="px-4 py-1.5 rounded-md border border-border bg-muted text-xs font-semibold hover:opacity-90">
          Aplicar
        </button>
      </form>

      {offlineError && (
        <div className="bg-yellow-500/10 border border-yellow-500/30 rounded-lg p-4 text-sm text-yellow-200">
          Gateway offline ({offlineError}). Inicie: <code className="font-mono text-xs">.venv/bin/uvicorn gateway.main:app --host 127.0.0.1 --port 8000</code>
        </div>
      )}

      {authError && (
        <div className="bg-red-500/10 border border-red-500/30 rounded-lg p-4 text-sm text-red-300" role="alert">
          Acesso restrito ({authError}).
        </div>
      )}

      {/* Sub-navigation */}
      <div className="flex flex-wrap gap-2 border-b border-border pb-2">
        {(
          [
            { id: 'dossier', label: 'Dossiê, Piloto & OCR' },
            { id: 'arbitrage', label: 'Arbitragem & VRP' },
            { id: 'eudr', label: 'EUDR & Mapa' },
            { id: 'saas', label: 'HumanGate, ROI & Aprendizado' },
          ] as { id: HubTab; label: string }[]
        ).map((tab) => (
          <button
            key={tab.id}
            type="button"
            onClick={() => setActiveTab(tab.id)}
            className={`px-4 py-2 text-xs font-semibold rounded-md transition-colors ${
              activeTab === tab.id
                ? 'bg-agrolog-green text-black'
                : 'bg-muted/60 text-muted-foreground hover:text-foreground'
            }`}
          >
            {tab.label}
          </button>
        ))}
      </div>

      {/* Tab 1: Dossier, Pilot & OCR */}
      {activeTab === 'dossier' && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
          <div className="bg-card border border-border rounded-lg p-5 space-y-4">
            <h3 className="font-bold text-foreground">Dossiê Auditável &amp; SEFAZ Mod-11</h3>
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
            <div className="flex flex-wrap gap-2">
              <button type="button" disabled={loading || !health} onClick={handleRunDossier} className="px-4 py-2 rounded-md bg-agrolog-green text-black font-semibold text-xs disabled:opacity-50">
                Gerar Dossiê Auditável
              </button>
              <button type="button" disabled={loading || !health} onClick={handleExportHtml} className="px-3 py-2 rounded-md border border-border text-xs font-medium hover:bg-muted disabled:opacity-50">
                Exportar HTML/PDF
              </button>
              <button type="button" onClick={handleVerifyLedger} className="px-3 py-2 rounded-md border border-border text-xs font-medium hover:bg-muted">
                Ledger ({ledgerStatus})
              </button>
              <label className="px-3 py-2 rounded-md border border-border bg-muted text-xs font-semibold cursor-pointer hover:opacity-90">
                Enviar XML/CSV/XLSX
                <input type="file" accept=".xml,.csv,.xlsx" onChange={handleSandboxUpload} className="sr-only" disabled={loading || !health} />
              </label>
            </div>
          </div>

          <div className="bg-card border border-border rounded-lg p-5 space-y-4">
            <h3 className="font-bold text-foreground">OCR Multimodal de Ticket &amp; Canal WhatsApp</h3>
            <p className="text-xs text-muted-foreground">
              Envie foto (JPG/PNG/WebP) ou PDF de ticket de balança para extração via Gemini backend seguro. Confiança &lt; 85% ou umidade &gt; 14% abre automaticamente revisão no HumanGate.
            </p>
            <label className="block border-2 border-dashed border-border rounded-lg p-6 text-center cursor-pointer hover:bg-muted/30">
              <span className="text-sm font-semibold text-foreground block">
                Selecionar Foto ou PDF do Ticket de Balança
              </span>
              <span className="text-xs text-muted-foreground block mt-1">
                Endpoint: <code>POST /api/v1/ai/ocr-weighbill</code> (máx. 8 MB)
              </span>
              <input type="file" accept="image/jpeg,image/png,image/webp,application/pdf" onChange={handleOcrUpload} className="sr-only" disabled={loading || !health} />
            </label>
            <div className="p-3 rounded border border-border bg-muted/30 text-xs space-y-1">
              <div className="font-semibold">Webhook WhatsApp (Meta Cloud API / Evolution API)</div>
              <div className="font-mono text-[11px] text-muted-foreground">
                GET/POST /api/v1/channels/whatsapp/webhook
              </div>
              <div className="text-muted-foreground">
                Assinatura HMAC X-Hub-Signature-256: <strong>{status?.whatsapp_webhook_hmac ? 'Ativa' : 'Usando RBAC'}</strong>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Tab 2: Multi-Port Arbitrage & Deterministic VRP */}
      {activeTab === 'arbitrage' && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
          <div className="bg-card border border-border rounded-lg p-5 space-y-4">
            <h3 className="font-bold text-foreground">Arbitragem Multi-Porto (5 Portos + Piso ANTT)</h3>
            <div className="grid grid-cols-2 sm:grid-cols-3 gap-2 text-xs">
              <label className="space-y-1">
                <span className="text-muted-foreground">Origem</span>
                <select value={arbOrigin} onChange={(e) => setArbOrigin(e.target.value)} className="w-full px-2 py-1.5 rounded border border-border bg-background">
                  <option value="toledo_pr">Toledo/PR</option>
                  <option value="cascavel_pr">Cascavel/PR</option>
                  <option value="sorriso_mt">Sorriso/MT</option>
                  <option value="rio_verde_go">Rio Verde/GO</option>
                  <option value="lem_ba">LEM/BA</option>
                </select>
              </label>
              <label className="space-y-1">
                <span className="text-muted-foreground">Peso Bruto (kg)</span>
                <input type="number" value={arbWeightKg} onChange={(e) => setArbWeightKg(Number(e.target.value))} className="w-full px-2 py-1.5 rounded border border-border bg-background" />
              </label>
              <label className="space-y-1">
                <span className="text-muted-foreground">Umidade (%)</span>
                <input type="number" step="0.1" value={arbMoisture} onChange={(e) => setArbMoisture(Number(e.target.value))} className="w-full px-2 py-1.5 rounded border border-border bg-background" />
              </label>
              <label className="space-y-1">
                <span className="text-muted-foreground">Eixos ANTT</span>
                <select value={arbAxles} onChange={(e) => setArbAxles(Number(e.target.value))} className="w-full px-2 py-1.5 rounded border border-border bg-background">
                  <option value={5}>5 eixos</option>
                  <option value={6}>6 eixos</option>
                  <option value={7}>7 eixos</option>
                  <option value={9}>9 eixos</option>
                </select>
              </label>
              <label className="flex items-center gap-1.5 pt-4 cursor-pointer">
                <input type="checkbox" checked={arbEmptyReturn} onChange={(e) => setArbEmptyReturn(e.target.checked)} />
                <span>Retorno vazio</span>
              </label>
              <div className="pt-3">
                <button type="button" disabled={loading || !health} onClick={handleRunArbitrage} className="w-full px-3 py-1.5 rounded bg-agrolog-green text-black font-semibold disabled:opacity-50">
                  Simular 5 Portos
                </button>
              </div>
            </div>

            {arbResult && (
              <div className="space-y-3 text-xs">
                <div className="p-2.5 rounded border border-emerald-500/30 bg-emerald-500/10 text-emerald-200">
                  Melhor: <strong>{arbResult.melhor_corredor.porto_nome}</strong> ({formatBrl(arbResult.melhor_corredor.paridade_liquida_brl_saca)}/sc) — Ganho vs pior: <strong>{formatBrl(arbResult.ganho_total_lote_brl)}</strong> no lote.
                </div>
                <div className="overflow-x-auto">
                  <table className="w-full text-left border-collapse">
                    <thead>
                      <tr className="border-b border-border text-muted-foreground">
                        <th className="py-1.5">#</th>
                        <th className="py-1.5">Porto</th>
                        <th className="py-1.5">km</th>
                        <th className="py-1.5">Piso ANTT</th>
                        <th className="py-1.5">R$/sc</th>
                      </tr>
                    </thead>
                    <tbody>
                      {arbResult.ranking.map((row) => (
                        <tr key={row.porto_id} className="border-b border-border/50">
                          <td className="py-1.5 font-mono">{row.rank}</td>
                          <td className="py-1.5">{row.porto_nome}</td>
                          <td className="py-1.5 font-mono">{row.distancia_km}</td>
                          <td className="py-1.5 font-mono">{formatBrl(row.piso_minimo_antt_brl)}</td>
                          <td className="py-1.5 font-mono font-bold">{formatBrl(row.paridade_liquida_brl_saca)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                <p className="text-[11px] text-muted-foreground">
                  Stress frete +10%: <strong>{formatBrl(arbResult.sensitivity.stress_frete_plus_10_pct_brl_saca)}/sc</strong>. {arbResult.note}
                </p>
              </div>
            )}
          </div>

          <div className="bg-card border border-border rounded-lg p-5 space-y-4">
            <h3 className="font-bold text-foreground">Solver VRP Determinístico (CVRPTW + 2-opt)</h3>
            <div className="grid grid-cols-3 gap-2 text-xs">
              <label className="space-y-1">
                <span className="text-muted-foreground">Capacidade (t)</span>
                <input type="number" value={vrpCapacity} onChange={(e) => setVrpCapacity(Number(e.target.value))} className="w-full px-2 py-1.5 rounded border border-border bg-background" />
              </label>
              <label className="space-y-1">
                <span className="text-muted-foreground">Clima</span>
                <select value={vrpWeather} onChange={(e) => setVrpWeather(e.target.value)} className="w-full px-2 py-1.5 rounded border border-border bg-background">
                  <option value="bom">Bom (68 km/h)</option>
                  <option value="chuva">Chuva (54 km/h)</option>
                  <option value="severo">Severo (40 km/h)</option>
                </select>
              </label>
              <div className="pt-4">
                <button type="button" disabled={loading || !health} onClick={handleSolveVrp} className="w-full px-3 py-1.5 rounded bg-agrolog-blue text-white font-semibold disabled:opacity-50">
                  Resolver VRP
                </button>
              </div>
            </div>
            <textarea
              value={vrpStopsText}
              onChange={(e) => setVrpStopsText(e.target.value)}
              rows={6}
              className="w-full px-2.5 py-2 text-[11px] rounded border border-border bg-background font-mono"
            />
            {vrpResult && (
              <div className="space-y-2 text-xs">
                <div className="grid grid-cols-3 gap-2">
                  <div className="p-2 rounded bg-muted/50">
                    <div className="text-muted-foreground">Veículos</div>
                    <div className="font-bold text-sm">{vrpResult.vehicles_used}</div>
                  </div>
                  <div className="p-2 rounded bg-muted/50">
                    <div className="text-muted-foreground">Economia</div>
                    <div className="font-bold text-sm text-green-400">{vrpResult.savings_percentage}% ({vrpResult.savings_km} km)</div>
                  </div>
                  <div className="p-2 rounded bg-muted/50">
                    <div className="text-muted-foreground">Piso ANTT Total</div>
                    <div className="font-bold text-sm">{formatBrl(vrpResult.antt_floor_total_brl)}</div>
                  </div>
                </div>
                {vrpResult.explanation && (
                  <p className="text-muted-foreground bg-muted/30 p-2.5 rounded border border-border">
                    {vrpResult.explanation}
                  </p>
                )}
              </div>
            )}
          </div>
        </div>
      )}

      {/* Tab 3: EUDR & GeoMap */}
      {activeTab === 'eudr' && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
          <div className="bg-card border border-border rounded-lg p-5 space-y-3 text-sm">
            <h3 className="font-bold text-foreground">Validador EUDR &amp; Pacote EU TRACES NT</h3>
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
              <input value={carCode} onChange={(e) => setCarCode(e.target.value)} placeholder="Código CAR" className="sm:col-span-2 px-2.5 py-2 text-xs rounded border border-border bg-background font-mono" />
              <input type="number" step="0.1" min="0.1" value={eudrAreaHa} onChange={(e) => setEudrAreaHa(Number(e.target.value))} placeholder="Área (ha)" className="px-2.5 py-2 text-xs rounded border border-border bg-background" />
            </div>
            <textarea value={eudrGeoJson} onChange={(e) => setEudrGeoJson(e.target.value)} rows={8} className="w-full px-2.5 py-2 text-xs rounded border border-border bg-background font-mono" />
            <label className="inline-flex items-center gap-2 text-xs text-muted-foreground cursor-pointer">
              <input type="checkbox" checked={allowLiveSatellite} onChange={(e) => setAllowLiveSatellite(e.target.checked)} />
              Consultar INPE TerraBrasilis WFS (live, fail-closed)
            </label>
            <div className="flex flex-wrap gap-2">
              <button type="button" disabled={loading || !health} onClick={handleValidateEudr} className="px-4 py-2 rounded-md bg-agrolog-green text-black text-xs font-semibold disabled:opacity-50">
                Validar Geometria EUDR
              </button>
              <button type="button" disabled={loading || !health} onClick={handleDownloadEudrZip} className="px-4 py-2 rounded-md border border-border bg-muted text-xs font-semibold hover:opacity-90 disabled:opacity-50">
                Baixar Pacote TRACES (.zip)
              </button>
            </div>
          </div>

          <EudrGeoMap
            geojsonText={eudrGeoJson}
            areaHa={eudrAreaHa}
            compliantGeometry={eudrLastMeta.compliant ?? null}
            officialSatelliteVerified={eudrLastMeta.verified ?? false}
            satelliteStatus={eudrLastMeta.satStatus}
          />
        </div>
      )}

      {/* Tab 4: HumanGate, SaaS ROI & Learning */}
      {activeTab === 'saas' && (
        <div className="space-y-5">
          {roi && (
            <div className="bg-card border border-border rounded-lg p-5 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h3 className="font-bold text-foreground">ROI Executivo SaaS — Tenant: {roi.tenant_id}</h3>
                  <p className="text-xs text-muted-foreground">
                    Valor protegido indicativo baseado em contagens reais do tenant (não vinculante contábil).
                  </p>
                </div>
                <button type="button" onClick={handleExportRoiCsv} className="px-3 py-1.5 rounded border border-border bg-muted text-xs font-semibold hover:opacity-90">
                  Exportar CSV Gerencial
                </button>
              </div>
              <div className="grid grid-cols-2 md:grid-cols-5 gap-3 text-sm">
                <div className="p-3 rounded border border-border bg-muted/30">
                  <div className="text-xs text-muted-foreground">Valor Protegido (est.)</div>
                  <div className="text-lg font-bold text-green-400">{formatBrl(roi.protected_value_brl)}</div>
                </div>
                <div className="p-3 rounded border border-border bg-muted/30">
                  <div className="text-xs text-muted-foreground">Dossiês Auditados</div>
                  <div className="text-lg font-bold">{roi.dossiers_audited}</div>
                </div>
                <div className="p-3 rounded border border-border bg-muted/30">
                  <div className="text-xs text-muted-foreground">Alertas Umidade</div>
                  <div className="text-lg font-bold">{roi.high_moisture_alerts}</div>
                </div>
                <div className="p-3 rounded border border-border bg-muted/30">
                  <div className="text-xs text-muted-foreground">Divergências Peso</div>
                  <div className="text-lg font-bold">{roi.weight_divergences_caught}</div>
                </div>
                <div className="p-3 rounded border border-border bg-muted/30">
                  <div className="text-xs text-muted-foreground">Taxa Aprovação</div>
                  <div className="text-lg font-bold">{roi.approval_rate_pct !== null ? `${roi.approval_rate_pct}%` : 'N/A'}</div>
                </div>
              </div>
            </div>
          )}

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
            <div className="bg-card border border-border rounded-lg p-5 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h3 className="font-bold text-foreground">Fila HumanGate (Multi-Tenant)</h3>
                <input value={operatorId} onChange={(e) => setOperatorId(e.target.value)} placeholder="Decisor" className="px-2.5 py-1 text-xs rounded border border-border bg-background w-40" />
              </div>
              <div className="space-y-2 max-h-56 overflow-y-auto">
                {approvals.length === 0 ? (
                  <p className="text-xs text-muted-foreground">Nenhuma aprovação registrada para este tenant.</p>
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
            </div>

            <div className="bg-card border border-border rounded-lg p-5 space-y-3">
              <h3 className="font-bold text-foreground">Hierarquia Multi-Agente &amp; Aprendizado</h3>
              <input value={objective} onChange={(e) => setObjective(e.target.value)} className="w-full px-3 py-2 text-xs rounded border border-border bg-background" />
              <button type="button" disabled={loading || !health} onClick={handleRunHierarchy} className="px-4 py-2 rounded-md bg-agrolog-blue text-white font-semibold text-xs disabled:opacity-50">
                Executar Ciclo Hierárquico
              </button>
              {insights && (
                <div className="pt-2 border-t border-border space-y-1">
                  <div className="text-xs font-semibold">Insights ({insights.total_events} eventos)</div>
                  <ul className="list-disc pl-5 text-xs text-muted-foreground space-y-1">
                    {insights.recommendations.map((rec, i) => (
                      <li key={i}>{rec}</li>
                    ))}
                  </ul>
                </div>
              )}
            </div>
          </div>
        </div>
      )}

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
