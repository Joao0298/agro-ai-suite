import React from 'react';
import { ActiveView } from '../types';
import ThemeSwitcher from './ThemeSwitcher';

interface SidebarProps {
  activeView: ActiveView;
  setActiveView: (view: ActiveView) => void;
}

const NavLink: React.FC<{
  icon: React.ReactNode;
  label: string;
  isActive: boolean;
  onClick: () => void;
}> = ({ icon, label, isActive, onClick }) => (
  <a
    href="#"
    onClick={(e) => {
      e.preventDefault();
      onClick();
    }}
    className={`flex items-center px-4 py-2.5 text-sm font-medium rounded-md transition-colors ${
      isActive
        ? 'bg-agrolog-green/10 text-agrolog-green'
        : 'text-gray-300 hover:bg-white/5 hover:text-white'
    }`}
  >
    {icon}
    <span className="ml-3">{label}</span>
  </a>
);

const SubNavLink: React.FC<{
  label: string;
  isActive: boolean;
  onClick: () => void;
}> = ({ label, isActive, onClick }) => (
   <a
    href="#"
    onClick={(e) => {
      e.preventDefault();
      onClick();
    }}
    className={`block pl-14 pr-4 py-2 text-sm rounded-md transition-colors ${
      isActive
        ? 'text-agrolog-green font-semibold'
        : 'text-gray-400 hover:bg-white/5 hover:text-white'
    }`}
  >
    {label}
  </a>
)

const Sidebar: React.FC<SidebarProps> = ({ activeView, setActiveView }) => {
  const isOperationsActive = ['Operations', 'Fleet Timeline', 'Order Sync List', 'Weather Calendar'].includes(activeView);
  const isAIAgentHubActive = ['AI Agent Hub', 'AI Feedback Kanban', 'Copilot Gateway'].includes(activeView);

  return (
    <div className="w-64 bg-gray-900 text-white flex flex-col flex-shrink-0">
      <div className="h-16 flex items-center justify-between px-4 border-b border-white/10">
        <div className="flex items-center">
            <svg className="w-8 h-8 text-agrolog-green" fill="none" stroke="currentColor" viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M3 15a4 4 0 004 4h9a5 5 0 10-.1-9.999 5.002 5.002 0 10-9.78 2.096A4.001 4.001 0 003 15z"></path></svg>
            <h1 className="ml-2 text-lg font-bold">
              <span className="text-agrolog-green">AgroLog</span>
            </h1>
        </div>
        <svg xmlns="http://www.w3.org/2000/svg" className="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 9l-7 7-7-7" /></svg>
      </div>
      <nav className="flex-1 px-3 py-4 space-y-1">
        <NavLink
            icon={<svg xmlns="http://www.w3.org/2000/svg" className="h-6 w-6" fill="none" viewBox="0 0 24 24" stroke="currentColor"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M4 6h16M4 12h16M4 18h7" /></svg>}
            label="Overview"
            isActive={activeView === 'Overview'}
            onClick={() => setActiveView('Overview')}
        />
        <div>
          <NavLink
              icon={<svg xmlns="http://www.w3.org/2000/svg" className="h-6 w-6" fill="none" viewBox="0 0 24 24" stroke="currentColor"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M17.657 16.657L13.414 20.9a1.998 1.998 0 01-2.827 0l-4.244-4.243a8 8 0 1111.314 0z" /><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M15 11a3 3 0 11-6 0 3 3 0 016 0z" /></svg>}
              label="Operations"
              isActive={isOperationsActive}
              onClick={() => setActiveView('Fleet Timeline')}
          />
           {isOperationsActive && (
             <div className="mt-1 space-y-1">
                <SubNavLink label="Fleet Timeline" isActive={activeView === 'Fleet Timeline'} onClick={() => setActiveView('Fleet Timeline')} />
                <SubNavLink label="Order Sync List" isActive={activeView === 'Order Sync List'} onClick={() => setActiveView('Order Sync List')} />
                <SubNavLink label="Weather Calendar" isActive={activeView === 'Weather Calendar'} onClick={() => setActiveView('Weather Calendar')} />
            </div>
          )}
        </div>
        <div>
          <NavLink
              icon={<svg xmlns="http://www.w3.org/2000/svg" className="h-6 w-6" fill="none" viewBox="0 0 24 24" stroke="currentColor"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9.75 17L9 20l-1 1h8l-1-1-.75-3M3 13h18M5 17h14a2 2 0 002-2V5a2 2 0 00-2-2H5a2 2 0 00-2 2v10a2 2 0 002 2z" /></svg>}
              label="AI Agent Hub"
              isActive={isAIAgentHubActive}
              onClick={() => setActiveView('AI Agent Hub')}
          />
          {isAIAgentHubActive && (
             <div className="mt-1 space-y-1">
                <SubNavLink label="Copilot Gateway" isActive={activeView === 'Copilot Gateway'} onClick={() => setActiveView('Copilot Gateway')} />
                <SubNavLink label="Feedback Kanban" isActive={activeView === 'AI Feedback Kanban'} onClick={() => setActiveView('AI Feedback Kanban')} />
            </div>
          )}
        </div>
      </nav>
      <div className="px-3 py-3 border-t border-white/10 space-y-3">
        <ThemeSwitcher />
        <div className="flex items-center justify-between">
            <div className="flex items-center">
                <div className="h-9 w-9 rounded-full bg-orange-400 flex items-center justify-center font-bold text-white">J</div>
                <div className="ml-3">
                    {/* User info can go here */}
                </div>
            </div>
            <div className="flex items-center space-x-3">
                <a href="#" className="text-gray-300 hover:text-white">Share</a>
                <svg xmlns="http://www.w3.org/2000/svg" className="h-5 w-5 text-gray-300 hover:text-white" fill="none" viewBox="0 0 24 24" stroke="currentColor"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M15 17h5l-1.405-1.405A2.032 2.032 0 0118 14.158V11a6.002 6.002 0 00-4-5.659V5a2 2 0 10-4 0v.341C7.67 6.165 6 8.388 6 11v3.159c0 .538-.214 1.055-.595 1.436L4 17h5m6 0v1a3 3 0 11-6 0v-1m6 0H9" /></svg>
                <svg xmlns="http://www.w3.org/2000/svg" className="h-5 w-5 text-gray-300 hover:text-white" fill="none" viewBox="0 0 24 24" stroke="currentColor"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M11 19l-7-7 7-7m8 14l-7-7 7-7" /></svg>
            </div>
        </div>
      </div>
    </div>
  );
};

export default Sidebar;