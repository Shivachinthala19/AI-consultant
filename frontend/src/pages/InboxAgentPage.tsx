import React, { useEffect, useState } from 'react';
import { api } from '../api';

export const InboxAgentPage: React.FC = () => {
  const [emails, setEmails] = useState<any[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [draftEditor, setDraftEditor] = useState('');
  const [reason, setReason] = useState('');
  const [autonomy, setAutonomy] = useState<any>(null);
  const [feedback, setFeedback] = useState<any>(null);
  const [newEmail, setNewEmail] = useState({ sender_email: 'customer@example.com', subject: '', body: '' });
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');

  const refresh = async () => {
    try {
      const [em, aut, fb] = await Promise.all([api.inboxEmails(), api.inboxAutonomy(), api.inboxFeedback()]);
      setEmails(em);
      setAutonomy(aut);
      setFeedback(fb);
      if (em.length > 0 && !selectedId) {
        setSelectedId(em[0].id);
        setDraftEditor(em[0].draft.draft_reply);
      }
    } catch (e: any) {
      setError(`Inbox Agent API unreachable: ${e.message}`);
    }
  };

  useEffect(() => {
    refresh();
  }, []);

  const selected = emails.find((e) => e.id === selectedId) || null;

  const selectEmail = (em: any) => {
    setSelectedId(em.id);
    setDraftEditor(em.final_sent_reply || em.draft.draft_reply);
    setReason('');
  };

  const seedSamples = async () => {
    setLoading(true);
    setError('');
    try {
      await api.inboxSeed(8);
      setNotice('Seeded sample emails and queried Task 1 Knowledge Brain.');
      await refresh();
    } catch (e: any) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  };

  const submitNewEmail = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setError('');
    try {
      const res = await api.inboxProcess(newEmail);
      setNewEmail({ sender_email: 'customer@example.com', subject: '', body: '' });
      setNotice(res.duplicate_prevented ? 'Duplicate email prevented.' : 'Email classified & drafted.');
      await refresh();
      selectEmail(res.email);
    } catch (e: any) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  };

  const handleReview = async (action: 'approve' | 'edit' | 'reject' | 'escalate') => {
    if (!selected) return;
    setError('');
    setNotice('');
    try {
      const res = await api.inboxReview(selected.id, {
        action,
        final_reply: action === 'edit' ? draftEditor : undefined,
        reason: reason || `Action: ${action}`,
        reviewer: 'human-operator',
      });
      setNotice(`Review recorded (${res.outcome}). Simulated email status updated.`);
      await refresh();
    } catch (e: any) {
      setError(e.message);
    }
  };

  const toggleKillSwitch = async (category: string, current: boolean) => {
    try {
      await api.inboxToggleAutonomy({ category, manual_kill_switch: !current });
      await refresh();
    } catch (e: any) {
      setError(e.message);
    }
  };

  return (
    <div>
      {error && <div className="alert alert-err">{error}</div>}
      {notice && <div className="alert alert-ok">{notice}</div>}

      <div className="grid-3">
        <div>
          <div className="card">
            <div className="space-between">
              <h3>Customer Inbox ({emails.length})</h3>
              <button className="btn btn-primary" onClick={seedSamples} disabled={loading}>
                Seed 8 Samples
              </button>
            </div>
            <div style={{ maxHeight: 360, overflowY: 'auto' }}>
              {emails.map((em) => (
                <div
                  key={em.id}
                  className={`list-item ${em.id === selectedId ? 'selected' : ''}`}
                  onClick={() => selectEmail(em)}
                >
                  <div className="space-between">
                    <strong>{em.subject}</strong>
                    <span className="badge">{em.status}</span>
                  </div>
                  <div className="muted">
                    {em.classification.category} | Urgency: {em.classification.urgency} | Risk: {em.classification.risk_level}
                  </div>
                </div>
              ))}
            </div>
          </div>

          <div className="card">
            <h3>Submit Test Email</h3>
            <form onSubmit={submitNewEmail}>
              <input
                placeholder="Sender email"
                value={newEmail.sender_email}
                onChange={(e) => setNewEmail({ ...newEmail, sender_email: e.target.value })}
              />
              <input
                style={{ marginTop: 8 }}
                placeholder="Subject"
                value={newEmail.subject}
                onChange={(e) => setNewEmail({ ...newEmail, subject: e.target.value })}
              />
              <textarea
                style={{ marginTop: 8 }}
                placeholder="Customer message..."
                value={newEmail.body}
                onChange={(e) => setNewEmail({ ...newEmail, body: e.target.value })}
              />
              <button className="btn btn-primary" style={{ marginTop: 8, width: '100%' }} disabled={loading}>
                Classify & Draft Reply
              </button>
            </form>
          </div>
        </div>

        <div>
          {selected ? (
            <div className="card">
              <div className="space-between">
                <h2>{selected.subject}</h2>
                <span className="badge badge-warn">{selected.delivery_label}</span>
              </div>
              <div className="row" style={{ marginBottom: 10 }}>
                <span className="badge">Category: {selected.classification.category}</span>
                <span className="badge">Urgency: {selected.classification.urgency}</span>
                <span className={`badge ${selected.classification.risk_level === 'high' ? 'badge-err' : 'badge-ok'}`}>
                  Risk: {selected.classification.risk_level}
                </span>
                <span className={`badge ${selected.knowledge_available ? 'badge-ok' : 'badge-err'}`}>
                  KB: {selected.knowledge_status}
                </span>
              </div>

              <div className="alert">
                <strong>From:</strong> {selected.sender_email}
                <p style={{ margin: '6px 0 0' }}>{selected.body}</p>
              </div>

              {selected.draft.source_references?.length > 0 && (
                <div style={{ marginBottom: 10 }}>
                  <strong className="muted">Retrieved Evidence from Task 1:</strong>
                  <ul>
                    {selected.draft.source_references.map((s: any, idx: number) => (
                      <li key={idx}>
                        <a href={s.url} target="_blank" rel="noreferrer" style={{ color: 'var(--primary)' }}>
                          {s.title}
                        </a>
                      </li>
                    ))}
                  </ul>
                </div>
              )}

              <label className="muted">Draft Reply (edit below before clicking Save Edit & Send)</label>
              <textarea
                style={{ minHeight: 160, marginTop: 6 }}
                value={draftEditor}
                onChange={(e) => setDraftEditor(e.target.value)}
              />
              <input
                style={{ marginTop: 8 }}
                placeholder="Review/edit/rejection reason (recorded for prompt feedback learning)..."
                value={reason}
                onChange={(e) => setReason(e.target.value)}
              />
              <div className="row" style={{ marginTop: 10 }}>
                <button className="btn btn-success" onClick={() => handleReview('approve')}>
                  Approve & Simulate Send
                </button>
                <button className="btn btn-primary" onClick={() => handleReview('edit')}>
                  Save Edit & Simulate Send
                </button>
                <button className="btn btn-warning" onClick={() => handleReview('escalate')}>
                  Escalate to Expert
                </button>
                <button className="btn btn-danger" onClick={() => handleReview('reject')}>
                  Reject Draft
                </button>
              </div>
            </div>
          ) : (
            <div className="card"><p className="muted">Select or seed an email to review.</p></div>
          )}

          {autonomy && (
            <div className="card">
              <h3>20-Consecutive-Approval Autonomy Monitor</h3>
              <table className="tbl">
                <thead>
                  <tr>
                    <th>Category</th>
                    <th>Streak</th>
                    <th>Trial Eligible</th>
                    <th>Guardrail</th>
                    <th>Kill Switch</th>
                  </tr>
                </thead>
                <tbody>
                  {autonomy.counters.map((c: any) => (
                    <tr key={c.category}>
                      <td>{c.category}</td>
                      <td>{c.consecutive_no_edit} / {autonomy.threshold}</td>
                      <td>{c.eligible_for_trial ? 'Eligible' : 'Not yet'}</td>
                      <td>{c.high_risk_always_human ? 'Always Human' : 'Standard'}</td>
                      <td>
                        <button className="btn" onClick={() => toggleKillSwitch(c.category, c.manual_kill_switch)}>
                          {c.manual_kill_switch ? 'Off Switch ACTIVE' : 'Active (Click to Halt)'}
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          {feedback && (
            <div className="card">
              <h3>Feedback History & Prompt Versions</h3>
              <div className="row" style={{ marginBottom: 10 }}>
                {feedback.prompt_versions.map((p: any) => (
                  <button
                    key={p.version}
                    className={`btn ${p.is_active ? 'btn-primary' : ''}`}
                    onClick={() => api.inboxActivatePrompt(p.version).then(refresh)}
                  >
                    {p.version} {p.is_active ? '(Active)' : '(Activate)'}
                  </button>
                ))}
              </div>
              {feedback.entries.slice(0, 6).map((f: any) => (
                <div key={f.id} className="alert">
                  <strong>{f.predicted_category}</strong> — {f.approval_outcome} ({f.prompt_version})
                  {f.feedback_reason && <div className="muted">Reason: {f.feedback_reason}</div>}
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
