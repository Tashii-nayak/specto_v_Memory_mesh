import React from 'react';
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { Layout } from './components/Layout';
import { WorkspaceProvider } from './hooks/useWorkspace';
import { AnalyticsPage } from './pages/AnalyticsPage';
import { ChatPage } from './pages/ChatPage';
import { DashboardPage } from './pages/DashboardPage';
import { DemoWorkspacePage } from './pages/DemoWorkspacePage';
import { ExplorerPage } from './pages/ExplorerPage';
import { KnowledgeGraphPage } from './pages/KnowledgeGraphPage';
import { LandingPage } from './pages/LandingPage';
import { TimelinePage } from './pages/TimelinePage';

export const App: React.FC = () => (
  <WorkspaceProvider>
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<LandingPage />} />
        <Route element={<Layout />}>
          <Route path="/dashboard" element={<DashboardPage />} />
          <Route path="/chat" element={<ChatPage />} />
          <Route path="/explorer" element={<ExplorerPage />} />
          <Route path="/timeline" element={<TimelinePage />} />
          <Route path="/graph" element={<KnowledgeGraphPage />} />
          <Route path="/analytics" element={<AnalyticsPage />} />
          <Route path="/demo" element={<DemoWorkspacePage />} />
        </Route>
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </BrowserRouter>
  </WorkspaceProvider>
);

export default App;
