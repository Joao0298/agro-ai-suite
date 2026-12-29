export interface Kpi {
  title: string;
  value: string;
  change?: string;
  changeType?: 'increase' | 'decrease';
}

export interface OrderData {
  customer_name: string;
  customer_phone: string;
  delivery_address: string;
  delivery_city: string;
  delivery_state: string;
  delivery_zipcode: string;
  product_name: string;
  product_quantity: number;
  product_unit: string;
  delivery_date: string;
  delivery_time_window: string;
  special_instructions: string;
  reference_number: string;
  confidence_score: number;
}

export interface RouteStop {
    sequence: number;
    order_id: string;
    address: string;
    arrival_time: string;
    departure_time: string;
}

export interface RoutePrediction {
    route_id: string;
    vehicle_id: string;
    stops: RouteStop[];
    total_distance_km: number;
    total_time_hours: number;
    estimated_cost: number;
    cost_savings: number;
    savings_percentage: number;
    optimization_score: number;
    explanation: {
        algorithm: string;
        constraints_applied: string[];
        key_decisions: string[];
    };
}

export interface AuditTrailEvent {
    timestamp: string;
    action: string;
    actor: string;
    details: string;
    tx_hash: string;
}

export interface AiDecisionLog {
    decision_id: string;
    timestamp: string;
    decision_type: string;
    status: 'Success' | 'Fallback' | 'Error';
    input: object;
    output: object;
    confidence_score: number;
    reasoning: string;
    cost_usd: number;
    fallback_reason?: string;
}

export interface CropPrediction {
    region: string;
    cropType: string;
    predictedYield: number;
    optimalHarvestWindow: {
        start: string;
        end: string;
    };
    riskFactors: {
        type: string;
        probability: number;
        mitigation: string;
    }[];
}

// --- Kanban Types ---
export interface AiKanbanDecision {
  decision_id: string;
  modelVersion: string;
  timestamp: string;
  summary: string;
  confidenceScore: number;
  feedbackNotes: string;
  qualityAssessment: string;
  category: string;
  orderValue: number[];
  harvestedQuantity: number;
  weatherCondition: 'Real-Time' | 'Historical' | 'AI Forecast';
  fleetSpeed: number[];
  decisionAge: number;
}

export interface KanbanCategory {
  id: 'Routing' | 'Yield Prediction' | 'Resource Allocation' | 'Feedback Loop' | 'Weather Forecast';
  title: string;
  color: string;
  textColor: string;
  decisions: AiKanbanDecision[];
}

export type KanbanData = KanbanCategory[];


// --- Navigation Types ---
export type MainView = 'Overview' | 'Operations' | 'AI Agent Hub';
export type OperationsView = 'Fleet Timeline' | 'Order Sync List' | 'Weather Calendar';
export type AIAgentHubView = 'AI Agent Hub' | 'AI Feedback Kanban' | 'Copilot Gateway';
export type ActiveView = MainView | AIAgentHubView | OperationsView;