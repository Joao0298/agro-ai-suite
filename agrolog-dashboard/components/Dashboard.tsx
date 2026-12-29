import React, { useEffect, useState } from 'react';
import {
  BarChart,
  Bar,
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
  ResponsiveContainer,
} from 'recharts';
import { ActiveView } from '../types';
import KpiCard from './KpiCard';
import ChartCard from './ChartCard';
import { useTheme } from '../contexts/ThemeContext';
import {
  AlertRecord,
  GatewayHealth,
  GatewayStatus,
  RoiSummary,
  getAlerts,
  getApprovals,
  getDossiers,
  getGatewayHealth,
  getGatewayStatus,
  getIotSilos,
  getRoiAnalytics,
  ingestSiloTelemetry,
  sendTestAlert,
} from '../services/gatewayService';

const monthlyYieldRef = [
  { name: 'Jan 26', yield: 4500 },
  { name: 'Fev 26', yield: 4800 },
  { name: 'Mar 26', yield: 5200 },
  { name: 'Abr 26', yield: 5000 },
  { name: 'Mai 26', yield: 5600 },
  { name: 'Jun 26', yield: 6100 },
  { name: 'Jul 26', yield: 6800 },
  { name: 'Ago 26', yield: 7500 },
  { name: 'Set 26', yield: 7100 },
  { name: 'Out 26', yield: 6500 },
  { name: 'Nov 26', yield: 8255 },
];

const formatBrl = (value: number) =>
  new Intl.NumberFormat('pt-BR', { style: 'currency', currency: 'BRL', maximumFractionDigits: 0 }).format(value);

interface DashboardProps {
  setActiveView?: (view: ActiveView) => void;
}

const Dashboard: React.FC<DashboardProps> = ({ setActiveView }) => {
  const { isDarkMode } = useTheme();
  const [health, setHealth] = useState<GatewayHealth | null>(null);
  const [status, setStatus] = useState<GatewayStatus | null>(null);
  const [roi, setRoi] = useState<RoiSummary | null>(null);
  const [silos, setSilos] = useState<Record<string, any>[]>([]);
  const [silosFallback, setSilosFallback] = useState<boolean>(true);
  const [dossiers, setDossiers] = useState<Record<string, any>[]>([]);
  const [pendingApprovals, setPendingApprovals] = useState<number>(0);
  const [alerts, setAlerts] = useState<AlertRecord[]>([]);
  const [webhookConfigured, setWebhookConfigured] = useState<boolean>(false);
  const [actionMsg, setActionMsg] = useState<string | null>(null);

  // Quick IoT telemetry form
  const [siloId, setSiloId] = useState<string>('S001');
  const [volumeT, setVolumeT] = useState<number>(4800);
  const [umidadePct, setUmidadePct] = useState<number>(15.4);
  const [tempC, setTempC] = useState<number>(27.5);
  const [savingSilo, setSavingSilo] = useState<boolean>(false);

  const loadAll = async () => {
    try {
      const h = await getGatewayHealth();
      setHealth(h);
    } catch {
      setHealth(null);
      setStatus(null);
      setRoi(null);
      setSilosFallback(true);
      return;
    }

    const [stRes, roiRes, iotRes, dosRes, aprRes, altRes] = await Promise.allSettled([
      getGatewayStatus(),
      getRoiAnalytics(),
      getIotSilos(),
      getDossiers(),
      getApprovals('PENDING'),
      getAlerts(10),
    ]);

    if (stRes.status === 'fulfilled') setStatus(stRes.value);
    if (roiRes.status === 'fulfilled') setRoi(roiRes.value);
    if (iotRes.status === 'fulfilled') {
      const payload = iotRes.value as Record<string, any>;
      const isFallback = Boolean(payload.simulated_fallback);
      setSilosFallback(isFallback);
      const list = isFallback
        ? ((payload.fallback_silos || []) as Record<string, any>[])
        : ((payload.readings || []) as Record<string, any>[]);
      setSilos(list);
    }
    if (dosRes.status === 'fulfilled') setDossiers(dosRes.value.dossiers || []);
    if (aprRes.status === 'fulfilled') setPendingApprovals((aprRes.value.approvals || []).length);
    if (altRes.status === 'fulfilled') {
      setAlerts(altRes.value.alerts || []);
      setWebhookConfigured(Boolean(altRes.value.webhook_configured));
    }
  };

  useEffect(() => {
    loadAll();
  }, []);

  const handleRecordSilo = async (e: React.FormEvent) => {
    e.preventDefault();
    setSavingSilo(true);
    setActionMsg(null);
    try {
      const res = (await ingestSiloTelemetry({
        silo_id: siloId.trim(),
        volume_t: Number(volumeT),
        umidade_pct: Number(umidadePct),
        temperatura_c: Number(tempC),
        local: 'Toledo/PR',
        source: 'dashboard_form',
      })) as Record<string, any>;
      setActionMsg(`Leitura registrada para ${res.silo_id}: ${res.alert_status}`);
      await loadAll();
    } catch (err: any) {
      setActionMsg(`Erro ao registrar silo: ${err?.message}`);
    } finally {
      setSavingSilo(false);
    }
  };

  const handleTestAlert = async () => {
    setActionMsg(null);
    try {
      const res = await sendTestAlert({
        title: 'Teste operacional via Dashboard v3.2',
        message: 'Verificação manual de despacho de alerta e histórico multi-tenant.',
        severity: 'low',
      });
      setActionMsg(`Alerta ${res.alert_id} registrado (${res.delivery_status}).`);
      await loadAll();
    } catch (err: any) {
      setActionMsg(`Erro ao disparar alerta (requer papel approver/admin): ${err?.message}`);
    }
  };

  const siloChartData = silos.slice(0, 8).map((s) => ({
    name: String(s.silo_id || s.id_silo || 'Silo'),
    umidade: Number(s.umidade_pct || 0),
    limite: 14,
  }));

  const chartTextColor = isDarkMode ? 'hsl(var(--muted-foreground))' : 'hsl(var(--foreground))';
  const chartGridColor = 'hsl(var(--border))';
  const tooltipStyle = {
    backgroundColor: 'hsl(var(--background))',
    border: '1px solid hsl(var(--border))',
    color: 'hsl(var(--foreground))',
  };

  return (
    <section className="space-y-6 p-6">
      {/* Header status banner */}
      <div className="bg-card border border-border rounded-lg p-5 flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-foreground">Painel Executivo — AgroLog OS</h1>
          <p className="text-sm text-muted-foreground mt-1">
            Visão unificada de ROI indicativo, telemetria IoT de silos, dossiês auditáveis, fila HumanGate e alertas outbound.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <span
            className={`px-3 py-1 rounded-full text-xs font-semibold ${
              health ? 'bg-green-500/20 text-green-400' : 'bg-yellow-500/20 text-yellow-300'
            }`}
          >
            {health ? `Gateway Online v${health.version}` : 'Modo Demonstração — Gateway Offline'}
          </span>
          {status?.tenant_id && (
            <span className="px-3 py-1 rounded-full text-xs font-semibold bg-blue-500/20 text-blue-300">
              Tenant: {status.tenant_id}
            </span>
          )}
          <button
            type="button"
            onClick={loadAll}
            className="px-3 py-1.5 rounded-md border border-border bg-muted text-xs font-semibold hover:opacity-90"
          >
            Atualizar
          </button>
        </div>
      </div>

      {/* KPIs */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <KpiCard
          title="Valor Protegido (est. indicativa)"
          value={roi ? formatBrl(roi.protected_value_brl) : '—'}
          change={health ? `Tenant ${roi?.tenant_id || 'default'}` : 'Offline'}
          changeType="increase"
        />
        <KpiCard
          title="Dossiês Auditados"
          value={status ? String(status.dossiers_stored) : '0'}
          change={status ? `${status.ledger_blocks} blocos SHA-256` : 'Offline'}
        />
        <KpiCard
          title="Leituras de Silos IoT"
          value={roi ? String(roi.iot_readings_ingested) : String(silos.length)}
          change={silosFallback ? 'Fallback simulado' : 'Telemetria real'}
        />
        <KpiCard
          title="Aprovações Pendentes"
          value={String(pendingApprovals)}
          change={alerts.length ? `${alerts.length} alerta(s) recentes` : 'Sem alertas'}
        />
      </div>

      {actionMsg && (
        <div className="bg-muted/50 border border-border rounded-lg px-4 py-2.5 text-xs text-foreground">
          {actionMsg}
        </div>
      )}

      {/* Charts + Quick actions */}
      <div className="grid grid-cols-1 lg:grid-cols-5 gap-6">
        <ChartCard
          title={
            silosFallback
              ? 'Umidade por Silo (%) — Referência Simulada (limite 14%)'
              : 'Umidade por Silo (%) — Leituras Reais IoT (limite 14%)'
          }
          className="lg:col-span-3"
        >
          <ResponsiveContainer width="100%" height={260}>
            <BarChart data={siloChartData}>
              <CartesianGrid strokeDasharray="3 3" stroke={chartGridColor} />
              <XAxis dataKey="name" stroke={chartTextColor} fontSize={12} />
              <YAxis stroke={chartTextColor} fontSize={12} />
              <Tooltip contentStyle={tooltipStyle} />
              <Legend wrapperStyle={{ color: chartTextColor }} />
              <Bar dataKey="umidade" name="Umidade (%)" fill="hsl(var(--primary))" />
              <Bar dataKey="limite" name="Limite Seguro (%)" fill="#64748b" />
            </BarChart>
          </ResponsiveContainer>
        </ChartCard>

        <div className="bg-card border border-border rounded-lg p-5 space-y-3 lg:col-span-2">
          <h3 className="font-bold text-foreground">Registrar Leitura de Silo IoT</h3>
          <form onSubmit={handleRecordSilo} className="grid grid-cols-2 gap-2.5 text-xs">
            <label className="space-y-1">
              <span className="text-muted-foreground">Silo ID</span>
              <input value={siloId} onChange={(e) => setSiloId(e.target.value)} className="w-full px-2.5 py-1.5 rounded border border-border bg-background font-mono" />
            </label>
            <label className="space-y-1">
              <span className="text-muted-foreground">Volume (t)</span>
              <input type="number" min="0" value={volumeT} onChange={(e) => setVolumeT(Number(e.target.value))} className="w-full px-2.5 py-1.5 rounded border border-border bg-background" />
            </label>
            <label className="space-y-1">
              <span className="text-muted-foreground">Umidade (%)</span>
              <input type="number" step="0.1" min="0" max="100" value={umidadePct} onChange={(e) => setUmidadePct(Number(e.target.value))} className="w-full px-2.5 py-1.5 rounded border border-border bg-background" />
            </label>
            <label className="space-y-1">
              <span className="text-muted-foreground">Temp. (°C)</span>
              <input type="number" step="0.1" value={tempC} onChange={(e) => setTempC(Number(e.target.value))} className="w-full px-2.5 py-1.5 rounded border border-border bg-background" />
            </label>
            <button
              type="submit"
              disabled={!health || savingSilo}
              className="col-span-2 px-3 py-2 rounded bg-agrolog-green text-black font-semibold disabled:opacity-50"
            >
              {savingSilo ? 'Gravando...' : 'Enviar Telemetria (gera alerta se >14%)'}
            </button>
          </form>

          {setActiveView && (
            <div className="pt-3 border-t border-border flex flex-wrap gap-2 text-xs">
              <button type="button" onClick={() => setActiveView('Copilot Gateway')} className="px-3 py-1.5 rounded border border-border bg-muted font-semibold hover:opacity-90">
                Abrir Copilot Hub
              </button>
              <button type="button" onClick={() => setActiveView('Order Sync List')} className="px-3 py-1.5 rounded border border-border bg-muted font-semibold hover:opacity-90">
                Pedidos ERP
              </button>
              <button type="button" onClick={() => setActiveView('AI Feedback Kanban')} className="px-3 py-1.5 rounded border border-border bg-muted font-semibold hover:opacity-90">
                Kanban HumanGate
              </button>
            </div>
          )}
        </div>
      </div>

      {/* Outbound Alerts & Reference Yield Trend */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="bg-card border border-border rounded-lg p-5 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h3 className="font-bold text-foreground">Alertas Outbound Recentes</h3>
              <p className="text-xs text-muted-foreground">
                Webhook externo: <strong>{webhookConfigured ? 'Configurado (HMAC)' : 'Apenas histórico local'}</strong>
              </p>
            </div>
            <button
              type="button"
              disabled={!health}
              onClick={handleTestAlert}
              className="px-3 py-1.5 rounded bg-agrolog-blue text-white text-xs font-semibold disabled:opacity-50"
            >
              Disparar Teste de Alerta
            </button>
          </div>
          <div className="space-y-2 max-h-56 overflow-y-auto text-xs">
            {alerts.length === 0 ? (
              <p className="text-muted-foreground">
                Nenhum alerta emitido para este tenant. Envie uma leitura com umidade &gt; 14% ou clique em Disparar Teste.
              </p>
            ) : (
              alerts.map((a) => (
                <div key={a.alert_id} className="p-3 rounded border border-border bg-muted/30 space-y-1">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-semibold text-foreground">{a.title}</span>
                    <span className="font-mono text-[11px] px-2 py-0.5 rounded-full bg-muted">
                      {a.severity.toUpperCase()} • {a.delivery_status}
                    </span>
                  </div>
                  <p className="text-muted-foreground">{a.message}</p>
                </div>
              ))
            )}
          </div>
        </div>

        <ChartCard title="Tendência Mensal de Safra (ton) — Dados Referenciais">
          <ResponsiveContainer width="100%" height={240}>
            <LineChart data={monthlyYieldRef}>
              <CartesianGrid strokeDasharray="3 3" stroke={chartGridColor} />
              <XAxis dataKey="name" stroke={chartTextColor} fontSize={11} />
              <YAxis stroke={chartTextColor} fontSize={11} />
              <Tooltip contentStyle={tooltipStyle} />
              <Legend wrapperStyle={{ color: chartTextColor }} />
              <Line type="monotone" dataKey="yield" name="Volume referencial (t)" stroke="hsl(var(--primary))" strokeWidth={2} dot={false} />
            </LineChart>
          </ResponsiveContainer>
        </ChartCard>
      </div>

      {/* Recent Dossiers Table */}
      <ChartCard
        title={dossiers.length > 0 ? 'Últimos Dossiês Auditados (Gateway Live)' : 'Dossiês Auditados (nenhum registro ainda)'}
      >
        <div className="overflow-x-auto">
          <table className="min-w-full divide-y divide-border text-sm">
            <thead className="bg-muted/40 text-xs uppercase text-muted-foreground">
              <tr>
                <th className="px-4 py-2.5 text-left">Lote ID</th>
                <th className="px-4 py-2.5 text-left">Porto</th>
                <th className="px-4 py-2.5 text-left">Hash Ledger</th>
                <th className="px-4 py-2.5 text-left">Revisão Humana</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border">
              {dossiers.length > 0 ? (
                dossiers.slice(0, 8).map((d, idx) => (
                  <tr key={`${String(d.lote_id)}-${idx}`} className="hover:bg-muted/20">
                    <td className="px-4 py-2.5 font-mono font-semibold text-xs">{String(d.lote_id || '—')}</td>
                    <td className="px-4 py-2.5">{String(d.porto_id || '—')}</td>
                    <td className="px-4 py-2.5 font-mono text-xs text-muted-foreground">
                      {d.ledger_hash ? `${String(d.ledger_hash).slice(0, 14)}...` : '—'}
                    </td>
                    <td className="px-4 py-2.5">
                      <span
                        className={`px-2 py-0.5 rounded-full text-xs font-semibold ${
                          d.human_approval_required
                            ? 'bg-amber-500/20 text-amber-300'
                            : 'bg-green-500/20 text-green-400'
                        }`}
                      >
                        {d.human_approval_required ? 'OBRIGATÓRIA' : 'OK'}
                      </span>
                    </td>
                  </tr>
                ))
              ) : (
                <tr>
                  <td colSpan={4} className="px-4 py-6 text-center text-xs text-muted-foreground">
                    Gere um dossiê na aba <strong>Copilot Gateway</strong> para visualizar os registros aqui.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </ChartCard>
    </section>
  );
};

export default Dashboard;
