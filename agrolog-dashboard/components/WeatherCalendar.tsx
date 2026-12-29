import React, { useEffect, useState } from 'react';
import { invokeMcpTool } from '../services/gatewayService';

interface CorridorWeather {
  key: string;
  nome: string;
  uf: string;
  status: string;
  source?: string;
  diasChuva: number | null;
  precipitacaoMm: number | null;
  atrasoOlsDias: number | null;
  nota?: string;
}

const CORRIDORS = [
  { key: 'paranagua_pr', nome: 'Porto de Paranaguá', uf: 'PR' },
  { key: 'santos_sp', nome: 'Porto de Santos', uf: 'SP' },
  { key: 'sao_francisco_do_sul_sc', nome: 'Porto de São Francisco do Sul', uf: 'SC' },
  { key: 'rio_grande_rs', nome: 'Porto de Rio Grande', uf: 'RS' },
  { key: 'itaqui_ma', nome: 'Porto do Itaqui', uf: 'MA' },
];

const WeatherCalendar: React.FC = () => {
  const [allowLive, setAllowLive] = useState<boolean>(false);
  const [loading, setLoading] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);
  const [items, setItems] = useState<CorridorWeather[]>(
    CORRIDORS.map((c) => ({
      ...c,
      status: 'offline_ou_aguardando',
      diasChuva: null,
      precipitacaoMm: null,
      atrasoOlsDias: null,
    }))
  );

  const loadWeather = async (liveFlag: boolean) => {
    setLoading(true);
    setError(null);
    try {
      const results = await Promise.all(
        CORRIDORS.map(async (corridor) => {
          const res = await invokeMcpTool('agrolog-mcp', 'consultar_clima_corredor', {
            regiao: corridor.key,
            dias: 5,
            allow_live: liveFlag,
          });
          const payload = (res.result || {}) as Record<string, any>;
          const diasChuva =
            typeof payload.dias_chuva_previstos === 'number'
              ? payload.dias_chuva_previstos
              : null;
          const atrasoOlsDias =
            diasChuva !== null ? Number(Math.max(0, 0.5 * diasChuva + 0.5).toFixed(2)) : null;
          return {
            ...corridor,
            status: String(payload.status || 'desconhecido'),
            source: payload.source ? String(payload.source) : undefined,
            diasChuva,
            precipitacaoMm:
              typeof payload.precipitacao_total_mm === 'number'
                ? payload.precipitacao_total_mm
                : null,
            atrasoOlsDias,
            nota: payload.note ? String(payload.note) : undefined,
          };
        })
      );
      setItems(results);
    } catch (err: any) {
      setError(err?.message || 'Gateway offline ou indisponível para consulta de clima.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadWeather(false);
  }, []);

  return (
    <div className="p-6 space-y-6 bg-background">
      <header className="bg-card border border-border rounded-lg p-5 flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-foreground">Clima dos Corredores Portuários</h1>
          <p className="text-sm text-muted-foreground mt-1">
            Monitoramento real dos 5 portos exportadores via MCP (<code>consultar_clima_corredor</code>) com estimativa de atraso OLS (0,5 × dias de chuva + 0,5).
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <label className="inline-flex items-center gap-2 text-xs text-muted-foreground cursor-pointer">
            <input
              type="checkbox"
              checked={allowLive}
              onChange={(e) => setAllowLive(e.target.checked)}
            />
            Open-Meteo Live (5 dias)
          </label>
          <button
            type="button"
            disabled={loading}
            onClick={() => loadWeather(allowLive)}
            className="px-4 py-2 rounded-md bg-agrolog-green text-black text-xs font-semibold disabled:opacity-50"
          >
            {loading ? 'Consultando...' : 'Atualizar Previsão'}
          </button>
        </div>
      </header>

      {error && (
        <div className="bg-yellow-500/10 border border-yellow-500/30 rounded-lg p-4 text-sm text-yellow-200">
          {error}
        </div>
      )}

      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
        {items.map((item) => {
          const isOk = item.status === 'ok';
          const riskBadge =
            item.diasChuva === null
              ? 'bg-muted text-muted-foreground'
              : item.diasChuva >= 3
                ? 'bg-red-500/20 text-red-300'
                : item.diasChuva >= 1
                  ? 'bg-amber-500/20 text-amber-300'
                  : 'bg-emerald-500/20 text-emerald-300';
          return (
            <div key={item.key} className="bg-card border border-border rounded-lg p-5 space-y-3">
              <div className="flex items-start justify-between gap-2">
                <div>
                  <h2 className="font-bold text-foreground">{item.nome}</h2>
                  <p className="text-xs text-muted-foreground font-mono">
                    {item.key} ({item.uf})
                  </p>
                </div>
                <span className={`px-2.5 py-0.5 rounded-full text-xs font-semibold ${riskBadge}`}>
                  {isOk ? 'Live OK' : item.status}
                </span>
              </div>
              <div className="grid grid-cols-3 gap-2 text-xs">
                <div className="p-2.5 rounded bg-muted/40 border border-border/60">
                  <div className="text-muted-foreground">Dias chuva</div>
                  <div className="text-base font-bold font-mono">
                    {item.diasChuva !== null ? item.diasChuva : '—'}
                  </div>
                </div>
                <div className="p-2.5 rounded bg-muted/40 border border-border/60">
                  <div className="text-muted-foreground">Chuva (mm)</div>
                  <div className="text-base font-bold font-mono">
                    {item.precipitacaoMm !== null ? item.precipitacaoMm.toFixed(1) : '—'}
                  </div>
                </div>
                <div className="p-2.5 rounded bg-muted/40 border border-border/60">
                  <div className="text-muted-foreground">Atraso OLS</div>
                  <div className="text-base font-bold font-mono">
                    {item.atrasoOlsDias !== null ? `+${item.atrasoOlsDias}d` : '—'}
                  </div>
                </div>
              </div>
              <div className="text-[11px] text-muted-foreground">
                Fonte: <span className="font-mono">{item.source || 'offline/fail-closed'}</span>
                {item.nota ? ` — ${item.nota}` : ''}
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
};

export default WeatherCalendar;
