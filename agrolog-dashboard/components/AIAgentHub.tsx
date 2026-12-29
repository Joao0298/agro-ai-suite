import React, { useEffect, useState } from 'react';
import { OrderData, RoutePrediction, ActiveView } from '../types';
import { predictOptimalRoute } from '../services/geminiService';
import { VrpSolveResult, getApprovals, solveVrpDeterministic } from '../services/gatewayService';
import DocumentProcessor from './DocumentProcessor';

const RouteResult: React.FC<{ data: RoutePrediction }> = ({ data }) => (
    <div className="text-sm text-foreground">
        <h4 className="font-bold text-agrolog-green">Optimal Route Generated (ID: {data.route_id})</h4>
        <div className="mt-2 text-sm space-y-2">
            <p><strong>Total Distance:</strong> {data.total_distance_km} km</p>
            <p><strong>Estimated Time:</strong> {data.total_time_hours} hours</p>
            <p><strong>Estimated Cost:</strong> ${data.estimated_cost.toFixed(2)} (Savings: {data.savings_percentage.toFixed(1)}%)</p>
        </div>

        <div className="mt-4 p-3 bg-muted/50 rounded-md border border-border">
            <h5 className="font-semibold mb-2 text-sm">AI Decision Explanation</h5>
            <div className="text-xs space-y-1 text-muted-foreground">
                <p><strong>Algorithm:</strong> {data.explanation.algorithm}</p>
                <div>
                    <strong>Key Decisions:</strong>
                    <ul className="list-disc list-inside pl-2 mt-1">
                        {data.explanation.key_decisions.map((decision, index) => (
                            <li key={index}>{decision}</li>
                        ))}
                    </ul>
                </div>
            </div>
        </div>
    </div>
);

const WorkflowStep: React.FC<{ step: number; title: string; children: React.ReactNode; isComplete?: boolean }> = ({ step, title, children, isComplete }) => (
    <div className="relative pl-10 pb-8">
        <div className="absolute left-0 top-1 flex items-center">
            <div className={`h-8 w-8 rounded-full flex items-center justify-center font-bold ${isComplete ? 'bg-agrolog-green text-black' : 'bg-card border-2 border-border text-foreground'}`}>
                {isComplete ? (
                    <svg xmlns="http://www.w3.org/2000/svg" className="h-5 w-5" viewBox="0 0 20 20" fill="currentColor">
                        <path fillRule="evenodd" d="M16.707 5.293a1 1 0 010 1.414l-8 8a1 1 0 01-1.414 0l-4-4a1 1 0 011.414-1.414L8 12.586l7.293-7.293a1 1 0 011.414 0z" clipRule="evenodd" />
                    </svg>
                ) : step}
            </div>
            <div className="ml-4 text-xl font-bold text-foreground">{title}</div>
        </div>
        <div className="mt-12">
            {children}
        </div>
    </div>
);

const AIAgentHub: React.FC<{setActiveView: (view: ActiveView) => void;}> = ({ setActiveView }) => {
    const [orders, setOrders] = useState<OrderData[]>([]);
    const [routePrediction, setRoutePrediction] = useState<RoutePrediction | null>(null);
    const [vrpResult, setVrpResult] = useState<VrpSolveResult | null>(null);
    const [pendingCount, setPendingCount] = useState<number | null>(null);
    const [isLoading, setIsLoading] = useState(false);
    const [error, setError] = useState<string | null>(null);

    useEffect(() => {
        getApprovals('PENDING')
            .then((res) => setPendingCount((res.approvals || []).length))
            .catch(() => setPendingCount(null));
    }, []);

    const handleDataExtracted = (data: OrderData) => {
        setOrders(prev => [data, ...prev]); // Add new order to the top
        setRoutePrediction(null); // Reset route prediction when new data comes in
        setVrpResult(null);
    };

    const handleOptimizeRoute = async () => {
        if (orders.length === 0) {
            setError("Add at least one processed document to optimize.");
            return;
        }
        setIsLoading(true);
        setError(null);
        try {
            const result = await predictOptimalRoute(orders);
            setRoutePrediction(result);
        } catch (err: any) {
            setError(err.message || "Failed to generate route.");
        } finally {
            setIsLoading(false);
        }
    };

    const handleSolveVrp2Opt = async () => {
        setIsLoading(true);
        setError(null);
        try {
            const stops = orders.length > 0
                ? orders.map((o, idx) => ({
                    id: o.reference_number || `ORD-${idx + 1}`,
                    name: o.delivery_city || `Parada ${idx + 1}`,
                    lat: -24.7136 + (idx + 1) * 0.12 * (idx % 2 === 0 ? 1 : -1),
                    lon: -53.7431 + (idx + 1) * 0.1,
                    demand_ton: Math.min(35, Math.max(1, Number(o.product_quantity || 15))),
                }))
                : [
                    { id: 'PED-01', name: 'Cascavel/PR', lat: -24.9578, lon: -53.4595, demand_ton: 18 },
                    { id: 'PED-02', name: 'Marechal C. Rondon/PR', lat: -24.5561, lon: -54.0569, demand_ton: 16 },
                    { id: 'PED-03', name: 'Palotina/PR', lat: -24.2839, lon: -53.8406, demand_ton: 14 },
                ];
            const res = await solveVrpDeterministic({
                depot: { id: 'TOLEDO', name: 'Toledo/PR', lat: -24.7136, lon: -53.7431 },
                stops,
                vehicle_capacity_ton: 37,
                clima: 'bom',
                eixos: 9,
                explain_with_ai: true,
            });
            setVrpResult(res);
        } catch (err: any) {
            setError(err?.message || 'Falha ao resolver VRP determinístico.');
        } finally {
            setIsLoading(false);
        }
    };
    
    const isStep1Complete = orders.length > 0;
    const isStep2Complete = routePrediction !== null || vrpResult !== null;

    return (
        <div className="p-6 space-y-8">
            {/* Master Agent */}
            <div className="bg-card border border-border rounded-lg p-6 shadow-sm">
                <div className="flex items-center">
                    <svg xmlns="http://www.w3.org/2000/svg" className="h-10 w-10 text-agrolog-green" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                        <path strokeLinecap="round" strokeLinejoin="round" d="M5 12h14M5 12a2 2 0 01-2-2V6a2 2 0 012-2h14a2 2 0 012 2v4a2 2 0 01-2 2M5 12a2 2 0 00-2 2v4a2 2 0 002 2h14a2 2 0 002-2v-4a2 2 0 00-2-2m-2-4h.01M17 16h.01" />
                    </svg>
                    <div className="ml-4">
                        <h1 className="text-2xl font-bold text-foreground">Master Agent Orchestrator</h1>
                        <p className="text-muted-foreground mt-1">Overseeing all AI agent operations to ensure a seamless workflow.</p>
                    </div>
                </div>
                {/* Human Review Queue (Live Gateway) */}
                <div className={`mt-4 border p-4 rounded-lg ${pendingCount && pendingCount > 0 ? 'bg-yellow-500/10 border-yellow-500/30' : 'bg-emerald-500/10 border-emerald-500/30'}`}>
                    <div className="flex">
                        <svg xmlns="http://www.w3.org/2000/svg" className={`h-6 w-6 mr-3 flex-shrink-0 ${pendingCount && pendingCount > 0 ? 'text-yellow-400' : 'text-emerald-400'}`} fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                            <path strokeLinecap="round" strokeLinejoin="round" d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-3L13.732 4c-.77-1.333-2.694-1.333-3.464 0L3.34 16c-.77 1.333.192 3 1.732 3z" />
                        </svg>
                        <div>
                            <h3 className={`font-semibold ${pendingCount && pendingCount > 0 ? 'text-yellow-200' : 'text-emerald-200'}`}>
                                Fila HumanGate ({pendingCount === null ? 'Gateway offline' : pendingCount})
                            </h3>
                            <p className="text-sm text-muted-foreground mt-1">
                                {pendingCount === null
                                    ? 'Não foi possível consultar o Gateway para verificar aprovações pendentes.'
                                    : pendingCount > 0
                                        ? `Existem ${pendingCount} ação(ões) sensíveis aguardando aprovação humana.`
                                        : 'Fila limpa — nenhuma aprovação pendente neste tenant.'}
                            </p>
                            <button onClick={() => setActiveView('AI Feedback Kanban')} className="text-agrolog-blue font-semibold mt-2 text-sm">Abrir Kanban HumanGate &rarr;</button>
                        </div>
                    </div>
                </div>
            </div>

            {/* Workflow Pipeline */}
            <div className="border-l-2 border-border ml-4">
                {/* Step 1: Ingestion */}
                <WorkflowStep step={1} title="Agent 1: Ingestion & Processing" isComplete={isStep1Complete}>
                     <div className="bg-card border border-border rounded-lg p-6">
                        <p className="text-sm text-muted-foreground mb-4">Upload an unstructured document (e.g., TXT file). The Processor Agent will automatically extract structured order data and plot it as JSON.</p>
                        <DocumentProcessor onDataExtracted={handleDataExtracted} />
                    </div>
                </WorkflowStep>
                
                {/* Step 2: Optimization */}
                <WorkflowStep step={2} title="Agent 2: Optimization & Planning" isComplete={isStep2Complete}>
                    <div className="bg-card border border-border rounded-lg p-6">
                         <div className={`transition-opacity duration-500 ${isStep1Complete ? 'opacity-100' : 'opacity-100'}`}>
                            <p className="text-sm text-muted-foreground mb-4">Otimize os pedidos extraídos via IA ou execute o solver determinístico CVRPTW (2-opt + piso ANTT).</p>
                             <div className="grid grid-cols-1 md:grid-cols-2 gap-6 items-start">
                                <div>
                                    <h4 className="font-semibold text-foreground mb-2">Order Queue ({orders.length})</h4>
                                    <div className="space-y-2 max-h-48 overflow-y-auto pr-2 rounded bg-muted/50 p-2 border border-border min-h-[8rem]">
                                    {orders.length > 0 ? orders.map((order, i) => (
                                            <div key={i} className="bg-card p-2 rounded-md text-xs shadow-sm">
                                                <p className="font-bold text-card-foreground">{order.reference_number || `Order ${i+1}`}</p>
                                                <p className="text-muted-foreground">{order.product_quantity} {order.product_unit} of {order.product_name} to {order.delivery_city}</p>
                                            </div>
                                    )) : <div className="flex items-center justify-center h-full"><p className="text-sm text-muted-foreground">Waiting for documents...</p></div>}
                                    </div>
                                    <div className="mt-4 flex flex-col gap-2">
                                        <button onClick={handleOptimizeRoute} disabled={orders.length === 0 || isLoading} className="w-full bg-agrolog-blue hover:opacity-90 text-white font-bold py-2.5 px-4 rounded-md transition duration-300 disabled:bg-gray-400 disabled:cursor-not-allowed">
                                            {isLoading ? 'Otimizando...' : 'Planejar Rota (IA Backend)'}
                                        </button>
                                        <button type="button" onClick={handleSolveVrp2Opt} disabled={isLoading} className="w-full bg-agrolog-green hover:opacity-90 text-black font-bold py-2.5 px-4 rounded-md transition duration-300 disabled:opacity-50">
                                            Resolver VRP Determinístico (2-opt)
                                        </button>
                                    </div>
                                </div>
                                <div className="min-h-[150px] space-y-3">
                                    <h4 className="font-semibold text-foreground mb-2">Result</h4>
                                    {error && <div className="bg-red-500/10 text-red-400 p-3 rounded-md text-sm">{error}</div>}
                                    {routePrediction && <RouteResult data={routePrediction} />}
                                    {vrpResult && (
                                        <div className="p-3 rounded-md border border-emerald-500/30 bg-emerald-500/10 text-xs space-y-1.5">
                                            <div className="font-bold text-emerald-300">VRP 2-opt Determinístico ({vrpResult.vehicles_used} veículo(s))</div>
                                            <div>Distância: <strong>{vrpResult.optimized_distance_km} km</strong> (baseline {vrpResult.baseline_distance_km} km — economia {vrpResult.savings_percentage}%)</div>
                                            <div>Piso ANTT total: <strong>R$ {vrpResult.antt_floor_total_brl.toFixed(2)}</strong></div>
                                            {vrpResult.explanation && <p className="text-muted-foreground">{vrpResult.explanation}</p>}
                                        </div>
                                    )}
                                    {!routePrediction && !vrpResult && !error && (
                                        <div className="flex items-center justify-center h-full bg-muted/50 border-2 border-dashed border-border rounded-md p-6">
                                            <p className="text-muted-foreground text-sm">A rota calculada aparecerá aqui</p>
                                        </div>
                                    )}
                                </div>
                            </div>
                        </div>
                    </div>
                </WorkflowStep>

                {/* Step 3: Monitor & Learn */}
                 <WorkflowStep step={3} title="Agent 3 & 4: Monitor & Learn">
                     <div className="bg-card border border-border rounded-lg p-6">
                        <p className="text-sm text-muted-foreground mb-4">Monitor real-time fleet data and analyze operator feedback to continuously improve AI model performance.</p>
                        <div className="grid grid-cols-1 md:grid-cols-2 gap-6 mt-4">
                             {/* Agent 3 */}
                             <div className="bg-muted/50 p-4 rounded-lg border border-border">
                                <h4 className="font-semibold text-foreground">Agent 3: Delivery Monitor</h4>
                                <p className="text-xs text-muted-foreground mt-1">Latest Event:</p>
                                <p className="text-sm text-foreground mt-2">
                                    <span className="font-mono text-agrolog-blue">[TRK-1023]</span> AI-adjusted route reduced delivery time by 12%.
                                </p>
                                <button onClick={() => setActiveView('Fleet Timeline')} className="mt-3 w-full text-center text-sm font-semibold text-agrolog-blue hover:opacity-80">
                                    View Fleet Timeline &rarr;
                                </button>
                            </div>
                            {/* Agent 4 */}
                            <div className="bg-muted/50 p-4 rounded-lg border border-border">
                                <h4 className="font-semibold text-foreground">Agent 4: Learner</h4>
                                <p className="text-xs text-muted-foreground mt-1">Latest Opportunity:</p>
                                <p className="text-sm text-foreground mt-2">
                                    <span className="font-mono text-yellow-400">[Feedback Loop]</span> New data suggests more weight on real-time traffic.
                                </p>
                                <button onClick={() => setActiveView('AI Feedback Kanban')} className="mt-3 w-full text-center text-sm font-semibold text-agrolog-blue hover:opacity-80">
                                    Go to Feedback Board &rarr;
                                </button>
                            </div>
                        </div>
                    </div>
                 </WorkflowStep>
            </div>
        </div>
    );
};

export default AIAgentHub;