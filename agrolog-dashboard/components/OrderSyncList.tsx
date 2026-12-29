import React, { useEffect, useMemo, useState } from 'react';
import { getErpOrders, ingestErpOrder } from '../services/gatewayService';

type OrderRow = {
  number: string;
  date: string;
  customer: string;
  product: string;
  quantityTon: number;
  destino: string;
  source: string;
  status: string;
};

const demoOrders: OrderRow[] = [
  {
    number: 'ORD-DEMO-001',
    date: '2026-12-28',
    customer: 'Grupo AgroSul (demo)',
    product: 'Soja em Grão',
    quantityTon: 120,
    destino: 'Paranaguá/PR',
    source: 'demo_offline',
    status: 'PENDING',
  },
  {
    number: 'ORD-DEMO-002',
    date: '2026-12-27',
    customer: 'Cooperativa Verde Vale (demo)',
    product: 'Milho',
    quantityTon: 85,
    destino: 'São Francisco do Sul/SC',
    source: 'demo_offline',
    status: 'RECEIVED',
  },
];

const getStatusClass = (status: string) => {
  const s = status.toUpperCase();
  if (s === 'PENDING' || s === 'RECEIVED') return 'bg-blue-500/10 text-blue-400';
  if (s === 'IN PROGRESS' || s === 'PROCESSING') return 'bg-indigo-500/10 text-indigo-400';
  if (s === 'COMPLETED' || s === 'SHIPPED') return 'bg-green-500/10 text-green-400';
  if (s === 'CANCELLED') return 'bg-red-500/10 text-red-400';
  return 'bg-muted text-muted-foreground';
};

const OrderSyncList: React.FC = () => {
  const [orders, setOrders] = useState<OrderRow[]>([]);
  const [isLive, setIsLive] = useState<boolean>(false);
  const [statusFilter, setStatusFilter] = useState<string>('ALL');
  const [showForm, setShowForm] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState<boolean>(false);

  const [extId, setExtId] = useState<string>('ERP-2026-101');
  const [customerName, setCustomerName] = useState<string>('Cooperativa Oeste PR');
  const [productName, setProductName] = useState<string>('Soja Exportação');
  const [quantityTon, setQuantityTon] = useState<number>(38);
  const [destino, setDestino] = useState<string>('Paranaguá/PR');
  const [sourceSystem, setSourceSystem] = useState<string>('totvs_webhook');

  const loadOrders = async () => {
    try {
      const res = await getErpOrders();
      const mapped: OrderRow[] = (res.orders || []).map((o: Record<string, any>) => ({
        number: String(o.external_order_id || ''),
        date: String(o.created_at || '').slice(0, 10),
        customer: String(o.customer_name || ''),
        product: String(o.product_name || ''),
        quantityTon: Number(o.quantity_ton || 0),
        destino: String(o.destino || '—'),
        source: String(o.source_system || 'erp_webhook'),
        status: String(o.status || 'RECEIVED').toUpperCase(),
      }));
      setOrders(mapped);
      setIsLive(true);
      setError(null);
    } catch (err: any) {
      setOrders(demoOrders);
      setIsLive(false);
      setError(err?.message || 'Gateway offline; exibindo pedidos de demonstração.');
    }
  };

  useEffect(() => {
    loadOrders();
  }, []);

  const handleIngest = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setError(null);
    try {
      await ingestErpOrder({
        external_order_id: extId.trim(),
        source_system: sourceSystem.trim() || 'erp_webhook',
        customer_name: customerName.trim(),
        product_name: productName.trim(),
        quantity_ton: Number(quantityTon),
        destino: destino.trim(),
        status: 'RECEIVED',
      });
      setShowForm(false);
      await loadOrders();
    } catch (err: any) {
      setError(err?.message || 'Falha ao gravar pedido ERP.');
    } finally {
      setSaving(false);
    }
  };

  const filtered = useMemo(() => {
    if (statusFilter === 'ALL') return orders;
    return orders.filter((o) => o.status === statusFilter);
  }, [orders, statusFilter]);

  return (
    <div className="p-6 space-y-5 bg-background">
      <header className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-foreground">Pedidos ERP Sincronizados</h1>
          <div className="flex flex-wrap items-center gap-2 mt-1">
            <span
              className={`px-2.5 py-0.5 rounded-full text-xs font-semibold ${
                isLive ? 'bg-green-500/20 text-green-400' : 'bg-yellow-500/20 text-yellow-300'
              }`}
            >
              {isLive ? `Live Gateway (${orders.length} pedidos)` : 'Modo Demonstração (Offline)'}
            </span>
            <select
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              className="px-2.5 py-1 rounded border border-border bg-card text-xs"
            >
              <option value="ALL">Todos os status</option>
              <option value="RECEIVED">RECEIVED</option>
              <option value="PENDING">PENDING</option>
              <option value="COMPLETED">COMPLETED</option>
            </select>
          </div>
        </div>
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={loadOrders}
            className="px-3 py-2 rounded-md border border-border bg-card text-xs font-semibold hover:bg-muted"
          >
            Atualizar
          </button>
          <button
            type="button"
            onClick={() => setShowForm((s) => !s)}
            className="bg-agrolog-green text-black font-semibold py-2 px-4 rounded-md text-xs hover:opacity-90"
          >
            {showForm ? 'Fechar Formulário' : 'Novo Pedido ERP'}
          </button>
        </div>
      </header>

      {error && (
        <div className="bg-yellow-500/10 border border-yellow-500/30 rounded-lg p-3 text-xs text-yellow-200">
          {error}
        </div>
      )}

      {showForm && (
        <form onSubmit={handleIngest} className="bg-card border border-border rounded-lg p-5 grid grid-cols-1 md:grid-cols-3 gap-3 text-xs">
          <label className="space-y-1">
            <span className="text-muted-foreground">ID Externo ERP</span>
            <input required value={extId} onChange={(e) => setExtId(e.target.value)} className="w-full px-3 py-2 rounded border border-border bg-background font-mono" />
          </label>
          <label className="space-y-1">
            <span className="text-muted-foreground">Cliente / Cooperativa</span>
            <input required value={customerName} onChange={(e) => setCustomerName(e.target.value)} className="w-full px-3 py-2 rounded border border-border bg-background" />
          </label>
          <label className="space-y-1">
            <span className="text-muted-foreground">Produto</span>
            <input required value={productName} onChange={(e) => setProductName(e.target.value)} className="w-full px-3 py-2 rounded border border-border bg-background" />
          </label>
          <label className="space-y-1">
            <span className="text-muted-foreground">Quantidade (t)</span>
            <input required type="number" min="0.1" step="0.1" value={quantityTon} onChange={(e) => setQuantityTon(Number(e.target.value))} className="w-full px-3 py-2 rounded border border-border bg-background" />
          </label>
          <label className="space-y-1">
            <span className="text-muted-foreground">Destino</span>
            <input value={destino} onChange={(e) => setDestino(e.target.value)} className="w-full px-3 py-2 rounded border border-border bg-background" />
          </label>
          <label className="space-y-1">
            <span className="text-muted-foreground">Sistema Origem</span>
            <input value={sourceSystem} onChange={(e) => setSourceSystem(e.target.value)} className="w-full px-3 py-2 rounded border border-border bg-background font-mono" />
          </label>
          <div className="md:col-span-3 flex justify-end">
            <button type="submit" disabled={saving} className="px-4 py-2 rounded bg-agrolog-blue text-white font-semibold disabled:opacity-50">
              {saving ? 'Gravando...' : 'Ingerir Pedido no Gateway'}
            </button>
          </div>
        </form>
      )}

      <div className="bg-card border border-border rounded-lg overflow-x-auto">
        <table className="min-w-full divide-y divide-border text-sm">
          <thead className="bg-muted/40 text-xs uppercase text-muted-foreground">
            <tr>
              <th className="px-4 py-3 text-left">ID Pedido</th>
              <th className="px-4 py-3 text-left">Data</th>
              <th className="px-4 py-3 text-left">Cliente</th>
              <th className="px-4 py-3 text-left">Produto</th>
              <th className="px-4 py-3 text-right">Volume (t)</th>
              <th className="px-4 py-3 text-left">Destino</th>
              <th className="px-4 py-3 text-left">Origem</th>
              <th className="px-4 py-3 text-left">Status</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-border">
            {filtered.length === 0 ? (
              <tr>
                <td colSpan={8} className="px-4 py-8 text-center text-muted-foreground text-xs">
                  Nenhum pedido ERP ingerido para este tenant ainda. Clique em <strong>Novo Pedido ERP</strong> para testar.
                </td>
              </tr>
            ) : (
              filtered.map((o) => (
                <tr key={o.number} className="hover:bg-muted/20">
                  <td className="px-4 py-3 font-mono font-semibold text-xs">{o.number}</td>
                  <td className="px-4 py-3 text-xs text-muted-foreground">{o.date}</td>
                  <td className="px-4 py-3">{o.customer}</td>
                  <td className="px-4 py-3">{o.product}</td>
                  <td className="px-4 py-3 text-right font-mono">{o.quantityTon.toFixed(1)}</td>
                  <td className="px-4 py-3">{o.destino}</td>
                  <td className="px-4 py-3 text-xs font-mono text-muted-foreground">{o.source}</td>
                  <td className="px-4 py-3">
                    <span className={`px-2 py-0.5 rounded-full text-xs font-semibold ${getStatusClass(o.status)}`}>
                      {o.status}
                    </span>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
};

export default OrderSyncList;
