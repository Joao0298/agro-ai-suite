
import React from 'react';

// Mock data based on the screenshot
const fleetData = [
  { id: 'TRK-1023', data: [0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0] },
  { id: 'TRK-1023 copy', data: [0,0,0,0,1,0,0,0,0,0,0,0,0,0,0,0,0], insight: { top: '60px', left: '24%', text: '-22.91 -47.06 - 62 - 71 - On - 184520 - 0 - 6363 - AI-adjusted route reduced delivery time by 12%; minor detour due to local roadwork.' } },
  { id: 'TRK-1078', data: [0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0], insight: { top: '60px', left: '20%', text: '-22.32 - 49.06 - 57 - 69 - On - 165430 - 0 - 5396 - AI recommended speed adjustment for fuel efficiency; ETA improved by 7 minutes - Minor speed fluctuation, not criti...' } },
  { id: 'TRK-1078 copy', data: [0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0] },
  { id: 'TRK-1087', data: [0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0] },
];

const timelineHeader = {
    quarters: ['Q4 2026', 'Q1 2027', 'Q2 2027', 'Q3'],
    months: ['Nov', 'Dec', 'Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct'],
    weeks: ['5', '20', '3', '17', '1', '15', '29', '12', '26', '9', '23', '6', '20', '4', '18', '1', '15', '2', '19']
};

const FilterButton: React.FC<{label: string, value?: string, hasArrow?: boolean}> = ({ label, value, hasArrow = true }) => (
    <button className="bg-card border border-border px-3 py-1.5 rounded-md text-sm font-medium flex items-center text-foreground">
        {label}{value && <span className="ml-2 bg-muted text-muted-foreground px-2 rounded">{value}</span>}
        {hasArrow && <svg xmlns="http://www.w3.org/2000/svg" className="h-4 w-4 ml-1 text-muted-foreground" fill="none" viewBox="0 0 24 24" stroke="currentColor"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 9l-7 7-7-7" /></svg>}
    </button>
);

const RightHeaderButton: React.FC<{label: string, value?: string}> = ({ label, value }) => (
    <button className="text-muted-foreground hover:text-foreground font-medium text-sm flex items-center">
        {label} 
        {value && <span className="ml-1 bg-muted text-muted-foreground text-xs font-bold rounded-full h-5 w-5 flex items-center justify-center">{value}</span>}
    </button>
);

const FleetTimeline: React.FC = () => {
    return (
        <div className="p-6 h-full flex flex-col bg-background">
            <header className="pb-4">
                <div className="flex items-start justify-between">
                    <div>
                        <h1 className="text-2xl font-bold text-foreground">Fleet Timeline</h1>
                        <p className="text-muted-foreground mt-1 max-w-2xl">
                            Monitor and analyze real-time GPS and telemetry data from logistics fleet vehicl... <a href="#" className="text-agrolog-blue font-medium">More</a>
                        </p>
                    </div>
                    <button className="bg-foreground text-background font-semibold py-2 px-4 rounded-md hover:opacity-90 transition-colors whitespace-nowrap">
                        Add record
                    </button>
                </div>
                <div className="mt-4 flex items-center space-x-2">
                    <FilterButton label="Engine Status" />
                    <FilterButton label="Date" />
                    <FilterButton label="Related Order is" value="ORD-20261101-001" />
                    <button className="text-sm font-medium text-agrolog-blue hover:opacity-80">Reset</button>
                    <div className="flex-grow"/>
                    <RightHeaderButton label="Group" value="1"/>
                    <RightHeaderButton label="Filter"/>
                    <RightHeaderButton label="Sort" value="1"/>
                    <svg xmlns="http://www.w3.org/2000/svg" className="h-5 w-5 text-muted-foreground" fill="none" viewBox="0 0 24 24" stroke="currentColor"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M21 21l-6-6m2-5a7 7 0 11-14 0 7 7 0 0114 0z" /></svg>
                </div>
            </header>

            <div className="flex-1 overflow-x-auto border border-border bg-card rounded-lg p-4">
                <div className="min-w-[1200px]">
                    {/* Timeline Header */}
                    <div className="grid grid-cols-[150px,1fr] text-sm font-medium text-muted-foreground">
                        <div className="sticky left-0 bg-card z-10"></div>
                        <div>
                             <div className="grid" style={{ gridTemplateColumns: 'repeat(19, minmax(0, 1fr))' }}>
                                <div className="py-1 col-span-4 border-b border-r border-border text-center">Q4 2026</div>
                                <div className="py-1 col-span-5 border-b border-r border-border text-center">Q1 2027</div>
                                <div className="py-1 col-span-6 border-b border-r border-border text-center">Q2 2027</div>
                                <div className="py-1 col-span-4 border-b border-border text-center">Q3</div>
                            </div>
                            <div className="grid" style={{ gridTemplateColumns: 'repeat(19, minmax(0, 1fr))' }}>
                                <div className="py-1 col-span-2 border-b border-r border-border text-center">Nov</div>
                                <div className="py-1 col-span-2 border-b border-r border-border text-center">Dec</div>
                                <div className="py-1 col-span-2 border-b border-r border-border text-center">Jan</div>
                                <div className="py-1 col-span-2 border-b border-r border-border text-center">Feb</div>
                                <div className="py-1 col-span-1 border-b border-r border-border text-center">Mar</div>
                                <div className="py-1 col-span-2 border-b border-r border-border text-center">Apr</div>
                                <div className="py-1 col-span-2 border-b border-r border-border text-center">May</div>
                                <div className="py-1 col-span-2 border-b border-r border-border text-center">Jun</div>
                                <div className="py-1 col-span-4 border-b border-border text-center">...</div>
                            </div>
                            <div className="grid text-xs text-center border-b-2 border-border" style={{ gridTemplateColumns: 'repeat(19, minmax(0, 1fr))' }}>
                                {timelineHeader.weeks.map((w, i) => <div key={i} className="py-1">{w}</div>)}
                            </div>
                        </div>
                    </div>
                    {/* Timeline Body */}
                    <div className="divide-y divide-border">
                        {fleetData.map(vehicle => (
                             <div key={vehicle.id} className="grid grid-cols-[150px,1fr] group relative">
                                <div className="sticky left-0 bg-card group-hover:bg-muted/50 z-10 p-2 border-r border-border">
                                    <div className="font-semibold text-foreground flex items-center">
                                        <svg xmlns="http://www.w3.org/2000/svg" className="h-4 w-4 mr-1 text-muted-foreground" fill="none" viewBox="0 0 24 24" stroke="currentColor"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 9l-7 7-7-7" /></svg>
                                        {vehicle.id}
                                    </div>
                                    <div className="pl-5 text-muted-foreground text-sm">Count</div>
                                </div>
                                <div className="grid items-center" style={{ gridTemplateColumns: 'repeat(19, minmax(0, 1fr))' }}>
                                    {vehicle.data.map((count, i) => (
                                        <div key={i} className="text-center text-sm py-4 text-muted-foreground">{count}</div>
                                    ))}
                                    {vehicle.insight && (
                                        <div className="absolute h-3 bg-agrolog-blue rounded-sm" style={{top: vehicle.insight.top, left: vehicle.insight.left, width: '10%'}}>
                                            <div className="absolute -top-14 left-0 w-80 bg-gray-900 text-white text-xs rounded p-2 opacity-0 group-hover:opacity-100 transition-opacity pointer-events-none z-20">
                                                {vehicle.insight.text}
                                            </div>
                                        </div>
                                    )}
                                </div>
                             </div>
                        ))}
                         <div className="grid grid-cols-[150px,1fr]">
                             <div className="sticky left-0 bg-card z-10 p-2 border-r border-border">
                                 <div className="font-semibold text-muted-foreground">8 records</div>
                             </div>
                             <div className="grid items-center" style={{ gridTemplateColumns: 'repeat(19, minmax(0, 1fr))' }}>
                                 <div className="text-center font-bold text-sm py-4 col-start-2 col-span-1 text-foreground">4</div>
                                 <div className="text-center font-bold text-sm py-4 col-start-5 col-span-1 text-foreground">1</div>
                             </div>
                         </div>
                    </div>
                </div>
            </div>
        </div>
    );
};

export default FleetTimeline;
