import React, { useEffect, useState } from 'react';
import { api } from './api';
import { InboxAgentPage } from './pages/InboxAgentPage';
import { KnowledgeChatPage } from './pages/KnowledgeChatPage';
import { MeetingToScopePage } from './pages/MeetingToScopePage';

type Tab = 'knowledge' | 'inbox' | 'scope';

export const App: React.FC = () => {
  const [tab, setTab] = useState<Tab>('knowledge');
  const [health, setHealth] = useState<{ t1: boolean; t2: boolean; t3: boolean }>({
    t1: false,
    t2: false,
    t3: false,
  });

  useEffect(() => {
    const check = async () => {
      const [t1, t2, t3] = await Promise.all([
        api.kbHealth().then(() => true).catch(() => false),
        api.inboxHealth().then(() => true).catch(() => false),
        api.scopeHealth().then(() => true).catch(() => false),
      ]);
      setHealth({ t1, t2, t3 });
    };
    check();
    const id = setInterval(check, 15000);
    return () => clearInterval(id);
  }, []);

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="brand">
          <h1>AI Tech Consultant</h1>
          <span>Connected Knowledge Brain, Inbox Agent & Meeting-to-Scope Dashboard</span>
        </div>

        <div className="row">
          <span className={`badge ${health.t1 ? 'badge-ok' : 'badge-err'}`}>Task 1 KB (8001)</span>
          <span className={`badge ${health.t2 ? 'badge-ok' : 'badge-err'}`}>Task 2 Inbox (8002)</span>
          <span className={`badge ${health.t3 ? 'badge-ok' : 'badge-err'}`}>Task 3 Scope (8003)</span>
        </div>

        <nav className="tabs">
          <button className={`tab-btn ${tab === 'knowledge' ? 'active' : ''}`} onClick={() => setTab('knowledge')}>
            1. Knowledge Chat
          </button>
          <button className={`tab-btn ${tab === 'inbox' ? 'active' : ''}`} onClick={() => setTab('inbox')}>
            2. Inbox Agent
          </button>
          <button className={`tab-btn ${tab === 'scope' ? 'active' : ''}`} onClick={() => setTab('scope')}>
            3. Meeting to Scope
          </button>
        </nav>
      </header>

      <main className="main-container">
        {tab === 'knowledge' && <KnowledgeChatPage />}
        {tab === 'inbox' && <InboxAgentPage />}
        {tab === 'scope' && <MeetingToScopePage />}
      </main>
    </div>
  );
};
