import { OrderData, RoutePrediction, CropPrediction } from '../types';
import {
  extractOrderAI,
  getCropPredictionAI,
  predictRouteAI,
} from './gatewayService';

export const extractDataFromDocument = async (documentText: string): Promise<OrderData> => {
  return extractOrderAI<OrderData>(documentText);
};

export const predictOptimalRoute = async (orders: OrderData[]): Promise<RoutePrediction> => {
  return predictRouteAI<RoutePrediction>(orders as unknown as Record<string, unknown>[]);
};

export const getAgriculturalPrediction = async (
  region: string,
  cropType: string
): Promise<CropPrediction> => {
  return getCropPredictionAI<CropPrediction>(region, cropType);
};
