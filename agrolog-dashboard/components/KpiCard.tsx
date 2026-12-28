import React from 'react';
import { Kpi } from '../types';

const KpiCard: React.FC<Kpi> = ({ title, value, change, changeType }) => {
  const changeColor = changeType === 'increase' ? 'text-green-500' : 'text-red-500';

  return (
    <div className="bg-card text-card-foreground p-6 rounded-lg border border-border shadow-sm hover:border-agrolog-blue transition-colors duration-300">
      <h3 className="text-sm font-medium text-muted-foreground">{title}</h3>
      <div className="mt-2 flex items-baseline">
        <p className="text-3xl font-bold">{value}</p>
        {change && (
          <span className={`ml-2 text-sm font-semibold ${changeColor}`}>{change}</span>
        )}
      </div>
    </div>
  );
};

export default KpiCard;