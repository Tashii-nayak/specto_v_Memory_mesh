import React, { createContext, useContext, useState } from 'react';

interface WorkspaceContextValue {
  workspaceId: 'default' | 'demo';
  setWorkspaceId: (id: 'default' | 'demo') => void;
  isDemo: boolean;
}

const WorkspaceContext = createContext<WorkspaceContextValue | undefined>(undefined);

export const WorkspaceProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [workspaceId, setWorkspaceId] = useState<'default' | 'demo'>('default');

  return (
    <WorkspaceContext.Provider
      value={{
        workspaceId,
        setWorkspaceId,
        isDemo: workspaceId === 'demo',
      }}
    >
      {children}
    </WorkspaceContext.Provider>
  );
};

// eslint-disable-next-line react-refresh/only-export-components
export function useWorkspace(): WorkspaceContextValue {
  const ctx = useContext(WorkspaceContext);
  if (!ctx) {
    throw new Error('useWorkspace must be used inside WorkspaceProvider');
  }
  return ctx;
}
