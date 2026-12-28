import React from 'react';
import ChartCard from './ChartCard';

interface DataRecord {
  region: string;
  cropType: string;
  quantity: number;
  aiYieldForecast: number;
  executionStatus: string;
}

interface DataTableProps {
    records: DataRecord[];
}

const getPerformanceInfo = (quantity: number, forecast: number) => {
  const percentage = (quantity / forecast) * 100;
  let performance;
  if (percentage > 102) {
    performance = 'Above Expectation';
  } else if (percentage >= 98) {
    performance = 'On Target';
  } else if (percentage > 95) {
      performance = 'Slightly Below';
  } else {
    performance = 'Below Expectation';
  }
  return {
    yieldVsForecast: Math.round(percentage),
    performance: performance,
  };
};

const getPerformanceClass = (performance: string) => {
  switch (performance) {
    case 'Above Expectation': return 'bg-green-100 text-green-800 dark:bg-green-900/50 dark:text-green-300';
    case 'On Target': return 'bg-blue-100 text-blue-800 dark:bg-blue-900/50 dark:text-blue-300';
    case 'Slightly Below': return 'bg-yellow-100 text-yellow-800 dark:bg-yellow-900/50 dark:text-yellow-300';
    case 'Warning': return 'bg-orange-100 text-orange-800 dark:bg-orange-900/50 dark:text-orange-300';
    default: return 'bg-red-100 text-red-800 dark:bg-red-900/50 dark:text-red-300';
  }
};


const DataTable: React.FC<DataTableProps> = ({ records }) => {
  return (
    <ChartCard title="Crop Yields, Forecasts & Performance by Crop Type and Region">
      <div className="overflow-x-auto">
        <table className="min-w-full divide-y divide-border">
          <thead className="bg-muted/50">
            <tr>
              {['Region', 'Crop Type', 'Quantity Harvested (ton)', 'AI Forecast (ton)', 'Yield vs Forecast (%)', 'Status', 'Performance'].map(header => (
                <th key={header} scope="col" className="px-6 py-3 text-left text-xs font-medium text-muted-foreground uppercase tracking-wider">
                  {header}
                </th>
              ))}
            </tr>
          </thead>
          <tbody className="bg-card divide-y divide-border">
            {records.map((row, index) => {
              const { yieldVsForecast, performance } = getPerformanceInfo(row.quantity, row.aiYieldForecast);
              return (
                <tr key={index} className="hover:bg-muted/50 transition-colors duration-200">
                  <td className="px-6 py-4 whitespace-nowrap text-sm font-medium text-card-foreground">{row.region}</td>
                  <td className="px-6 py-4 whitespace-nowrap text-sm text-muted-foreground">{row.cropType}</td>
                  <td className="px-6 py-4 whitespace-nowrap text-sm text-muted-foreground">{row.quantity.toLocaleString('en-US', { maximumFractionDigits: 2 })}</td>
                  <td className="px-6 py-4 whitespace-nowrap text-sm text-muted-foreground">{row.aiYieldForecast.toLocaleString('en-US')}</td>
                  <td className="px-6 py-4 whitespace-nowrap text-sm text-muted-foreground">{yieldVsForecast}%</td>
                  <td className="px-6 py-4 whitespace-nowrap text-sm text-muted-foreground">{row.executionStatus}</td>
                  <td className="px-6 py-4 whitespace-nowrap text-sm">
                    <span className={`px-2 inline-flex text-xs leading-5 font-semibold rounded-full ${getPerformanceClass(performance)}`}>
                      {performance}
                    </span>
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
    </ChartCard>
  );
};

export default DataTable;