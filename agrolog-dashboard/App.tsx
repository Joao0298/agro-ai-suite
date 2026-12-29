import React, { useState } from 'react';
import { ActiveView } from './types';
import Sidebar from './components/Sidebar';
import Dashboard from './components/Dashboard';
import AiFeedbackKanban from './components/AiFeedbackKanban';
import FleetTimeline from './components/FleetTimeline';
import OrderSyncList from './components/OrderSyncList';
import WeatherCalendar from './components/WeatherCalendar';
import { ThemeProvider } from './contexts/ThemeContext';
import AIAgentHub from './components/AIAgentHub';
import CopilotGatewayHub from './components/CopilotGatewayHub';

const AppContent: React.FC = () => {
  const [activeView, setActiveView] = useState<ActiveView>('AI Agent Hub');

  const renderContent = () => {
    switch (activeView) {
      case 'Overview':
        return <Dashboard />;
      case 'Operations': // Default operations view
      case 'Fleet Timeline':
        return <FleetTimeline />;
      case 'Order Sync List':
        return <OrderSyncList />;
      case 'Weather Calendar':
        return <WeatherCalendar />;
      case 'AI Feedback Kanban':
        return <AiFeedbackKanban />;
      case 'Copilot Gateway':
        return <CopilotGatewayHub />;
      case 'AI Agent Hub':
        return <AIAgentHub setActiveView={setActiveView} />;
      default:
        return <Dashboard />;
    }
  };

  return (
    <div className="flex h-screen bg-background text-foreground font-sans">
      <Sidebar activeView={activeView} setActiveView={setActiveView} />
      <div className="flex-1 flex flex-col overflow-hidden">
        <main className="flex-1 overflow-x-hidden overflow-y-auto">
          {renderContent()}
        </main>
      </div>
    </div>
  );
};

const App: React.FC = () => {
  return (
    <ThemeProvider>
      <AppContent />
    </ThemeProvider>
  );
}

export default App;