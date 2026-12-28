
import React from 'react';
import { KanbanData, KanbanCategory, AiKanbanDecision } from '../types';

const mockKanbanData: KanbanData = [
  {
    id: 'Routing',
    title: 'Routing',
    color: 'bg-blue-500/10',
    textColor: 'text-blue-400',
    decisions: [
      {
        decision_id: 'DEC-RT-001', modelVersion: 'v3.0.1', timestamp: '2026-11-08',
        summary: 'Dynamic route re-optimization triggered due to unexpected road closure near Sorriso, rerouting three trucks to alternate highways.',
        confidenceScore: 0.93, feedbackNotes: 'Driver feedback: Route change saved 45 minutes, but encountered minor delays at detour.',
        qualityAssessment: 'High confidence; decision validated by reduced delivery times.', category: 'Dynamic Routing',
        orderValue: [125000, 125000], harvestedQuantity: 1851, weatherCondition: 'Real-Time', fleetSpeed: [62, 62], decisionAge: 1,
      },
    ],
  },
  {
    id: 'Yield Prediction',
    title: 'Yield Prediction',
    color: 'bg-cyan-500/10',
    textColor: 'text-cyan-400',
    decisions: [
      {
        decision_id: 'DEC-YP-001', modelVersion: 'v3.0.1', timestamp: '2026-11-07',
        summary: 'AI predicted 4,200 tons soybean yield for Lucas do Rio Verde region, based on recent rainfall and NDVI satellite data.',
        confidenceScore: 0.88, feedbackNotes: 'Agronomist feedback: Prediction closely matched manual sampling results.',
        qualityAssessment: 'Accurate prediction; within 3% of actual yield.', category: 'Yield Forecast',
        orderValue: [89000, 89000, 89000], harvestedQuantity: 970, weatherCondition: 'Historical', fleetSpeed: [54], decisionAge: 2,
      },
    ],
  },
  {
    id: 'Weather Forecast',
    title: 'Weather Forecast',
    color: 'bg-emerald-500/10',
    textColor: 'text-emerald-400',
    decisions: [
      {
        decision_id: 'DEC-WF-001', modelVersion: 'v2.9.5', timestamp: '2026-11-06',
        summary: 'Forecasted heavy rainfall in Primavera do Leste, recommended delaying harvest operations by 24 hours.',
        confidenceScore: 0.81, feedbackNotes: 'Operations feedback: Rainfall occurred as forecasted, harvest delay avoided equipment damage.',
        qualityAssessment: 'Forecast accuracy confirmed; operational risk mitigated.', category: 'Weather Advisory',
        orderValue: [54000], harvestedQuantity: 540, weatherCondition: 'AI Forecast', fleetSpeed: [0,0], decisionAge: 3,
      },
    ],
  },
  {
    id: 'Resource Allocation',
    title: 'Resource Allocation',
    color: 'bg-green-500/10',
    textColor: 'text-green-400',
    decisions: [
      {
        decision_id: 'DEC-RA-001', modelVersion: 'v3.0.1', timestamp: '2026-11-08',
        summary: 'AI allocated two additional trucks to meet surge in corn delivery orders after ERP import.',
        confidenceScore: 0.91, feedbackNotes: 'Logistics manager: Allocation prevented delivery backlog.',
        qualityAssessment: 'Resource allocation optimized, no delays reported.', category: 'Logistics Optimization',
        orderValue: [], harvestedQuantity: 780, weatherCondition: 'Historical', fleetSpeed: [70], decisionAge: 1,
      },
    ],
  },
  {
    id: 'Feedback Loop',
    title: 'Feedback Loop',
    color: 'bg-yellow-500/10',
    textColor: 'text-yellow-400',
    decisions: [
      {
        decision_id: 'DEC-FL-001', modelVersion: 'v3.0.0', timestamp: '2026-11-05',
        summary: 'Integrated driver and agronomist feedback to refine AI route selection for fertilizer deliveries in Mato Grosso.',
        confidenceScore: 0.79, feedbackNotes: 'Feedback: Suggested more weight on real-time traffic data for next model iteration.',
        qualityAssessment: 'Model improvement opportunity identified; feedback loop active.', category: 'Model Refinement',
        orderValue: [162000, 162000], harvestedQuantity: 2101, weatherCondition: 'Real-Time', fleetSpeed: [48, 48], decisionAge: 4,
      },
    ],
  },
];


const KanbanCard: React.FC<{ card: AiKanbanDecision }> = ({ card }) => {
    const cardFields = [
        { label: 'Confidence Score', value: card.confidenceScore.toFixed(2) },
        { label: 'Feedback Notes', value: card.feedbackNotes },
        { label: 'AI Decision Quality Assessment', value: card.qualityAssessment },
        { label: 'Decision Category (AI)', value: card.category, isBold: true },
        { label: 'Order Value (from Related Order)', value: card.orderValue.length > 0 ? card.orderValue.join(', ') : 'N/A' },
        { label: 'Harvested Quantity (tons) (from Related Crop Yield)', value: card.harvestedQuantity },
        { label: 'Weather Condition (from Related Weather Rec...)', value: card.weatherCondition },
        { label: 'Fleet Speed (from Related Fleet Telemetry)', value: card.fleetSpeed.join(', ') },
        { label: 'Decision Age (days)', value: card.decisionAge },
    ];

    return (
        <div className="bg-card border border-border rounded-lg p-4 space-y-3 text-sm">
             <div className="flex justify-between items-center text-xs text-muted-foreground">
                <span className="font-mono">{card.decision_id}</span>
                <span className="font-mono bg-muted px-2 py-0.5 rounded-full">{card.modelVersion}</span>
            </div>
            <p className="text-foreground">{card.summary}</p>
            {cardFields.map(field => (
                <div key={field.label}>
                    <p className="text-xs text-muted-foreground">{field.label}</p>
                    <p className={`text-foreground ${field.isBold ? 'font-semibold' : ''}`}>{field.value}</p>
                </div>
            ))}
        </div>
    );
};

const KanbanColumn: React.FC<{ category: KanbanCategory }> = ({ category }) => (
    <div className="flex-shrink-0 w-80 bg-background/50 rounded-lg p-2 border border-border">
        <div className="flex justify-between items-center mb-2 px-2">
            <span className={`px-2 py-0.5 text-sm font-medium rounded-full ${category.color} ${category.textColor}`}>
                {category.title}
            </span>
            <span className="text-sm font-semibold text-muted-foreground">{category.decisions.length}</span>
        </div>
        <div className="space-y-3 h-full overflow-y-auto">
            {category.decisions.map(card => <KanbanCard key={card.decision_id} card={card} />)}
        </div>
        <button className="w-full mt-2 text-muted-foreground hover:bg-muted p-2 rounded-md transition-colors text-sm flex items-center justify-center">
            <svg xmlns="http://www.w3.org/2000/svg" className="h-4 w-4 mr-1" fill="none" viewBox="0 0 24 24" stroke="currentColor"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 4v16m8-8H4" /></svg>
            Add record
        </button>
    </div>
);


const AiFeedbackKanban: React.FC = () => {
    return (
      <div className="p-6 h-full flex flex-col">
        <header className="pb-4">
            <div className="flex items-center justify-between">
                <div>
                    <h1 className="text-2xl font-bold text-foreground">AI Feedback Kanban</h1>
                    <p className="text-muted-foreground mt-1">
                        Review and validate logs of AI-driven decisions, monitor feedback loops, and assess performance... <a href="#" className="text-agrolog-blue font-medium">More</a>
                    </p>
                </div>
                <button className="bg-foreground text-background font-semibold py-2 px-4 rounded-md hover:opacity-90 transition-colors">
                    Add record
                </button>
            </div>
            <div className="mt-4 flex items-center space-x-2">
                <button className="bg-card border border-border px-3 py-1.5 rounded-md text-sm font-medium flex items-center text-foreground">
                    Decision Type
                    <svg xmlns="http://www.w3.org/2000/svg" className="h-4 w-4 ml-1 text-muted-foreground" fill="none" viewBox="0 0 24 24" stroke="currentColor"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 9l-7 7-7-7" /></svg>
                </button>
                 <button className="bg-card border border-border px-3 py-1.5 rounded-md text-sm font-medium flex items-center text-foreground">
                    Decision Date
                    <svg xmlns="http://www.w3.org/2000/svg" className="h-4 w-4 ml-1 text-muted-foreground" fill="none" viewBox="0 0 24 24" stroke="currentColor"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 9l-7 7-7-7" /></svg>
                </button>
                <div className="flex-grow"/>
                <button className="text-muted-foreground hover:text-foreground font-medium text-sm">Filter</button>
                <button className="text-muted-foreground hover:text-foreground font-medium text-sm flex items-center">
                    Sort 
                    <span className="ml-1 bg-muted text-muted-foreground text-xs font-bold rounded-full h-5 w-5 flex items-center justify-center">2</span>
                </button>
                <svg xmlns="http://www.w3.org/2000/svg" className="h-5 w-5 text-muted-foreground" fill="none" viewBox="0 0 24 24" stroke="currentColor"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M21 21l-6-6m2-5a7 7 0 11-14 0 7 7 0 0114 0z" /></svg>
            </div>
        </header>

        <div className="flex-1 overflow-x-auto pb-4">
          <div className="flex space-x-4 h-full">
            {mockKanbanData.map(category => <KanbanColumn key={category.id} category={category} />)}
          </div>
        </div>
      </div>
    );
};

export default AiFeedbackKanban;
