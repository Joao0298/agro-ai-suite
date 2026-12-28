
import React from 'react';

const daysOfWeek = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
const calendarDays = Array.from({ length: 35 }, (_, i) => {
    const day = i - 4; // Start from 26 of previous month
    if (day > 0 && day <= 30) return day;
    if (day > 30) return day - 30;
    return 26 + i;
});
const isCurrentMonth = (day: number, index: number) => {
    if (index < 5 && day > 20) return false;
    if (index > 28 && day < 10) return false;
    return true;
}

const mockEvents = [
    { day: 7, title: 'Rio Grande do Sul, Pass...', color: 'bg-yellow-400', icon: '☀️' },
    { day: 8, title: 'Paraná, Cascavel - 21.70...', color: 'bg-blue-300', icon: '💧' },
    { day: 9, title: 'Bahia, Luís Eduardo Ma...', color: 'bg-purple-300', icon: '🌱' },
];

const FilterButton: React.FC<{label: string}> = ({ label }) => (
    <button className="bg-card border border-border px-3 py-1.5 rounded-md text-sm font-medium flex items-center text-foreground">
        {label}
        <svg xmlns="http://www.w3.org/2000/svg" className="h-4 w-4 ml-1 text-muted-foreground" fill="none" viewBox="0 0 24 24" stroke="currentColor"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 9l-7 7-7-7" /></svg>
    </button>
);

const RightHeaderButton: React.FC<{label: string, value?: string}> = ({ label, value }) => (
    <button className="text-muted-foreground hover:text-foreground font-medium text-sm flex items-center">
        {label} 
        {value && <span className="ml-1 bg-muted text-muted-foreground text-xs font-bold rounded-full h-5 w-5 flex items-center justify-center">{value}</span>}
    </button>
);

const WeatherCalendar: React.FC = () => {
    return (
        <div className="p-6 h-full flex flex-col bg-background">
            <header className="pb-4">
                <div className="flex items-start justify-between">
                    <div>
                        <h1 className="text-2xl font-bold text-foreground">Weather Calendar</h1>
                        <p className="text-muted-foreground mt-1 max-w-2xl">
                            View and analyze historical and real-time weather data alongside AI-generated f... <a href="#" className="text-agrolog-blue font-medium">More</a>
                        </p>
                    </div>
                    <button className="bg-foreground text-background font-semibold py-2 px-4 rounded-md hover:opacity-90 transition-colors whitespace-nowrap">
                        Add record
                    </button>
                </div>
                <div className="mt-4 flex items-center space-x-2">
                    <FilterButton label="Forecast Type" />
                    <FilterButton label="Date Range" />
                    <div className="flex-grow"/>
                    <RightHeaderButton label="Filter"/>
                    <RightHeaderButton label="Sort" value="1"/>
                    <svg xmlns="http://www.w3.org/2000/svg" className="h-5 w-5 text-muted-foreground" fill="none" viewBox="0 0 24 24" stroke="currentColor"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M21 21l-6-6m2-5a7 7 0 11-14 0 7 7 0 0114 0z" /></svg>
                </div>
            </header>

            <div className="flex-1 border border-border bg-card rounded-lg p-4 flex flex-col">
                <div className="flex items-center mb-4">
                    <h2 className="text-xl font-semibold text-foreground">November 2026</h2>
                    <div className="ml-4 flex items-center space-x-1">
                        <button className="p-1 rounded hover:bg-muted"><svg xmlns="http://www.w3.org/2000/svg" className="h-5 w-5 text-muted-foreground" fill="none" viewBox="0 0 24 24" stroke="currentColor"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M15 19l-7-7 7-7" /></svg></button>
                        <button className="p-1 rounded hover:bg-muted"><svg xmlns="http://www.w3.org/2000/svg" className="h-5 w-5 text-muted-foreground" fill="none" viewBox="0 0 24 24" stroke="currentColor"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 5l7 7-7 7" /></svg></button>
                    </div>
                    <button className="ml-4 px-3 py-1 border border-border rounded-md text-sm font-medium text-foreground hover:bg-muted">Today</button>
                    <div className="flex-grow"/>
                     <div className="flex border border-border rounded-md text-sm text-foreground">
                        <button className="px-3 py-1 bg-muted border-r border-border">Month</button>
                        <button className="px-3 py-1 hover:bg-muted/50">See records</button>
                    </div>
                </div>
                <div className="grid grid-cols-7 text-center font-medium text-muted-foreground text-sm border-b border-border">
                    {daysOfWeek.map(day => <div key={day} className="py-2">{day}</div>)}
                </div>
                <div className="grid grid-cols-7 grid-rows-5 flex-1">
                    {calendarDays.map((day, i) => {
                        const events = mockEvents.filter(e => e.day === day && isCurrentMonth(day, i));
                        const isToday = day === 9 && isCurrentMonth(day,i);
                        return (
                            <div key={i} className={`border-r border-b border-border p-2 text-sm ${isCurrentMonth(day, i) ? 'text-foreground' : 'text-muted-foreground/30'}`}>
                                <div className={`flex justify-center items-center h-6 w-6 rounded-full ml-auto ${isToday ? 'bg-agrolog-blue text-white' : ''}`}>
                                  {day}
                                </div>
                                <div className="mt-1 space-y-1 text-left">
                                    {events.map(event => (
                                        <div key={event.title} className={`${event.color} text-xs text-gray-800 rounded px-1 py-0.5 truncate flex items-center`}>
                                            <span className="mr-1">{event.icon}</span> {event.title}
                                        </div>
                                    ))}
                                    {day === 10 && isCurrentMonth(day, i) && <div className="text-purple-500 dark:text-purple-400 text-xs truncate font-medium">2 records</div>}
                                </div>
                            </div>
                        );
                    })}
                </div>
                 <div className="p-2 text-sm text-muted-foreground">
                    5 records
                </div>
            </div>
        </div>
    );
};

export default WeatherCalendar;
