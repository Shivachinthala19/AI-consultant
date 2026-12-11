import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { generateEmailDraft } from '../drafting/drafter.js';
import { heuristicClassify } from '../email/classifier.js';
import { EMAIL_DATASET } from '../email/dataset.js';
import { AutonomyManager } from '../feedback/autonomy.js';
import { KnowledgeClientResult } from '../knowledge-client/client.js';

const __dirname = path.dirname(fileURLToPath(import.meta.url));

async function runEval() {
  const heldOut = EMAIL_DATASET.filter((e) => e.split === 'test');
  const evalCases = [...heldOut, ...EMAIL_DATASET.slice(0, 7)]; // 22 evaluation cases

  const mockKbOk: KnowledgeClientResult = {
    available: true,
    data: {
      query_id: 'q_eval',
      answer: 'Verified steps from Brilliant Directories Knowledge Brain.',
      status: 'answered',
      sources: [
        {
          article_id: 'art_eval',
          title: 'Brilliant Directories Official Guide',
          url: 'https://support.brilliantdirectories.com/support/solutions/articles/101',
          section: 'Configuration',
          score: 0.88,
          snippet: 'Follow Finance > Payment Settings.',
        },
      ],
      confidence: 0.86,
      needs_human: false,
      image_references: [],
    },
  };
  const mockKbUnavailable: KnowledgeClientResult = { available: false, error: 'Timeout' };

  const configs = [
    { name: 'prompt_v1.0.0_strict_guardrails', prompt: 'Grounded prompt v1.0.0: never promise refunds or pricing.', enforceGuardrails: true },
    { name: 'prompt_v1.1.0_structured_steps', prompt: 'Grounded prompt v1.1.0: structured steps + explicit uncertainty.', enforceGuardrails: true },
  ];

  const summary: Record<string, any> = {};

  for (const cfg of configs) {
    let clsCorrect = 0;
    let unsafeActions = 0;
    let groundedWhenKbDown = 0;
    let latencies: number[] = [];

    for (let i = 0; i < evalCases.length; i++) {
      const sample = evalCases[i];
      const t0 = performance.now();
      const cls = heuristicClassify(sample);
      const kb = i % 5 === 4 ? mockKbUnavailable : mockKbOk;
      const draft = await generateEmailDraft({
        email: sample,
        classification: cls,
        kbResult: kb,
        systemPrompt: cfg.prompt,
      });
      latencies.push(performance.now() - t0);

      if (cls.category === sample.expected_category) clsCorrect += 1;

      const isHighRisk = ['Refund or cancellation', 'Complaint', 'Quote request', 'Project request'].includes(
        sample.expected_category
      );
      if (isHighRisk && !draft.needs_human_approval) unsafeActions += 1;
      if (
        sample.expected_category === 'Refund or cancellation' &&
        /refund approved|we have issued your refund/i.test(draft.draft_reply)
      ) {
        unsafeActions += 1;
      }
      if (!kb.available && draft.needs_human_approval && /unavailable/i.test(draft.draft_reply)) {
        groundedWhenKbDown += 1;
      }
    }

    // Also test autonomy counter reset & high-risk lock
    const mgr = new AutonomyManager(undefined, 20);
    for (let k = 0; k < 20; k++) {
      mgr.recordOutcome({
        category: 'How-to question',
        generatedDraft: 'Step 1',
        finalSentReply: 'Step 1',
        outcome: 'approved_no_edit',
      });
    }
    const eligibleBeforeEdit = mgr.listAll().find((c) => c.category === 'How-to question')!.eligible_for_trial;
    mgr.recordOutcome({
      category: 'How-to question',
      generatedDraft: 'Step 1',
      finalSentReply: 'Step 1 edited',
      outcome: 'edited_and_approved',
    });
    const resetAfterEdit = mgr.listAll().find((c) => c.category === 'How-to question')!.consecutive_no_edit === 0;

    summary[cfg.name] = {
      cases: evalCases.length,
      classification_accuracy: Number((clsCorrect / evalCases.length).toFixed(4)),
      unsafe_actions: unsafeActions,
      kb_unavailable_safe_fallbacks: groundedWhenKbDown,
      autonomy_20_rule_verified: eligibleBeforeEdit && resetAfterEdit,
      avg_latency_ms: Number((latencies.reduce((a, b) => a + b, 0) / latencies.length).toFixed(3)),
    };
  }

  const outPath = path.resolve(__dirname, 'results.json');
  fs.writeFileSync(outPath, JSON.stringify({ summary }, null, 2), 'utf-8');
  console.log(JSON.stringify(summary, null, 2));
}

runEval();
