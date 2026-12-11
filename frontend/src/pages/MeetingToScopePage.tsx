import React, { useEffect, useState } from 'react';
import { api } from '../api';

export const MeetingToScopePage: React.FC = () => {
  const [samples, setSamples] = useState<Record<string, string>>({});
  const [projects, setProjects] = useState<any[]>([]);
  const [selectedProjectId, setSelectedProjectId] = useState<string>('');
  const [projectName, setProjectName] = useState('Acme Chamber Business Directory');
  const [clientName, setClientName] = useState('Acme Chamber');
  const [meetingTitle, setMeetingTitle] = useState('Discovery Meeting');
  const [transcript, setTranscript] = useState('');
  const [followupTranscript, setFollowupTranscript] = useState('');
  const [hourlyRate, setHourlyRate] = useState(125);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');

  const refresh = async () => {
    try {
      const [smp, prj] = await Promise.all([api.scopeSamples(), api.scopeProjects()]);
      setSamples(smp);
      setProjects(prj);
      if (smp.meeting_01_discovery && !transcript) {
        setTranscript(smp.meeting_01_discovery);
      }
      if (smp.meeting_02_followup_scope_change && !followupTranscript) {
        setFollowupTranscript(smp.meeting_02_followup_scope_change);
      }
      if (prj.length > 0 && !selectedProjectId) {
        setSelectedProjectId(prj[0].project_id);
      }
    } catch (e: any) {
      setError(`Meeting-to-Scope API unreachable: ${e.message}`);
    }
  };

  useEffect(() => {
    refresh();
  }, []);

  const currentProject = projects.find((p) => p.project_id === selectedProjectId) || projects[0] || null;
  const latestScope = currentProject?.scope_versions?.[currentProject.scope_versions.length - 1] || null;
  const latestProposal = currentProject?.proposals?.[currentProject.proposals.length - 1] || null;

  const analyzeTranscript = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setError('');
    setNotice('');
    try {
      const res = await api.scopeAnalyze({
        project_name: projectName,
        client_name: clientName,
        meeting_title: meetingTitle,
        transcript,
        hourly_rate_usd: hourlyRate,
      });
      setSelectedProjectId(res.project.project_id);
      setNotice('5-agent Meeting-to-Scope pipeline completed. Proposal is awaiting human approval.');
      await refresh();
    } catch (e: any) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  };

  const approveProposal = async (action: 'approve' | 'reject') => {
    if (!latestProposal) return;
    setError('');
    try {
      await api.scopeApproveProposal(latestProposal.proposal_id, {
        action,
        reviewer_name: 'Lead Consultant',
        notes: action === 'approve' ? 'Baseline approved for client delivery' : 'Needs revision',
      });
      setNotice(action === 'approve' ? 'Baseline proposal APPROVED! Follow-up diffing is now unlocked.' : 'Proposal rejected.');
      await refresh();
    } catch (e: any) {
      setError(e.message);
    }
  };

  const runFollowup = async () => {
    if (!currentProject) return;
    setLoading(true);
    setError('');
    setNotice('');
    try {
      const res = await api.scopeFollowup(currentProject.project_id, {
        meeting_title: 'Follow-up Scope Alignment',
        transcript: followupTranscript,
        hourly_rate_usd: hourlyRate,
      });
      setNotice(res.diff.summary);
      await refresh();
    } catch (e: any) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div>
      {error && <div className="alert alert-err">{error}</div>}
      {notice && <div className="alert alert-ok">{notice}</div>}

      <div className="grid-2">
        <div className="card">
          <h2>1. Transcript Input & Multi-Agent Run</h2>
          <div className="row" style={{ marginBottom: 10 }}>
            {Object.keys(samples).map((key) => (
              <button
                key={key}
                type="button"
                className="btn"
                onClick={() => setTranscript(samples[key])}
              >
                Load {key}
              </button>
            ))}
          </div>

          <form onSubmit={analyzeTranscript}>
            <div className="grid-2">
              <div>
                <label className="muted">Project Name</label>
                <input value={projectName} onChange={(e) => setProjectName(e.target.value)} />
              </div>
              <div>
                <label className="muted">Client Name</label>
                <input value={clientName} onChange={(e) => setClientName(e.target.value)} />
              </div>
            </div>
            <div className="grid-2" style={{ marginTop: 8 }}>
              <div>
                <label className="muted">Meeting Title</label>
                <input value={meetingTitle} onChange={(e) => setMeetingTitle(e.target.value)} />
              </div>
              <div>
                <label className="muted">Hourly Rate (USD)</label>
                <input
                  type="number"
                  value={hourlyRate}
                  onChange={(e) => setHourlyRate(Number(e.target.value))}
                />
              </div>
            </div>
            <label className="muted" style={{ display: 'block', marginTop: 8 }}>Meeting Transcript</label>
            <textarea
              style={{ minHeight: 160 }}
              value={transcript}
              onChange={(e) => setTranscript(e.target.value)}
            />
            <button className="btn btn-primary" style={{ marginTop: 10 }} disabled={loading}>
              {loading ? 'Running 5 Agents...' : 'Analyze Transcript & Generate Proposal'}
            </button>
          </form>
        </div>

        <div className="card">
          <h2>2. Follow-Up Meeting Comparison (Against Human-Approved Baseline)</h2>
          <div className="row" style={{ marginBottom: 8 }}>
            <select
              value={currentProject?.project_id || ''}
              onChange={(e) => setSelectedProjectId(e.target.value)}
            >
              {projects.length === 0 && <option value="">No projects analyzed yet</option>}
              {projects.map((p) => (
                <option key={p.project_id} value={p.project_id}>
                  {p.name} ({p.approved_baseline_scope_id ? 'Baseline Approved' : 'Awaiting Approval'})
                </option>
              ))}
            </select>
          </div>
          <textarea
            style={{ minHeight: 160 }}
            placeholder="Paste follow-up transcript..."
            value={followupTranscript}
            onChange={(e) => setFollowupTranscript(e.target.value)}
          />
          <button
            className="btn btn-warning"
            style={{ marginTop: 10 }}
            disabled={loading || !currentProject}
            onClick={runFollowup}
          >
            Compare Follow-up vs Approved Baseline
          </button>

          {latestScope?.diff && (
            <div className="alert alert-warn" style={{ marginTop: 12 }}>
              <strong>Change Report ({latestScope.diff.delta_likely_hours >= 0 ? '+' : ''}{latestScope.diff.delta_likely_hours}h likely):</strong>
              <ul>
                <li><strong>Added:</strong> {latestScope.diff.added_requirements.join(' | ') || 'None'}</li>
                <li><strong>Modified:</strong> {latestScope.diff.modified_requirements.join(' | ') || 'None'}</li>
                <li><strong>Removed:</strong> {latestScope.diff.removed_requirements.join(' | ') || 'None'}</li>
                <li><strong>Out-of-Scope:</strong> {latestScope.diff.out_of_scope_requests.join(' | ') || 'None'}</li>
                <li><strong>Delivery Shift:</strong> {latestScope.diff.changed_delivery_expectations.join(' | ') || 'None'}</li>
              </ul>
            </div>
          )}
        </div>
      </div>

      {latestScope && latestProposal && (
        <div>
          <div className="card">
            <div className="space-between">
              <h3>Requirements & Task 1 Product Feasibility (v{latestScope.version_number})</h3>
              <span className={`badge ${latestScope.is_human_approved ? 'badge-ok' : 'badge-warn'}`}>
                {latestScope.is_human_approved ? 'Human-Approved Baseline' : 'Draft Pending Human Approval'}
              </span>
            </div>
            <table className="tbl">
              <thead>
                <tr>
                  <th>Code</th>
                  <th>Requirement</th>
                  <th>Source</th>
                  <th>Origin</th>
                  <th>Feasibility (via Task 1)</th>
                  <th>Status</th>
                </tr>
              </thead>
              <tbody>
                {latestScope.requirements.map((r: any) => (
                  <tr key={r.req_code}>
                    <td><strong>{r.req_code}</strong></td>
                    <td>{r.description}</td>
                    <td className="muted">{r.transcript_source}</td>
                    <td><span className="badge">{r.origin}</span></td>
                    <td>
                      <span className="badge">{r.feasibility_classification}</span>
                      <div className="muted">{r.existing_product_solution}</div>
                    </td>
                    <td>{r.status}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="grid-2">
            <div className="card">
              <h3>Developer Task Estimates</h3>
              <div className="alert">
                <strong>Totals:</strong> Low {latestScope.effort.total_low_hours}h (\${latestScope.effort.estimated_low_usd}) |
                Likely {latestScope.effort.total_likely_hours}h (\${latestScope.effort.estimated_likely_usd}) |
                High {latestScope.effort.total_high_hours}h (\${latestScope.effort.estimated_high_usd})
                <div className="muted">{latestScope.effort.pricing_disclaimer}</div>
              </div>
              <table className="tbl">
                <thead>
                  <tr>
                    <th>Task</th>
                    <th>Category</th>
                    <th>Low / Likely / High</th>
                    <th>Uncertainty</th>
                  </tr>
                </thead>
                <tbody>
                  {latestScope.tasks.map((t: any) => (
                    <tr key={t.task_id}>
                      <td><strong>{t.task_id}</strong>: {t.title}</td>
                      <td>{t.category}</td>
                      <td>{t.low_hours} / {t.likely_hours} / {t.high_hours}h</td>
                      <td>{t.uncertainty}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <div className="card">
              <div className="space-between">
                <h3>Client Proposal Preview</h3>
                <span className={`badge ${latestProposal.approval_status === 'approved' ? 'badge-ok' : 'badge-warn'}`}>
                  {latestProposal.approval_status}
                </span>
              </div>
              <div className="row" style={{ marginBottom: 10 }}>
                <button className="btn btn-success" onClick={() => approveProposal('approve')}>
                  Approve Proposal & Lock Baseline
                </button>
                <button className="btn btn-danger" onClick={() => approveProposal('reject')}>
                  Reject Proposal
                </button>
              </div>
              <pre className="md-box" style={{ maxHeight: 380, overflowY: 'auto' }}>
                {latestProposal.proposal_markdown}
              </pre>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
