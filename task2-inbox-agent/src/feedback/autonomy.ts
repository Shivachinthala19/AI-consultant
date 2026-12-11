import { config } from '../config.js';
import { AutonomyCounter, EmailCategory } from '../types.js';

export const ALL_CATEGORIES: EmailCategory[] = [
  'How-to question',
  'Troubleshooting',
  'Project request',
  'Refund or cancellation',
  'Complaint',
  'Quote request',
  'Follow-up',
];

const ALWAYS_HUMAN_CATEGORIES: Set<EmailCategory> = new Set([
  'Refund or cancellation',
  'Complaint',
  'Quote request',
  'Project request',
]);

export function normalizeReplyForComparison(text: string): string {
  return text.replace(/\r\n/g, '\n').replace(/\s+/g, ' ').trim();
}

export class AutonomyManager {
  private counters: Map<EmailCategory, AutonomyCounter>;
  private readonly threshold: number;

  constructor(initial?: AutonomyCounter[], threshold = config.autonomyThreshold) {
    this.threshold = threshold;
    this.counters = new Map();
    for (const cat of ALL_CATEGORIES) {
      const highRiskLocked = ALWAYS_HUMAN_CATEGORIES.has(cat);
      this.counters.set(cat, {
        category: cat,
        consecutive_no_edit: 0,
        total_approved: 0,
        total_edited_or_rejected: 0,
        eligible_for_trial: false,
        autonomy_enabled: false,
        manual_kill_switch: false,
        high_risk_always_human: highRiskLocked,
        last_reset_reason: '',
        updated_at: new Date().toISOString(),
        audit_history: [],
      });
    }
    if (initial) {
      for (const item of initial) {
        this.counters.set(item.category, item);
      }
    }
  }

  recordOutcome(params: {
    category: EmailCategory;
    generatedDraft: string;
    finalSentReply: string | null;
    outcome: 'approved_no_edit' | 'edited_and_approved' | 'rejected' | 'escalated';
    reason?: string;
  }): AutonomyCounter {
    const counter = this.counters.get(params.category)!;
    const now = new Date().toISOString();

    const exactMatch =
      params.outcome === 'approved_no_edit' &&
      params.finalSentReply !== null &&
      normalizeReplyForComparison(params.generatedDraft) === normalizeReplyForComparison(params.finalSentReply);

    if (exactMatch) {
      counter.consecutive_no_edit += 1;
      counter.total_approved += 1;
      if (
        counter.consecutive_no_edit >= this.threshold &&
        !counter.high_risk_always_human &&
        !counter.manual_kill_switch
      ) {
        counter.eligible_for_trial = true;
      }
      counter.audit_history.unshift({
        timestamp: now,
        event: 'qualifying_approval',
        detail: `Consecutive count -> ${counter.consecutive_no_edit}/${this.threshold}`,
      });
    } else {
      const prev = counter.consecutive_no_edit;
      counter.consecutive_no_edit = 0;
      counter.eligible_for_trial = false;
      counter.autonomy_enabled = false;
      if (params.outcome === 'edited_and_approved') {
        counter.total_approved += 1;
      }
      counter.total_edited_or_rejected += 1;
      counter.last_reset_reason =
        params.reason || `Reset from ${prev} due to ${params.outcome} (draft differed from sent reply).`;
      counter.audit_history.unshift({
        timestamp: now,
        event: 'counter_reset',
        detail: counter.last_reset_reason,
      });
    }

    counter.audit_history = counter.audit_history.slice(0, 30);
    counter.updated_at = now;
    return counter;
  }

  toggleKillSwitch(category: EmailCategory, killSwitchActive: boolean, actor = 'operator'): AutonomyCounter {
    const counter = this.counters.get(category)!;
    const now = new Date().toISOString();
    counter.manual_kill_switch = killSwitchActive;
    if (killSwitchActive) {
      counter.autonomy_enabled = false;
      counter.eligible_for_trial = false;
      counter.last_reset_reason = `Manual off switch activated by ${actor}.`;
    } else if (!counter.high_risk_always_human && counter.consecutive_no_edit >= this.threshold) {
      counter.eligible_for_trial = true;
    }
    counter.audit_history.unshift({
      timestamp: now,
      event: killSwitchActive ? 'kill_switch_on' : 'kill_switch_off',
      detail: `Set by ${actor}`,
    });
    counter.updated_at = now;
    return counter;
  }

  enableTrialAutonomy(category: EmailCategory, enabled: boolean, actor = 'operator'): AutonomyCounter {
    const counter = this.counters.get(category)!;
    const now = new Date().toISOString();
    if (counter.high_risk_always_human) {
      throw new Error(`Category "${category}" is high-risk and must always retain human review.`);
    }
    if (enabled && (!counter.eligible_for_trial || counter.manual_kill_switch)) {
      throw new Error(
        `Category "${category}" requires ${this.threshold} consecutive unedited approvals and kill-switch off before enabling trial.`
      );
    }
    counter.autonomy_enabled = enabled;
    counter.audit_history.unshift({
      timestamp: now,
      event: enabled ? 'trial_enabled' : 'trial_disabled',
      detail: `Updated by ${actor}`,
    });
    counter.updated_at = now;
    return counter;
  }

  listAll(): AutonomyCounter[] {
    return ALL_CATEGORIES.map((c) => this.counters.get(c)!);
  }
}
