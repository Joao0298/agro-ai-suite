
import React from 'react';
import { BarChart, Bar, LineChart, Line, PieChart, Pie, Cell, XAxis, YAxis, CartesianGrid, Tooltip, Legend, ResponsiveContainer } from 'recharts';
import { Kpi } from '../types';
import KpiCard from './KpiCard';
import ChartCard from './ChartCard';
import DataTable from './DataTable';
import { useTheme } from '../contexts/ThemeContext';

// Extended timeframe from Jan 2025 to Nov 2026
const monthlyYieldData = [
  { name: 'Jan 25', yield: 1800 }, { name: 'Feb 25', yield: 2100 }, { name: 'Mar 25', yield: 2500 },
  { name: 'Apr 25', yield: 2300 }, { name: 'May 25', yield: 2800 }, { name: 'Jun 25', yield: 3100 },
  { name: 'Jul 25', yield: 3400 }, { name: 'Aug 25', yield: 3900 }, { name: 'Sep 25', yield: 3500 },
  { name: 'Oct 25', yield: 3100 }, { name: 'Nov 25', yield: 3700 }, { name: 'Dec 25', yield: 4100 },
  { name: 'Jan 26', yield: 4500 }, { name: 'Feb 26', yield: 4800 }, { name: 'Mar 26', yield: 5200 },
  { name: 'Apr 26', yield: 5000 }, { name: 'May 26', yield: 5600 }, { name: 'Jun 26', yield: 6100 },
  { name: 'Jul 26', yield: 6800 }, { name: 'Aug 26', yield: 7500 }, { name: 'Sep 26', yield: 7100 },
  { name: 'Oct 26', yield: 6500 }, { name: 'Nov 26', yield: 8255.40 },
];

const cropYieldRecords = [
  { region: 'Mato Grosso', cropType: 'Soybean', quantity: 25050.50, aiYieldForecast: 24800, executionStatus: 'Completed' },
  { region: 'Paraná', cropType: 'Corn', quantity: 18970.30, aiYieldForecast: 19200, executionStatus: 'In Progress' },
  { region: 'Rio Grande do Sul', cropType: 'Wheat', quantity: 9780.20, aiYieldForecast: 9600, executionStatus: 'Completed' },
  { region: 'Goiás', cropType: 'Corn', quantity: 22100.70, aiYieldForecast: 21500, executionStatus: 'Pending Integration' },
  { region: 'Bahia', cropType: 'Cotton', quantity: 7540.00, aiYieldForecast: 7500, executionStatus: 'Completed' },
  { region: 'Mato Grosso do Sul', cropType: 'Soybean', quantity: 15300.00, aiYieldForecast: 15500, executionStatus: 'Completed' },
  { region: 'Santa Catarina', cropType: 'Corn', quantity: 8120.00, aiYieldForecast: 8000, executionStatus: 'In Progress' },
  { region: 'São Paulo', cropType: 'Soybean', quantity: 11500.00, aiYieldForecast: 11200, executionStatus: 'Completed' },
  { region: 'Minas Gerais', cropType: 'Corn', quantity: 13400.00, aiYieldForecast: 13000, executionStatus: 'Completed' },
  { region: 'Rio de Janeiro', cropType: 'Soybean', quantity: 1250.00, aiYieldForecast: 1350, executionStatus: 'Warning' },
  { region: 'Espírito Santo', cropType: 'Cotton', quantity: 980.00, aiYieldForecast: 1000, executionStatus: 'Completed' },
  { region: 'Mato Grosso', cropType: 'Corn', quantity: 31000.00, aiYieldForecast: 30500, executionStatus: 'Completed' },
  { region: 'Paraná', cropType: 'Soybean', quantity: 23500.00, aiYieldForecast: 23000, executionStatus: 'In Progress' },
  { region: 'Rio Grande do Sul', cropType: 'Soybean', quantity: 19800.00, aiYieldForecast: 20000, executionStatus: 'Completed' },
];

const yieldByRegionData = cropYieldRecords.reduce((acc, record) => {
    const region = acc.find(item => item.name === record.region);
    if (region) {
        region.actual += record.quantity;
        region.forecast += record.aiYieldForecast;
    } else {
        acc.push({ name: record.region, actual: record.quantity, forecast: record.aiYieldForecast });
    }
    return acc;
}, [] as { name: string; actual: number; forecast: number }[]);

const yieldByTypeData = cropYieldRecords.reduce((acc, record) => {
    const crop = acc.find(item => item.name === record.cropType);
    if (crop) {
        crop.value += record.quantity;
    } else {
        acc.push({ name: record.cropType, value: record.quantity });
    }
    return acc;
}, [] as { name: string; value: number }[]);


const COLORS = ['#34D399', '#3B82F6', '#60A5FA', '#A7F3D0'];

const Dashboard: React.FC = () => {
    const { isDarkMode } = useTheme();

    const totalYield = cropYieldRecords.reduce((sum, r) => sum + r.quantity, 0);
    const totalForecast = cropYieldRecords.reduce((sum, r) => sum + r.aiYieldForecast, 0);
    const yieldVsForecastPercentage = (totalYield / totalForecast) * 100;
    const regionsAboveExpectation = new Set(
        cropYieldRecords.filter(r => (r.quantity / r.aiYieldForecast) > 1.02).map(r => r.region)
    ).size;

    const kpis: Kpi[] = [
        { title: 'Total Crop Yield Harvested (ton)', value: totalYield.toLocaleString('en-US', {maximumFractionDigits: 0}) },
        { title: 'Avg. Yield vs. Forecast', value: `${yieldVsForecastPercentage.toFixed(1)}%`, change: '2026 Season', changeType: yieldVsForecastPercentage > 100 ? 'increase' : 'decrease' },
        { title: 'Regions Above Expectation', value: regionsAboveExpectation.toString() },
    ];
    
    const chartTextColor = isDarkMode ? 'hsl(var(--muted-foreground))' : 'hsl(var(--foreground))';
    const chartGridColor = isDarkMode ? 'hsl(var(--border))' : 'hsl(var(--border))';
    const tooltipStyle = {
      backgroundColor: 'hsl(var(--background))',
      border: `1px solid hsl(var(--border))`,
      color: 'hsl(var(--foreground))'
    };


    return (
        <section className="space-y-6 p-6">
            <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
                {kpis.map(kpi => <KpiCard key={kpi.title} {...kpi} />)}
            </div>
            
            <div className="grid grid-cols-1 lg:grid-cols-5 gap-6">
                <ChartCard title="Monthly Crop Yield Trend (2025-2026)" className="lg:col-span-3">
                    <ResponsiveContainer width="100%" height={300}>
                        <LineChart data={monthlyYieldData}>
                            <CartesianGrid strokeDasharray="3 3" stroke={chartGridColor} />
                            <XAxis dataKey="name" stroke={chartTextColor} fontSize={12} />
                            <YAxis stroke={chartTextColor} fontSize={12} tickFormatter={(value) => new Intl.NumberFormat('en-US', { notation: "compact", compactDisplay: "short" }).format(value as number)} />
                            <Tooltip contentStyle={tooltipStyle} />
                            <Legend wrapperStyle={{color: chartTextColor}}/>
                            <Line type="monotone" dataKey="yield" name="Yield (tons)" stroke="hsl(var(--primary))" strokeWidth={2} activeDot={{ r: 8 }} dot={false}/>
                        </LineChart>
                    </ResponsiveContainer>
                </ChartCard>

                <ChartCard title="Crop Yield vs AI Forecast by Region" className="lg:col-span-2">
                    <ResponsiveContainer width="100%" height={300}>
                        <BarChart data={yieldByRegionData} layout="vertical" margin={{ top: 5, right: 20, left: 40, bottom: 5 }}>
                            <CartesianGrid strokeDasharray="3 3" stroke={chartGridColor} />
                            <XAxis type="number" stroke={chartTextColor} fontSize={12} />
                            <YAxis dataKey="name" type="category" stroke={chartTextColor} fontSize={10} width={80}/>
                            <Tooltip contentStyle={tooltipStyle} />
                            <Legend wrapperStyle={{color: chartTextColor}} />
                            <Bar dataKey="actual" fill="hsl(var(--primary))" name="Actual Yield" />
                            <Bar dataKey="forecast" fill={isDarkMode ? '#475569' : '#94A3B8'} name="AI Forecast" />
                        </BarChart>
                    </ResponsiveContainer>
                </ChartCard>

                <ChartCard title="Crop Yield Distribution by Type" className="lg:col-span-5">
                     <ResponsiveContainer width="100%" height={300}>
                        <PieChart>
                            <Pie
                                data={yieldByTypeData}
                                cx="50%"
                                cy="50%"
                                labelLine={false}
                                outerRadius={110}
                                fill="#8884d8"
                                dataKey="value"
                                nameKey="name"
                                label={({ name, percent }) => `${name} ${(percent * 100).toFixed(0)}%`}
                            >
                                {yieldByTypeData.map((entry, index) => (
                                <Cell key={`cell-${index}`} fill={COLORS[index % COLORS.length]} />
                                ))}
                            </Pie>
                            <Tooltip contentStyle={tooltipStyle} formatter={(value: number) => value.toLocaleString('en-US') + ' tons'}/>
                            <Legend wrapperStyle={{color: chartTextColor}} />
                        </PieChart>
                    </ResponsiveContainer>
                </ChartCard>
            </div>
            
            <DataTable records={cropYieldRecords} />
        </section>
    );
};

export default Dashboard;
