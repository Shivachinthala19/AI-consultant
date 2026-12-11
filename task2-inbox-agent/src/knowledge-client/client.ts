import { config } from '../config.js';
import { KnowledgeQueryResponse, KnowledgeQueryResponseSchema } from '../types.js';

export interface KnowledgeClientResult {
  available: boolean;
  data?: KnowledgeQueryResponse;
  error?: string;
}

export class KnowledgeBrainClient {
  private readonly baseUrl: string;
  private readonly timeoutMs: number;
  private readonly maxRetries: number;

  constructor(baseUrl = config.task1BaseUrl, timeoutMs = 8000, maxRetries = 2) {
    this.baseUrl = baseUrl.replace(/\/$/, '');
    this.timeoutMs = timeoutMs;
    this.maxRetries = maxRetries;
  }

  async query(question: string, callerContext: Record<string, unknown> = {}): Promise<KnowledgeClientResult> {
    let lastError = 'Unknown error';

    for (let attempt = 0; attempt <= this.maxRetries; attempt++) {
      const controller = new AbortController();
      const timer = setTimeout(() => controller.abort(), this.timeoutMs);
      try {
        const res = await fetch(`${this.baseUrl}/query`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            question,
            top_k: 5,
            caller_service: 'task2-inbox-agent',
            caller_context: callerContext,
          }),
          signal: controller.signal,
        });
        clearTimeout(timer);

        if (!res.ok) {
          lastError = `Knowledge Brain returned HTTP ${res.status}`;
          if (res.status >= 500 && attempt < this.maxRetries) {
            await new Promise((r) => setTimeout(r, 300 * 2 ** attempt));
            continue;
          }
          return { available: false, error: lastError };
        }

        const raw = await res.json();
        const parsed = KnowledgeQueryResponseSchema.safeParse(raw);
        if (!parsed.success) {
          return {
            available: false,
            error: `Invalid Knowledge Brain response schema: ${parsed.error.message}`,
          };
        }
        return { available: true, data: parsed.data };
      } catch (err) {
        clearTimeout(timer);
        lastError = err instanceof Error ? err.message : String(err);
        if (attempt < this.maxRetries) {
          await new Promise((r) => setTimeout(r, 300 * 2 ** attempt));
          continue;
        }
      }
    }

    return {
      available: false,
      error: `Knowledge Brain unreachable (${lastError}). Refusing to fabricate product details.`,
    };
  }

  async createEscalation(question: string, reason: string, context: Record<string, unknown> = {}): Promise<string | null> {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), this.timeoutMs);
    try {
      const res = await fetch(`${this.baseUrl}/escalations`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          question,
          reason,
          caller_service: 'task2-inbox-agent',
          context,
        }),
        signal: controller.signal,
      });
      clearTimeout(timer);
      if (!res.ok) return null;
      const body = (await res.json()) as { escalation_id?: string };
      return body.escalation_id ?? null;
    } catch {
      clearTimeout(timer);
      return null;
    }
  }

  async checkHealth(): Promise<boolean> {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 3000);
    try {
      const res = await fetch(`${this.baseUrl}/health`, { signal: controller.signal });
      clearTimeout(timer);
      return res.ok;
    } catch {
      clearTimeout(timer);
      return false;
    }
  }
}

export const knowledgeClient = new KnowledgeBrainClient();
