import React, { useEffect, useState } from 'react';
import {
  ApprovalRecord,
  GatewayHealth,
  LearningInsights,
  SandboxFile,
  decideApproval,
  getApprovals,
  getGatewayHealth,
  getLearningInsights,
  getSandboxFiles,
  runExportDossier,
  runHierarchy,
  verifyLedger,
} from '../services/gatewayService';

const CopilotGatewayHub: React.FC = () => {
  const [health, setHealth] = useState<GatewayHealth | null>(null);
  const [offlineError, setOfflineError] = useState<string | null>(null);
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

  // Hierarchy inputs
  const [objective, setObjective] = useState<string>(
    'Auditar NF-e de soja para exportação UE (EUDR), validar quebra contratual e risco pós-colheita'
  );
  const [outputJson, setOutputJson] = useState<string>('');
  const [loading, setLoading] = useState<boolean>(false);

  const refreshAll = async () => {
    try {
      const [h, f, a, l] = await Promise.all([
        getGatewayHealth(),
        getSandboxFiles(),
        getApprovals(),
        getLearningInsights(),
      ]);
      setHealth(h);
      setOfflineError(null);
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
      setHealth(null);
      setOfflineError(err?.message || 'Gateway offline');
    }
  };

  useEffect(() => {
    refreshAll();
  }, []);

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
      const res = await decideApproval(id, action, operatorId, `Decidido via React Dashboard (${action})`);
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
          <h2 className="text-xl font-bold text-foreground">Copilot Gateway Hub (API Real v2.0)</h2>
          <p className="text-sm text-muted-foreground mt-1">
            Conecta o painel React diretamente aos servidores MCP, HumanGate SQLite, EUDR, Hierarquia Multi-Agente e Ledger SHA-256.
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
          <button
            type="button"
            onClick={refreshAll}
            className="px-3 py-1.5 text-xs font-semibold rounded-md border border-border bg-muted hover:opacity-90"
          >
            Atualizar
          </button>
        </div>
      </div>

      {offlineError && (
        <div className="bg-yellow-500/10 border border-yellow-500/30 rounded-lg p-4 text-sm text-yellow-200">
          Gateway não encontrado ({offlineError}). Inicie na raiz do repositório:
          <code className="block mt-2 font-mono text-xs bg-black/30 p-2 rounded">
            .venv/bin/uvicorn gateway.main:app --host 127.0.0.1 --port 8000
          </code>
        </div>
      )}

      {health && (
        <div className="grid grid-cols-2 md:grid-cols-5 gap-3">
          <div className="bg-card border border-border rounded-lg p-3">
            <div className="text-xs text-muted-foreground">Skills</div>
            <div className="text-lg font-bold">{health.skills_loaded}</div>
          </div>
          <div className="bg-card border border-border rounded-lg p-3">
            <div className="text-xs text-muted-foreground">Sandbox</div>
            <div className="text-lg font-bold">{health.sandbox_files} arq.</div>
          </div>
          <div className="bg-card border border-border rounded-lg p-3">
            <div className="text-xs text-muted-foreground">Dossiês SQLite</div>
            <div className="text-lg font-bold">{health.dossiers_stored}</div>
          </div>
          <div className="bg-card border border-border rounded-lg p-3">
            <div className="text-xs text-muted-foreground">Blocos SHA-256</div>
            <div className="text-lg font-bold">{health.ledger_blocks}</div>
          </div>
          <div className="bg-card border border-border rounded-lg p-3">
            <div className="text-xs text-muted-foreground">Aprendizado</div>
            <div className="text-lg font-bold">{health.learning_events} eventos</div>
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

          <div className="flex flex-wrap gap-2">
            <button type="button" disabled={loading || !health} onClick={handleRunDossier} className="px-4 py-2 rounded-md bg-agrolog-green text-black font-semibold text-sm disabled:opacity-50">
              Gerar Dossiê Auditável
            </button>
            <a
              href={`/api/v1/dossier/${encodeURIComponent(loteId)}/export?format=html`}
              target="_blank"
              rel="noreferrer"
              className="px-4 py-2 rounded-md border border-border text-sm font-medium hover:bg-muted"
            >
              Exportar HTML/PDF
            </a>
            <button type="button" onClick={handleVerifyLedger} className="px-4 py-2 rounded-md border border-border text-sm font-medium hover:bg-muted">
              Verificar Ledger ({ledgerStatus})
            </button>
          </div>

          <div className="pt-4 border-t border-border space-y-2">
            <h4 className="font-semibold text-sm">Hierarquia Multi-Agente (Pesquisa → Arquiteto → Especialistas → Crítico → Aprendizado)</h4>
            <input value={objective} onChange={(e) => setObjective(e.target.value)} className="w-full px-3 py-2 text-sm rounded border border-border bg-background" />
            <button type="button" disabled={loading || !health} onClick={handleRunHierarchy} className="px-4 py-2 rounded-md bg-agrolog-blue text-white font-semibold text-sm disabled:opacity-50">
              Executar Ciclo Hierárquico
            </button>
          </div>
        </div>

        {/* HumanGate Queue & Learning */}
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
          <div className="space-y-2 max-h-56 overflow-y-auto">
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
