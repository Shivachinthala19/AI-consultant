import crypto from 'node:crypto';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import cors from 'cors';
import express, { Express, Request, Response } from 'express';
import { config } from './config.js';
import { generateEmailDraft } from './drafting/drafter.js';
import { classifyEmail } from './email/classifier.js';
import { EMAIL_DATASET } from './email/dataset.js';
import { ALL_CATEGORIES } from './feedback/autonomy.js';
import { InboxStore } from './feedback/feedback-store.js';
import { KnowledgeBrainClient } from './knowledge-client/client.js';
import {
  EmailCategorySchema,
  IncomingEmailSchema,
  ReviewActionSchema,
  StoredEmailRecord,
} from './types.js';

export function createApp(deps?: {
  store?: InboxStore;
  kbClient?: KnowledgeBrainClient;
}): Express {
  const store = deps?.store ?? new InboxStore();
  const kbClient = deps?.kbClient ?? new KnowledgeBrainClient();

  const app = express();
  app.use(cors());
  app.use(express.json({ limit: '1mb' }));

  app.get('/', (_req: Request, res: Response) => {
    res.json({ service: 'task2-inbox-agent', status: 'ok', health: '/health', emails: '/emails' });
  });

  app.get('/health', async (_req: Request, res: Response) => {
    const kbReachable = await kbClient.checkHealth();
    res.json({
      status: 'ok',
      service: 'task2-inbox-agent',
      llm_provider: config.useMockLlm ? 'mock' : 'anthropic',
      email_delivery_mode: config.emailDeliveryMode,
      knowledge_brain_url: config.task1BaseUrl,
      knowledge_brain_reachable: kbReachable,
      emails_count: store.emails.length,
      feedback_count: store.feedback.length,
      active_prompt_version: store.prompts.getActive().version,
    });
  });

  app.get('/dataset', (_req: Request, res: Response) => {
    res.json({
      total: EMAIL_DATASET.length,
      items: EMAIL_DATASET,
    });
  });

  app.get('/emails', (_req: Request, res: Response) => {
    res.json(store.emails);
  });

  app.post('/emails/process', async (req: Request, res: Response) => {
    const parsed = IncomingEmailSchema.safeParse(req.body);
    if (!parsed.success) {
      res.status(400).json({ error: 'Invalid email payload', details: parsed.error.flatten() });
      return;
    }

    const incoming = parsed.data;
    const extId =
      incoming.external_message_id ||
      `msg_${crypto.createHash('sha256').update(`${incoming.sender_email}:${incoming.subject}:${incoming.body}`).digest('hex').slice(0, 14)}`;

    const existing = store.findByExternalMessageId(extId);
    if (existing) {
      res.json({ duplicate_prevented: true, email: existing });
      return;
    }

    const classification = await classifyEmail(incoming);
    const kbResult = await kbClient.query(classification.knowledge_query, {
      sender_email: incoming.sender_email,
      category: classification.category,
    });

    const activePrompt = store.prompts.getActive();
    const draft = await generateEmailDraft({
      email: incoming,
      classification,
      kbResult,
      systemPrompt: activePrompt.system_prompt,
    });

    const now = new Date().toISOString();
    const record: StoredEmailRecord = {
      id: incoming.id || `eml_${crypto.randomBytes(6).toString('hex')}`,
      external_message_id: extId,
      sender_email: incoming.sender_email,
      subject: incoming.subject,
      body: incoming.body,
      thread_context: incoming.thread_context,
      classification,
      knowledge_available: kbResult.available,
      knowledge_status: kbResult.available ? kbResult.data!.status : 'unavailable',
      knowledge_escalation_id: kbResult.data?.escalation_id ?? null,
      draft: {
        ...draft,
        draft_id: `drf_${crypto.randomBytes(6).toString('hex')}`,
        prompt_version: activePrompt.version,
        model_name: config.useMockLlm ? 'mock-claude-sonnet' : config.claudePrimaryModel,
        created_at: now,
      },
      status: 'drafted',
      delivery_label: `SIMULATED (${config.emailDeliveryMode}) — not sent externally`,
      created_at: now,
    };

    store.upsertEmail(record);
    res.status(201).json({ duplicate_prevented: false, email: record });
  });

  app.post('/emails/seed', async (req: Request, res: Response) => {
    const count = Math.min(Number(req.body?.count || 10), EMAIL_DATASET.length);
    const processed: StoredEmailRecord[] = [];
    for (const sample of EMAIL_DATASET.slice(0, count)) {
      const existing = store.findByExternalMessageId(sample.id);
      if (existing) {
        processed.push(existing);
        continue;
      }
      const classification = await classifyEmail(sample);
      const kbResult = await kbClient.query(classification.knowledge_query, { sample_id: sample.id });
      const activePrompt = store.prompts.getActive();
      const draft = await generateEmailDraft({
        email: sample,
        classification,
        kbResult,
        systemPrompt: activePrompt.system_prompt,
      });
      const now = new Date().toISOString();
      const record: StoredEmailRecord = {
        id: sample.id,
        external_message_id: sample.id,
        sender_email: sample.sender_email,
        subject: sample.subject,
        body: sample.body,
        classification,
        knowledge_available: kbResult.available,
        knowledge_status: kbResult.available ? kbResult.data!.status : 'unavailable',
        knowledge_escalation_id: kbResult.data?.escalation_id ?? null,
        draft: {
          ...draft,
          draft_id: `drf_${crypto.randomBytes(6).toString('hex')}`,
          prompt_version: activePrompt.version,
          model_name: config.useMockLlm ? 'mock-claude-sonnet' : config.claudePrimaryModel,
          created_at: now,
        },
        status: 'drafted',
        delivery_label: `SIMULATED (${config.emailDeliveryMode}) — not sent externally`,
        created_at: now,
      };
      store.upsertEmail(record);
      processed.push(record);
    }
    res.json({ seeded: processed.length, emails: processed });
  });

  app.post('/emails/:id/review', async (req: Request, res: Response) => {
    const record = store.findById(String(req.params.id));
    if (!record) {
      res.status(404).json({ error: `Email ${req.params.id} not found.` });
      return;
    }

    const parsed = ReviewActionSchema.safeParse(req.body);
    if (!parsed.success) {
      res.status(400).json({ error: 'Invalid review action', details: parsed.error.flatten() });
      return;
    }

    const { action, final_reply, reason, reviewer } = parsed.data;

    // Duplicate send prevention
    if (record.status === 'simulated_sent' && (action === 'approve' || action === 'edit')) {
      res.status(409).json({
        error: 'Duplicate send prevented: this email draft has already been sent.',
        sent_at: record.sent_at,
      });
      return;
    }

    const now = new Date().toISOString();
    let outcome: 'approved_no_edit' | 'edited_and_approved' | 'rejected' | 'escalated' = 'approved_no_edit';
    let sentText: string | null = null;

    if (action === 'approve') {
      sentText = record.draft.draft_reply;
      record.status = 'simulated_sent';
      record.sent_at = now;
      record.final_sent_reply = sentText;
      record.delivery_label = `SIMULATED SEND (${config.emailDeliveryMode}) at ${now}`;
      outcome = 'approved_no_edit';
    } else if (action === 'edit') {
      if (!final_reply || final_reply.trim().length < 5) {
        res.status(400).json({ error: 'final_reply is required when action is "edit".' });
        return;
      }
      sentText = final_reply.trim();
      record.status = 'simulated_sent';
      record.sent_at = now;
      record.final_sent_reply = sentText;
      record.delivery_label = `SIMULATED SEND (HUMAN EDITED) at ${now}`;
      outcome = sentText === record.draft.draft_reply ? 'approved_no_edit' : 'edited_and_approved';
    } else if (action === 'reject') {
      record.status = 'rejected';
      outcome = 'rejected';
    } else if (action === 'escalate') {
      record.status = 'escalated';
      outcome = 'escalated';
      const escId = await kbClient.createEscalation(
        `${record.subject}: ${record.body}`,
        reason || 'Human reviewer escalated inbox email for product/specialist review.',
        { email_id: record.id, category: record.classification.category }
      );
      if (escId) {
        record.knowledge_escalation_id = escId;
      }
    }

    store.upsertEmail(record);

    store.addFeedback({
      id: `fb_${crypto.randomBytes(6).toString('hex')}`,
      email_id: record.id,
      draft_id: record.draft.draft_id,
      predicted_category: record.classification.category,
      retrieved_sources: record.draft.source_references,
      generated_draft: record.draft.draft_reply,
      human_edited_reply: action === 'edit' ? sentText : null,
      final_sent_reply: sentText,
      model_name: record.draft.model_name,
      prompt_version: record.draft.prompt_version,
      approval_outcome: outcome,
      feedback_reason: reason || '',
      reviewer,
      created_at: now,
    });

    const counter = store.autonomy.recordOutcome({
      category: record.classification.category,
      generatedDraft: record.draft.draft_reply,
      finalSentReply: sentText,
      outcome,
      reason,
    });
    store.save();

    res.json({
      email: record,
      autonomy_counter: counter,
      outcome,
    });
  });

  app.get('/feedback', (_req: Request, res: Response) => {
    res.json({
      entries: store.feedback,
      clusters: store.getCorrectionClusters(),
      prompt_versions: store.prompts.list(),
    });
  });

  app.post('/prompts', (req: Request, res: Response) => {
    const { version, system_prompt, notes } = req.body as {
      version?: string;
      system_prompt?: string;
      notes?: string;
    };
    if (!version || !system_prompt) {
      res.status(400).json({ error: 'version and system_prompt are required.' });
      return;
    }
    try {
      const created = store.prompts.addVersion(version, system_prompt, notes || '');
      store.save();
      res.status(201).json(created);
    } catch (err) {
      res.status(400).json({ error: err instanceof Error ? err.message : String(err) });
    }
  });

  app.post('/prompts/:version/activate', (req: Request, res: Response) => {
    try {
      const active = store.prompts.activate(String(req.params.version));
      store.save();
      res.json({ active_prompt: active, all_versions: store.prompts.list() });
    } catch (err) {
      res.status(400).json({ error: err instanceof Error ? err.message : String(err) });
    }
  });

  app.get('/autonomy', (_req: Request, res: Response) => {
    res.json({
      threshold: config.autonomyThreshold,
      categories: ALL_CATEGORIES,
      counters: store.autonomy.listAll(),
    });
  });

  app.post('/autonomy/toggle', (req: Request, res: Response) => {
    const catParsed = EmailCategorySchema.safeParse(req.body?.category);
    if (!catParsed.success) {
      res.status(400).json({ error: 'Invalid category.' });
      return;
    }
    try {
      let updated;
      if (typeof req.body?.manual_kill_switch === 'boolean') {
        updated = store.autonomy.toggleKillSwitch(
          catParsed.data,
          req.body.manual_kill_switch,
          req.body.actor || 'operator'
        );
      } else if (typeof req.body?.autonomy_enabled === 'boolean') {
        updated = store.autonomy.enableTrialAutonomy(
          catParsed.data,
          req.body.autonomy_enabled,
          req.body.actor || 'operator'
        );
      } else {
        res.status(400).json({ error: 'Provide manual_kill_switch or autonomy_enabled boolean.' });
        return;
      }
      store.save();
      res.json(updated);
    } catch (err) {
      res.status(400).json({ error: err instanceof Error ? err.message : String(err) });
    }
  });

  return app;
}

const isMain = process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url);
if (isMain) {
  const app = createApp();
  app.listen(config.port, () => {
    console.log(`Task 2 Inbox Agent listening on http://localhost:${config.port}`);
  });
}
