import React, { Suspense, lazy, useState } from 'react';
import { ActiveView } from './types';
import Sidebar from './components/Sidebar';
import { ThemeProvider } from './contexts/ThemeContext';

const Dashboard = lazy(() => import('./components/Dashboard'));
const AiFeedbackKanban = lazy(() => import('./components/AiFeedbackKanban'));
const FleetTimeline = lazy(() => import('./components/FleetTimeline'));
const OrderSyncList = lazy(() => import('./components/OrderSyncList'));
const WeatherCalendar = lazy(() => import('./components/WeatherCalendar'));
const AIAgentHub = lazy(() => import('./components/AIAgentHub'));
const CopilotGatewayHub = lazy(() => import('./components/CopilotGatewayHub'));

const ViewFallback: React.FC = () => (
  <div className="p-6 text-sm text-muted-foreground" role="status" aria-live="polite">
    Carregando módulo...
  </div>
);

const AppContent: React.FC = () => {
  const [activeView, setActiveView] = useState<ActiveView>('Overview');

  const renderContent = () => {
    switch (activeView) {
      case 'Overview':
        return <Dashboard setActiveView={setActiveView} />;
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
          <Suspense fallback={<ViewFallback />}>{renderContent()}</Suspense>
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
};

export default App;