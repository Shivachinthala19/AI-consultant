import React, { useEffect, useState } from 'react';
import { api } from '../api';

interface ChatTurn {
  question: string;
  response: any;
}

export const KnowledgeChatPage: React.FC = () => {
  const [question, setQuestion] = useState('');
  const [mode, setMode] = useState<'hybrid' | 'semantic' | 'keyword'>('hybrid');
  const [chat, setChat] = useState<ChatTurn[]>([]);
  const [loading, setLoading] = useState(false);
  const [ingesting, setIngesting] = useState(false);
  const [deletingId, setDeletingId] = useState<string | null>(null);
  const [error, setError] = useState('');
  const [statusMsg, setStatusMsg] = useState('');
  const [ingestionStatus, setIngestionStatus] = useState<any>(null);
  const [escalations, setEscalations] = useState<any[]>([]);
  const [expertAnswer, setExpertAnswer] = useState<Record<string, string>>({});
  const [expertScope, setExpertScope] = useState<Record<string, string>>({});

  const refreshMeta = async () => {
    try {
      const [ing, esc] = await Promise.all([api.kbIngestionStatus(), api.kbEscalations()]);
      setIngestionStatus(ing);
      setEscalations(esc);
    } catch (e: any) {
      setError(`Knowledge Brain API unreachable: ${e.message}`);
    }
  };

  useEffect(() => {
    refreshMeta();
  }, []);

  const askQuestion = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!question.trim()) return;
    setLoading(true);
    setError('');
    try {
      const res = await api.kbQuery(question.trim(), mode);
      setChat((prev) => [...prev, { question: question.trim(), response: res }]);
      setQuestion('');
      await refreshMeta();
    } catch (e: any) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  };

  const triggerIngestion = async () => {
    setIngesting(true);
    setError('');
    setStatusMsg('');
    try {
      const res = await api.kbRunIngestion(15);
      setStatusMsg(
        `Ingestion ${res.status}: +${res.added} added, ${res.updated} updated, ${res.unchanged} unchanged, ${res.failed} failed.`
      );
      await refreshMeta();
    } catch (e: any) {
      setError(e.message);
    } finally {
      setIngesting(false);
    }
  };

  const resolveEsc = async (escId: string) => {
    const ans = (expertAnswer[escId] || '').trim();
    if (ans.length < 5) {
      setError('Please enter at least 5 characters for the expert answer.');
      return;
    }
    try {
      await api.kbResolveEscalation(escId, {
        expert_name: 'Senior Product Expert',
        approved_answer: ans,
        scope: expertScope[escId] || 'customer_specific',
        review_notes: 'Resolved from Knowledge Chat UI',
      });
      setStatusMsg(`Escalation ${escId} resolved and versioned.`);
      await refreshMeta();
    } catch (e: any) {
      setError(e.message);
    }
  };

  const deleteEsc = async (escId: string) => {
    setError('');
    setStatusMsg('');
    setDeletingId(escId);
    try {
      await api.kbDeleteEscalation(escId);
      setEscalations((prev) => prev.filter((e) => e.escalation_id !== escId));
      setChat((prev) => prev.filter((turn) => turn.response?.escalation_id !== escId));
      setExpertAnswer((prev) => {
        const next = { ...prev };
        delete next[escId];
        return next;
      });
      setExpertScope((prev) => {
        const next = { ...prev };
        delete next[escId];
        return next;
      });
      setStatusMsg(`Escalation ${escId} deleted from backend and frontend.`);
      await refreshMeta();
    } catch (e: any) {
      setError(e.message);
    } finally {
      setDeletingId(null);
    }
  };

  return (
    <div>
      {error && <div className="alert alert-err">{error}</div>}
      {statusMsg && <div className="alert alert-ok">{statusMsg}</div>}

      <div className="grid-2">
        <div className="card">
          <div className="space-between">
            <h2>Knowledge Brain Chat</h2>
            <select style={{ width: 140 }} value={mode} onChange={(e) => setMode(e.target.value as any)}>
              <option value="hybrid">Hybrid RAG</option>
              <option value="semantic">Semantic Only</option>
              <option value="keyword">Keyword Only</option>
            </select>
          </div>

          <div style={{ maxHeight: 460, overflowY: 'auto', marginBottom: 12 }}>
            {chat.length === 0 && (
              <p className="muted">Ask any Brilliant Directories product question. Unsupported questions automatically escalate to human experts.</p>
            )}
            {chat.map((turn, idx) => (
              <div key={idx} className="card" style={{ background: 'var(--panel-2)' }}>
                <div><strong>You:</strong> {turn.question}</div>
                <hr style={{ borderColor: 'var(--border)' }} />
                <div className="row" style={{ marginBottom: 8 }}>
                  <span className={`badge ${turn.response.status === 'answered' ? 'badge-ok' : 'badge-warn'}`}>
                    {turn.response.status}
                  </span>
                  {turn.response.confidence !== null && turn.response.confidence !== undefined && (
                    <span className="badge">Confidence: {Math.round(turn.response.confidence * 100)}%</span>
                  )}
                  {turn.response.needs_human && (
                    <span className="badge badge-err">Escalated: {turn.response.escalation_id}</span>
                  )}
                </div>
                <pre className="md-box" style={{ background: 'var(--panel)' }}>{turn.response.answer}</pre>

                {turn.response.sources?.length > 0 && (
                  <div style={{ marginTop: 8 }}>
                    <strong className="muted">Citations:</strong>
                    <ul>
                      {turn.response.sources.map((s: any, i: number) => (
                        <li key={i}>
                          <a href={s.url} target="_blank" rel="noreferrer" style={{ color: 'var(--primary)' }}>
                            {s.title}
                          </a>{' '}
                          <span className="muted">({s.section || 'Main'} — score {s.score})</span>
                        </li>
                      ))}
                    </ul>
                  </div>
                )}

                {turn.response.image_references?.length > 0 && (
                  <div style={{ marginTop: 8 }}>
                    <strong className="muted">Referenced Screenshots:</strong>
                    {turn.response.image_references.map((img: any, i: number) => (
                      <div key={i} className="alert" style={{ marginTop: 6 }}>
                        <div><a href={img.image_url} target="_blank" rel="noreferrer" style={{ color: 'var(--primary)' }}>{img.image_url}</a></div>
                        <div className="muted">{img.visual_description}</div>
                        {img.uncertainty && <div style={{ color: '#fcd34d', fontSize: 12 }}>Uncertainty: {img.uncertainty}</div>}
                      </div>
                    ))}
                  </div>
                )}
              </div>
            ))}
          </div>

          <form onSubmit={askQuestion} className="row">
            <input
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              placeholder="e.g., How do I connect Stripe payment keys?"
            />
            <button className="btn btn-primary" disabled={loading}>
              {loading ? 'Querying...' : 'Ask Knowledge Brain'}
            </button>
          </form>
        </div>

        <div>
          <div className="card">
            <div className="space-between">
              <h3>Ingestion Status</h3>
              <button className="btn btn-primary" onClick={triggerIngestion} disabled={ingesting}>
                {ingesting ? 'Crawling (up to 15 pages)...' : 'Run Sitemap Sync (15 pages)'}
              </button>
            </div>
            {ingestionStatus ? (
              <div>
                <div className="row" style={{ marginBottom: 10 }}>
                  <span className="badge badge-ok">Active Articles: {ingestionStatus.totals.active_articles}</span>
                  <span className="badge">Chunks: {ingestionStatus.totals.chunks}</span>
                  <span className="badge">Images: {ingestionStatus.totals.images}</span>
                </div>
                {ingestionStatus.latest_job ? (
                  <div className="muted">
                    Latest Job <strong>{ingestionStatus.latest_job.id}</strong> ({ingestionStatus.latest_job.status}):
                    +{ingestionStatus.latest_job.added_count} added, {ingestionStatus.latest_job.updated_count} updated,{' '}
                    {ingestionStatus.latest_job.unchanged_count} unchanged, {ingestionStatus.latest_job.removed_count} removed,{' '}
                    {ingestionStatus.latest_job.failed_count} failed.
                  </div>
                ) : (
                  <div className="muted">No ingestion job run yet.</div>
                )}
                <div className="muted" style={{ marginTop: 6 }}>
                  Daily scheduler next run: {ingestionStatus.scheduler_next_run || 'Configured at 02:00 UTC'}
                </div>
              </div>
            ) : (
              <p className="muted">Loading status...</p>
            )}
          </div>

          <div className="card">
            <h3>Human Escalations ({escalations.length})</h3>
            {escalations.length === 0 && <p className="muted">No escalations logged.</p>}
            {escalations.map((esc) => (
              <div key={esc.escalation_id} className="card" style={{ background: 'var(--panel-2)' }}>
                <div className="space-between">
                  <strong>{esc.escalation_id}</strong>
                  <div className="row">
                    <span className={`badge ${esc.status === 'resolved' ? 'badge-ok' : 'badge-err'}`}>{esc.status}</span>
                    <button
                      type="button"
                      className="btn btn-danger"
                      style={{ padding: '4px 10px', fontSize: 12 }}
                      disabled={deletingId === esc.escalation_id}
                      onClick={() => deleteEsc(esc.escalation_id)}
                    >
                      {deletingId === esc.escalation_id ? 'Deleting...' : 'Delete'}
                    </button>
                  </div>
                </div>
                <p style={{ margin: '6px 0' }}>{esc.question}</p>
                <div className="muted">Reason: {esc.reason} (from {esc.caller_service})</div>

                {esc.versions?.length > 0 && (
                  <div style={{ marginTop: 8 }}>
                    {esc.versions.map((v: any) => (
                      <div key={v.id} className="alert alert-ok">
                        <strong>v{v.version_number} by {v.expert_name} ({v.scope})</strong>: {v.approved_answer}
                      </div>
                    ))}
                  </div>
                )}

                {esc.status === 'open' && (
                  <div style={{ marginTop: 8 }}>
                    <textarea
                      placeholder="Enter expert-approved answer..."
                      value={expertAnswer[esc.escalation_id] || ''}
                      onChange={(e) => setExpertAnswer({ ...expertAnswer, [esc.escalation_id]: e.target.value })}
                    />
                    <div className="row" style={{ marginTop: 6 }}>
                      <select
                        style={{ width: 220 }}
                        value={expertScope[esc.escalation_id] || 'customer_specific'}
                        onChange={(e) => setExpertScope({ ...expertScope, [esc.escalation_id]: e.target.value })}
                      >
                        <option value="customer_specific">Customer-specific only</option>
                        <option value="global_doc_gap">Global documentation gap</option>
                      </select>
                      <button className="btn btn-success" onClick={() => resolveEsc(esc.escalation_id)}>
                        Save Expert Resolution
                      </button>
                    </div>
                  </div>
                )}
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
};
