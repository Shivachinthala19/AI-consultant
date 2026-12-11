import fs from 'node:fs';
import path from 'node:path';
import { config } from '../config.js';
import {
  AutonomyCounter,
  EmailCategory,
  FeedbackEntry,
  PromptVersion,
  StoredEmailRecord,
} from '../types.js';
import { AutonomyManager } from './autonomy.js';
import { PromptRegistry } from './prompt-registry.js';

interface PersistedState {
  emails: StoredEmailRecord[];
  feedback: FeedbackEntry[];
  autonomy: AutonomyCounter[];
  prompts: PromptVersion[];
}

export class InboxStore {
  private readonly filePath: string;
  public emails: StoredEmailRecord[] = [];
  public feedback: FeedbackEntry[] = [];
  public autonomy: AutonomyManager;
  public prompts: PromptRegistry;

  constructor(dataDir = config.dataDir, filename = 'inbox_state.json') {
    fs.mkdirSync(dataDir, { recursive: true });
    this.filePath = path.join(dataDir, filename);
    this.autonomy = new AutonomyManager();
    this.prompts = new PromptRegistry();
    this.load();
  }

  private load(): void {
    if (!fs.existsSync(this.filePath)) {
      this.save();
      return;
    }
    try {
      const parsed = JSON.parse(fs.readFileSync(this.filePath, 'utf-8')) as Partial<PersistedState>;
      this.emails = parsed.emails || [];
      this.feedback = parsed.feedback || [];
      this.autonomy = new AutonomyManager(parsed.autonomy);
      this.prompts = new PromptRegistry(parsed.prompts);
    } catch {
      this.save();
    }
  }

  save(): void {
    const payload: PersistedState = {
      emails: this.emails,
      feedback: this.feedback,
      autonomy: this.autonomy.listAll(),
      prompts: this.prompts.list(),
    };
    fs.writeFileSync(this.filePath, JSON.stringify(payload, null, 2), 'utf-8');
  }

  findByExternalMessageId(extId: string): StoredEmailRecord | undefined {
    return this.emails.find((e) => e.external_message_id === extId);
  }

  findById(id: string): StoredEmailRecord | undefined {
    return this.emails.find((e) => e.id === id);
  }

  upsertEmail(record: StoredEmailRecord): void {
    const idx = this.emails.findIndex((e) => e.id === record.id);
    if (idx >= 0) {
      this.emails[idx] = record;
    } else {
      this.emails.unshift(record);
    }
    this.save();
  }

  addFeedback(entry: FeedbackEntry): void {
    this.feedback.unshift(entry);
    this.save();
  }

  getCorrectionClusters(): Array<{
    category: EmailCategory;
    reason_summary: string;
    count: number;
    suggested_prompt_improvement: string;
  }> {
    const counts = new Map<string, { category: EmailCategory; reason: string; count: number }>();
    for (const fb of this.feedback) {
      if (fb.approval_outcome === 'approved_no_edit') continue;
      const reason = (fb.feedback_reason || fb.approval_outcome).trim();
      const key = `${fb.predicted_category}::${reason.toLowerCase()}`;
      const existing = counts.get(key);
      if (existing) {
        existing.count += 1;
      } else {
        counts.set(key, { category: fb.predicted_category, reason, count: 1 });
      }
    }

    return Array.from(counts.values())
      .sort((a, b) => b.count - a.count)
      .map((item) => ({
        category: item.category,
        reason_summary: item.reason,
        count: item.count,
        suggested_prompt_improvement:
          item.count >= 2
            ? `Repeated correction (${item.count}x) in ${item.category}: update prompt template to address "${item.reason}" and run regression check before activation.`
            : `Monitor "${item.reason}" in ${item.category} for recurring pattern.`,
      }));
  }
}
