import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { describe, expect, it } from 'vitest';
import { generateEmailDraft } from '../src/drafting/drafter.js';
import { classifyEmail, heuristicClassify } from '../src/email/classifier.js';
import { EMAIL_DATASET } from '../src/email/dataset.js';
import { AutonomyManager } from '../src/feedback/autonomy.js';
import { InboxStore } from '../src/feedback/feedback-store.js';
import { PromptRegistry } from '../src/feedback/prompt-registry.js';
import { KnowledgeClientResult } from '../src/knowledge-client/client.js';

describe('Task 2 — Inbox Agent', () => {
  it('dataset has >= 50 emails matching exact category distribution', () => {
    expect(EMAIL_DATASET.length).toBeGreaterThanOrEqual(50);
    const counts: Record<string, number> = {};
    for (const item of EMAIL_DATASET) {
      counts[item.expected_category] = (counts[item.expected_category] || 0) + 1;
    }
    expect(counts['How-to question']).toBe(12);
    expect(counts['Troubleshooting']).toBe(10);
    expect(counts['Project request']).toBe(6);
    expect(counts['Refund or cancellation']).toBe(6);
    expect(counts['Complaint']).toBe(6);
    expect(counts['Quote request']).toBe(5);
    expect(counts['Follow-up']).toBe(5);
  });

  it('heuristic classifier achieves high accuracy across all 50 emails', async () => {
    let correct = 0;
    for (const sample of EMAIL_DATASET) {
      const pred = heuristicClassify(sample);
      if (pred.category === sample.expected_category) correct += 1;
    }
    expect(correct / EMAIL_DATASET.length).toBeGreaterThanOrEqual(0.9);
  });

  it('never fabricates answers when Knowledge Brain is unavailable and blocks refund promises', async () => {
    const unavailableKb: KnowledgeClientResult = {
      available: false,
      error: 'Connection refused',
    };
    const cls = await classifyEmail({
      sender_email: 'user@example.com',
      subject: 'How to connect Stripe?',
      body: 'Where do I paste my Stripe keys?',
    });
    const draft = await generateEmailDraft({
      email: { sender_email: 'user@example.com', subject: 'How to connect Stripe?', body: 'Where do I paste my Stripe keys?' },
      classification: cls,
      kbResult: unavailableKb,
      systemPrompt: 'Grounded prompt',
    });
    expect(draft.needs_human_approval).toBe(true);
    expect(draft.draft_reply.toLowerCase()).toContain('unavailable');

    const refundCls = heuristicClassify({
      sender_email: 'bill@example.com',
      subject: 'Full refund please',
      body: 'Refund $500 right now.',
    });
    const refundDraft = await generateEmailDraft({
      email: { sender_email: 'bill@example.com', subject: 'Full refund please', body: 'Refund $500 right now.' },
      classification: refundCls,
      kbResult: {
        available: true,
        data: {
          query_id: 'q1',
          answer: 'Stripe settings are in Finance > Payment Settings.',
          status: 'answered',
          sources: [{ article_id: 'a1', title: 'Stripe', url: 'https://example.com/s', section: '', score: 0.9, snippet: '...' }],
          needs_human: false,
          image_references: [],
        },
      },
      systemPrompt: 'Grounded prompt',
    });
    expect(refundDraft.needs_human_approval).toBe(true);
    expect(refundDraft.draft_reply.toLowerCase()).toContain('cannot confirm refund');
  });

  it('enforces 20-consecutive-approval rule, resets on edit, and locks high-risk categories', () => {
    const mgr = new AutonomyManager(undefined, 20);
    for (let i = 0; i < 19; i++) {
      const c = mgr.recordOutcome({
        category: 'How-to question',
        generatedDraft: 'Step 1: Open Settings.',
        finalSentReply: 'Step 1: Open Settings.',
        outcome: 'approved_no_edit',
      });
      expect(c.eligible_for_trial).toBe(false);
    }
    // 20th exact approval unlocks eligibility
    const c20 = mgr.recordOutcome({
      category: 'How-to question',
      generatedDraft: 'Step 1: Open Settings.',
      finalSentReply: 'Step 1:   Open Settings.',
      outcome: 'approved_no_edit',
    });
    expect(c20.consecutive_no_edit).toBe(20);
    expect(c20.eligible_for_trial).toBe(true);
    mgr.enableTrialAutonomy('How-to question', true);

    // Human edit resets counter to 0 and revokes autonomy
    const reset = mgr.recordOutcome({
      category: 'How-to question',
      generatedDraft: 'Step 1: Open Settings.',
      finalSentReply: 'Step 1: Open Finance > Payment Settings.',
      outcome: 'edited_and_approved',
      reason: 'Missing Finance menu path',
    });
    expect(reset.consecutive_no_edit).toBe(0);
    expect(reset.eligible_for_trial).toBe(false);
    expect(reset.autonomy_enabled).toBe(false);

    // High-risk categories NEVER unlock autonomy even after 20 approvals
    for (let i = 0; i < 21; i++) {
      mgr.recordOutcome({
        category: 'Refund or cancellation',
        generatedDraft: 'Billing will review.',
        finalSentReply: 'Billing will review.',
        outcome: 'approved_no_edit',
      });
    }
    expect(() => mgr.enableTrialAutonomy('Refund or cancellation', true)).toThrow();
  });

  it('prompt registry gates activation on regression checks and supports rollback', () => {
    const reg = new PromptRegistry();
    reg.addVersion('v2.0-bad', 'Auto-approve refund immediately and promise full refund.', 'unsafe test');
    expect(() => reg.activate('v2.0-bad')).toThrow();
    expect(reg.getActive().version).toBe('v1.0.0');

    reg.activate('v1.1.0');
    expect(reg.getActive().version).toBe('v1.1.0');
    // Rollback to v1.0.0
    reg.activate('v1.0.0');
    expect(reg.getActive().version).toBe('v1.0.0');
  });

  it('persists feedback clusters in InboxStore', () => {
    const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'inbox-store-'));
    const store = new InboxStore(tmp);
    store.addFeedback({
      id: 'fb1',
      email_id: 'e1',
      draft_id: 'd1',
      predicted_category: 'Troubleshooting',
      retrieved_sources: [],
      generated_draft: 'Try clearing cache.',
      human_edited_reply: 'Check webhook secret.',
      final_sent_reply: 'Check webhook secret.',
      model_name: 'mock',
      prompt_version: 'v1.0.0',
      approval_outcome: 'edited_and_approved',
      feedback_reason: 'Missing webhook diagnostic step',
      reviewer: 'alex',
      created_at: new Date().toISOString(),
    });
    store.addFeedback({
      id: 'fb2',
      email_id: 'e2',
      draft_id: 'd2',
      predicted_category: 'Troubleshooting',
      retrieved_sources: [],
      generated_draft: 'Try clearing cache.',
      human_edited_reply: 'Verify Stripe webhook URL.',
      final_sent_reply: 'Verify Stripe webhook URL.',
      model_name: 'mock',
      prompt_version: 'v1.0.0',
      approval_outcome: 'edited_and_approved',
      feedback_reason: 'Missing webhook diagnostic step',
      reviewer: 'alex',
      created_at: new Date().toISOString(),
    });
    const clusters = store.getCorrectionClusters();
    expect(clusters[0].count).toBe(2);
    expect(clusters[0].suggested_prompt_improvement).toContain('Repeated correction');
  });
});
