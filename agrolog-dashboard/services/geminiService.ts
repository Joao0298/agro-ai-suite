
import { GoogleGenAI, Type } from "@google/genai";
import { OrderData, RoutePrediction, CropPrediction } from '../types';

const API_KEY = process.env.API_KEY;

if (!API_KEY) {
  console.warn("API_KEY environment variable not set. Gemini API calls will fail.");
}

const ai = new GoogleGenAI({ apiKey: API_KEY! });

const orderSchema = {
  type: Type.OBJECT,
  properties: {
    customer_name: { type: Type.STRING },
    customer_phone: { type: Type.STRING },
    delivery_address: { type: Type.STRING },
    delivery_city: { type: Type.STRING },
    delivery_state: { type: Type.STRING },
    delivery_zipcode: { type: Type.STRING },
    product_name: { type: Type.STRING },
    product_quantity: { type: Type.NUMBER },
    product_unit: { type: Type.STRING },
    delivery_date: { type: Type.STRING, description: "YYYY-MM-DD" },
    delivery_time_window: { type: Type.STRING, description: "HH:MM-HH:MM" },
    special_instructions: { type: Type.STRING },
    reference_number: { type: Type.STRING },
    confidence_score: { type: Type.NUMBER, description: "0-1 confidence score." },
  },
  required: ["customer_name", "delivery_address", "product_name", "product_quantity", "product_unit", "delivery_date", "confidence_score"]
};

const routeSchema = {
    type: Type.OBJECT,
    properties: {
        route_id: { type: Type.STRING },
        vehicle_id: { type: Type.STRING },
        stops: {
            type: Type.ARRAY,
            items: {
                type: Type.OBJECT,
                properties: {
                    sequence: { type: Type.INTEGER },
                    order_id: { type: Type.STRING },
                    address: { type: Type.STRING },
                    arrival_time: { type: Type.STRING },
                    departure_time: { type: Type.STRING },
                },
                required: ["sequence", "order_id", "address", "arrival_time", "departure_time"]
            }
        },
        total_distance_km: { type: Type.NUMBER },
        total_time_hours: { type: Type.NUMBER },
        estimated_cost: { type: Type.NUMBER },
        cost_savings: { type: Type.NUMBER },
        savings_percentage: { type: Type.NUMBER },
        optimization_score: { type: Type.NUMBER },
        explanation: {
            type: Type.OBJECT,
            properties: {
                algorithm: { type: Type.STRING },
                constraints_applied: { type: Type.ARRAY, items: { type: Type.STRING } },
                key_decisions: { type: Type.ARRAY, items: { type: Type.STRING } },
            },
            required: ["algorithm", "constraints_applied"]
        }
    },
    required: ["route_id", "stops", "total_distance_km", "total_time_hours", "estimated_cost", "optimization_score", "explanation"]
};

const cropPredictionSchema = {
    type: Type.OBJECT,
    properties: {
        region: { type: Type.STRING },
        cropType: { type: Type.STRING },
        predictedYield: { type: Type.NUMBER, description: "in tons per hectare" },
        optimalHarvestWindow: {
            type: Type.OBJECT,
            properties: {
                start: { type: Type.STRING, description: "YYYY-MM-DD" },
                end: { type: Type.STRING, description: "YYYY-MM-DD" },
            },
            required: ["start", "end"]
        },
        riskFactors: {
            type: Type.ARRAY,
            items: {
                type: Type.OBJECT,
                properties: {
                    type: { type: Type.STRING, description: "'Drought' | 'Pest' | 'Frost' | 'Heatwave'" },
                    probability: { type: Type.NUMBER, description: "0-1 probability score" },
                    mitigation: { type: Type.STRING, description: "Suggested mitigation strategy." },
                },
                required: ["type", "probability"]
            }
        },
    },
    required: ["region", "cropType", "predictedYield", "optimalHarvestWindow", "riskFactors"]
};


export const extractDataFromDocument = async (documentText: string): Promise<OrderData> => {
    const prompt = `You are an expert agricultural logistics data analyst. Analyze the provided document and extract logistics data based on the JSON schema. Standardize units (e.g., "50 ton" -> quantity: 50, unit: "toneladas"). If a field is unclear, lower the 'confidence_score'. Respond ONLY with the valid JSON. Document: --- ${documentText} ---`;
    const response = await ai.models.generateContent({
        model: "gemini-3-flash-preview",
        contents: prompt,
        config: { responseMimeType: "application/json", responseSchema: orderSchema, temperature: 0.1 }
    });
    return JSON.parse(response.text.trim()) as OrderData;
};

export const predictOptimalRoute = async (orders: OrderData[]): Promise<RoutePrediction> => {
    const prompt = `You are a logistics optimization AI based on the Vehicle Routing Problem (VRP). Given a list of orders, vehicle capacity (assume 40 tons), and real-time constraints, generate the most efficient route. Provide a detailed explanation for your decisions. Orders: --- ${JSON.stringify(orders, null, 2)} ---`;
    const response = await ai.models.generateContent({
        model: "gemini-3-pro-preview",
        contents: prompt,
        config: { responseMimeType: "application/json", responseSchema: routeSchema, temperature: 0.4 }
    });
    return JSON.parse(response.text.trim()) as RoutePrediction;
};

export const getAgriculturalPrediction = async (region: string, cropType: string): Promise<CropPrediction> => {
    const prompt = `You are an agricultural AI specialist. Based on historical data, weather forecasts, and satellite imagery analysis, provide a detailed crop prediction for ${cropType} in the ${region} region. Include yield forecast, optimal harvest window, and key risk factors.`;
    const response = await ai.models.generateContent({
        model: "gemini-3-pro-preview",
        contents: prompt,
        config: { responseMimeType: "application/json", responseSchema: cropPredictionSchema, temperature: 0.5 }
    });
    return JSON.parse(response.text.trim()) as CropPrediction;
};
