const GATEWAY_URL = (import.meta.env.VITE_API_GATEWAY_URL || '').replace(/\/$/, '');
const TASK1_URL = (import.meta.env.VITE_TASK1_URL || (GATEWAY_URL ? `${GATEWAY_URL}/task1` : 'http://127.0.0.1:8001')).replace(/\/$/, '');
const TASK2_URL = (import.meta.env.VITE_TASK2_URL || (GATEWAY_URL ? `${GATEWAY_URL}/task2` : 'http://127.0.0.1:8002')).replace(/\/$/, '');
const TASK3_URL = (import.meta.env.VITE_TASK3_URL || (GATEWAY_URL ? `${GATEWAY_URL}/task3` : 'http://127.0.0.1:8003')).replace(/\/$/, '');

async function requestJson<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, {
    ...init,
    headers: { 'Content-Type': 'application/json', ...(init?.headers || {}) },
  });
  const body = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(body.detail || body.error || `HTTP ${res.status}`);
  }
  return body as T;
}

export const api = {
  // Task 1: Knowledge Brain
  kbHealth: () => requestJson<any>(`${TASK1_URL}/health`),
  kbQuery: (question: string, retrieval_mode = 'hybrid') =>
    requestJson<any>(`${TASK1_URL}/query`, {
      method: 'POST',
      body: JSON.stringify({ question, top_k: 5, retrieval_mode, caller_service: 'frontend' }),
    }),
  kbIngestionStatus: () => requestJson<any>(`${TASK1_URL}/ingestion/status`),
  kbRunIngestion: (limit_pages = 15) =>
    requestJson<any>(`${TASK1_URL}/ingestion/run`, {
      method: 'POST',
      body: JSON.stringify({ limit_pages, resume: true, analyze_images: true }),
    }),
  kbEscalations: () => requestJson<any[]>(`${TASK1_URL}/escalations`),
  kbResolveEscalation: (id: string, payload: any) =>
    requestJson<any>(`${TASK1_URL}/escalations/${id}/resolve`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  kbDeleteEscalation: (id: string) =>
    requestJson<any>(`${TASK1_URL}/escalations/${id}`, {
      method: 'DELETE',
    }),

  // Task 2: Inbox Agent
  inboxHealth: () => requestJson<any>(`${TASK2_URL}/health`),
  inboxEmails: () => requestJson<any[]>(`${TASK2_URL}/emails`),
  inboxSeed: (count = 8) =>
    requestJson<any>(`${TASK2_URL}/emails/seed`, {
      method: 'POST',
      body: JSON.stringify({ count }),
    }),
  inboxProcess: (payload: { sender_email: string; subject: string; body: string }) =>
    requestJson<any>(`${TASK2_URL}/emails/process`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  inboxReview: (id: string, payload: any) =>
    requestJson<any>(`${TASK2_URL}/emails/${id}/review`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  inboxFeedback: () => requestJson<any>(`${TASK2_URL}/feedback`),
  inboxActivatePrompt: (version: string) =>
    requestJson<any>(`${TASK2_URL}/prompts/${encodeURIComponent(version)}/activate`, { method: 'POST' }),
  inboxAutonomy: () => requestJson<any>(`${TASK2_URL}/autonomy`),
  inboxToggleAutonomy: (payload: any) =>
    requestJson<any>(`${TASK2_URL}/autonomy/toggle`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  // Task 3: Meeting to Scope
  scopeHealth: () => requestJson<any>(`${TASK3_URL}/health`),
  scopeSamples: () => requestJson<Record<string, string>>(`${TASK3_URL}/transcripts/samples`),
  scopeProjects: () => requestJson<any[]>(`${TASK3_URL}/projects`),
  scopeAnalyze: (payload: any) =>
    requestJson<any>(`${TASK3_URL}/transcripts/analyze`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  scopeApproveProposal: (proposalId: string, payload: any) =>
    requestJson<any>(`${TASK3_URL}/proposals/${proposalId}/approve`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
  scopeFollowup: (projectId: string, payload: any) =>
    requestJson<any>(`${TASK3_URL}/projects/${projectId}/followup`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
};
