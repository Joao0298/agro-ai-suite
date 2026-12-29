import React, { useEffect, useState } from 'react';
import {
  ApprovalRecord,
  LearningInsights,
  decideApproval,
  getApprovals,
  getLearningInsights,
  submitLearningFeedback,
} from '../services/gatewayService';

const AiFeedbackKanban: React.FC = () => {
  const [approvals, setApprovals] = useState<ApprovalRecord[]>([]);
  const [insights, setInsights] = useState<LearningInsights | null>(null);
  const [isLive, setIsLive] = useState<boolean>(false);
  const [decider, setDecider] = useState<string>('gestor.agrolog');
  const [feedbackNote, setFeedbackNote] = useState<string>('');
  const [feedbackSkill, setFeedbackSkill] = useState<string>('agro-contrato-romaneio');
  const [message, setMessage] = useState<string | null>(null);
  const [busy, setBusy] = useState<boolean>(false);

  const loadData = async () => {
    try {
      const [aprRes, insRes] = await Promise.all([getApprovals(), getLearningInsights()]);
      setApprovals((aprRes.approvals || []).slice().reverse());
      setInsights(insRes);
      setIsLive(true);
    } catch (err: any) {
      setIsLive(false);
      setMessage(err?.message || 'Gateway offline; fila HumanGate indisponível.');
    }
  };

  useEffect(() => {
    loadData();
  }, []);

  const handleDecision = async (id: string, action: 'approve' | 'reject') => {
    setBusy(true);
    setMessage(null);
    try {
      await decideApproval(id, action, decider.trim() || 'gestor.agrolog', `Decidido no Kanban (${action})`);
      setMessage(`Aprovação ${id} marcada como ${action === 'approve' ? 'APPROVED' : 'REJECTED'}.`);
      await loadData();
    } catch (err: any) {
      setMessage(`Erro ao decidir ${id}: ${err?.message}`);
    } finally {
      setBusy(false);
    }
  };

  const handleFeedback = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!feedbackNote.trim()) return;
    setBusy(true);
    setMessage(null);
    try {
      await submitLearningFeedback({
        skill: feedbackSkill,
        outcome: 'FEEDBACK',
        feedback_note: feedbackNote.trim(),
        alert_tags: [],
      });
      setFeedbackNote('');
      setMessage('Feedback registrado no ContinuousLearningEngine.');
      await loadData();
    } catch (err: any) {
      setMessage(`Erro ao enviar feedback: ${err?.message}`);
    } finally {
      setBusy(false);
    }
  };

  const columns: { id: ApprovalRecord['status']; title: string; badgeClass: string }[] = [
    { id: 'PENDING', title: 'Pendente (HumanGate)', badgeClass: 'bg-amber-500/20 text-amber-300' },
    { id: 'APPROVED', title: 'Aprovado', badgeClass: 'bg-green-500/20 text-green-300' },
    { id: 'REJECTED', title: 'Rejeitado', badgeClass: 'bg-red-500/20 text-red-300' },
  ];

  return (
    <div className="p-6 space-y-6 bg-background">
      <header className="bg-card border border-border rounded-lg p-5 flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-foreground">Kanban HumanGate &amp; Aprendizado</h1>
          <p className="text-sm text-muted-foreground mt-1">
            Aprovação humana real isolada por tenant e retroalimentação direta para o motor de aprendizado contínuo.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <span
            className={`px-3 py-1 rounded-full font-semibold ${
              isLive ? 'bg-green-500/20 text-green-400' : 'bg-yellow-500/20 text-yellow-300'
            }`}
          >
            {isLive ? `Live Gateway (${approvals.length} registros)` : 'Gateway Offline'}
          </span>
          <input
            value={decider}
            onChange={(e) => setDecider(e.target.value)}
            placeholder="Decisor"
            className="px-2.5 py-1.5 rounded border border-border bg-background w-40"
          />
          <button
            type="button"
            onClick={loadData}
            className="px-3 py-1.5 rounded border border-border bg-muted font-semibold hover:opacity-90"
          >
            Atualizar
          </button>
        </div>
      </header>

      {message && (
        <div className="bg-muted/50 border border-border rounded-lg px-4 py-2.5 text-xs text-foreground">
          {message}
        </div>
      )}

      {/* Kanban Columns */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        {columns.map((col) => {
          const items = approvals.filter((a) => a.status === col.id);
          return (
            <div key={col.id} className="bg-card border border-border rounded-lg p-4 space-y-3">
              <div className="flex items-center justify-between">
                <span className={`px-2.5 py-0.5 rounded-full text-xs font-semibold ${col.badgeClass}`}>
                  {col.title}
                </span>
                <span className="text-xs font-mono text-muted-foreground">{items.length}</span>
              </div>
              <div className="space-y-2.5 max-h-[420px] overflow-y-auto">
                {items.length === 0 ? (
                  <p className="text-xs text-muted-foreground p-3 border border-dashed border-border rounded">
                    Nenhum item nesta coluna.
                  </p>
                ) : (
                  items.map((item) => (
                    <div key={item.approval_id} className="p-3 rounded-lg border border-border bg-muted/30 space-y-2 text-xs">
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-mono font-bold text-foreground">{item.approval_id}</span>
                        <span className="text-[11px] text-muted-foreground">{item.mcp_server}</span>
                      </div>
                      <div className="font-semibold text-foreground">{item.skill}</div>
                      <div className="text-muted-foreground">
                        Solicitante: {item.requested_by || 'n/a'}
                        {item.decided_by ? ` • Decisor: ${item.decided_by}` : ''}
                      </div>
                      {col.id === 'PENDING' && (
                        <div className="flex gap-2 pt-1">
                          <button
                            type="button"
                            disabled={busy}
                            onClick={() => handleDecision(item.approval_id, 'approve')}
                            className="px-3 py-1 rounded bg-agrolog-green text-black font-semibold disabled:opacity-50"
                          >
                            Aprovar
                          </button>
                          <button
                            type="button"
                            disabled={busy}
                            onClick={() => handleDecision(item.approval_id, 'reject')}
                            className="px-3 py-1 rounded border border-red-500/40 text-red-400 font-semibold disabled:opacity-50"
                          >
                            Rejeitar
                          </button>
                        </div>
                      )}
                    </div>
                  ))
                )}
              </div>
            </div>
          );
        })}
      </div>

      {/* Feedback & Continuous Learning */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <form onSubmit={handleFeedback} className="bg-card border border-border rounded-lg p-5 space-y-3 text-xs">
          <h3 className="text-sm font-bold text-foreground">Registrar Feedback de Aprendizado Contínuo</h3>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
            <select
              value={feedbackSkill}
              onChange={(e) => setFeedbackSkill(e.target.value)}
              className="px-3 py-2 rounded border border-border bg-background"
            >
              <option value="agro-contrato-romaneio">agro-contrato-romaneio</option>
              <option value="agro-ingest-romaneio">agro-ingest-romaneio</option>
              <option value="agro-despacho-vrp">agro-despacho-vrp</option>
              <option value="agro-auditoria-eudr">agro-auditoria-eudr</option>
              <option value="agro-paridade-fob">agro-paridade-fob</option>
            </select>
            <button
              type="submit"
              disabled={!isLive || busy || !feedbackNote.trim()}
              className="px-4 py-2 rounded bg-agrolog-blue text-white font-semibold disabled:opacity-50"
            >
              Enviar Feedback
            </button>
          </div>
          <textarea
            value={feedbackNote}
            onChange={(e) => setFeedbackNote(e.target.value)}
            rows={3}
            placeholder="Descreva o ajuste operacional, divergência de balança ou recomendação para o motor de aprendizado..."
            className="w-full px-3 py-2 rounded border border-border bg-background"
          />
        </form>

        <div className="bg-card border border-border rounded-lg p-5 space-y-2 text-xs">
          <h3 className="text-sm font-bold text-foreground">
            Recomendações Ativas ({insights ? `${insights.total_events} eventos` : 'offline'})
          </h3>
          {insights && insights.recommendations.length > 0 ? (
            <ul className="list-disc pl-5 space-y-1 text-muted-foreground">
              {insights.recommendations.map((rec, idx) => (
                <li key={idx}>{rec}</li>
              ))}
            </ul>
          ) : (
            <p className="text-muted-foreground">Conecte ao Gateway para visualizar insights acumulados.</p>
          )}
        </div>
      </div>
    </div>
  );
};

export default AiFeedbackKanban;
