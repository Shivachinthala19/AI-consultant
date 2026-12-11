import { z } from 'zod';

export const EmailCategorySchema = z.enum([
  'How-to question',
  'Troubleshooting',
  'Project request',
  'Refund or cancellation',
  'Complaint',
  'Quote request',
  'Follow-up',
]);
export type EmailCategory = z.infer<typeof EmailCategorySchema>;

export const UrgencySchema = z.enum(['low', 'medium', 'high', 'critical']);
export type Urgency = z.infer<typeof UrgencySchema>;

export const RiskLevelSchema = z.enum(['low', 'medium', 'high']);
export type RiskLevel = z.infer<typeof RiskLevelSchema>;

export const IncomingEmailSchema = z.object({
  id: z.string().optional(),
  external_message_id: z.string().optional(),
  sender_email: z.string().email(),
  subject: z.string().min(2).max(300),
  body: z.string().min(5).max(10000),
  thread_context: z.string().optional(),
});
export type IncomingEmail = z.infer<typeof IncomingEmailSchema>;

export const ClassificationResultSchema = z.object({
  category: EmailCategorySchema,
  urgency: UrgencySchema,
  risk_level: RiskLevelSchema,
  customer_intent: z.string().min(3),
  knowledge_query: z.string().min(3),
});
export type ClassificationResult = z.infer<typeof ClassificationResultSchema>;

export const KnowledgeSourceSchema = z.object({
  article_id: z.string(),
  title: z.string(),
  url: z.string(),
  section: z.string().default(''),
  score: z.number(),
  snippet: z.string(),
});
export type KnowledgeSource = z.infer<typeof KnowledgeSourceSchema>;

export const KnowledgeQueryResponseSchema = z.object({
  query_id: z.string(),
  answer: z.string(),
  status: z.enum(['answered', 'insufficient_evidence']),
  sources: z.array(KnowledgeSourceSchema).default([]),
  confidence: z.number().nullable().optional(),
  needs_human: z.boolean(),
  escalation_id: z.string().nullable().optional(),
  image_references: z.array(z.record(z.any())).default([]),
});
export type KnowledgeQueryResponse = z.infer<typeof KnowledgeQueryResponseSchema>;

export const DraftOutputSchema = z.object({
  category: EmailCategorySchema,
  customer_request_summary: z.string(),
  urgency: UrgencySchema,
  risk_level: RiskLevelSchema,
  draft_reply: z.string(),
  source_references: z.array(KnowledgeSourceSchema),
  needs_human_approval: z.boolean(),
  suggested_next_action: z.string(),
});
export type DraftOutput = z.infer<typeof DraftOutputSchema>;

export const ReviewActionSchema = z.object({
  action: z.enum(['approve', 'edit', 'reject', 'escalate']),
  final_reply: z.string().optional(),
  reason: z.string().optional(),
  reviewer: z.string().default('human-reviewer'),
});
export type ReviewAction = z.infer<typeof ReviewActionSchema>;

export interface StoredEmailRecord {
  id: string;
  external_message_id: string;
  sender_email: string;
  subject: string;
  body: string;
  thread_context?: string;
  classification: ClassificationResult;
  knowledge_available: boolean;
  knowledge_status: 'answered' | 'insufficient_evidence' | 'unavailable';
  knowledge_escalation_id?: string | null;
  draft: DraftOutput & {
    draft_id: string;
    prompt_version: string;
    model_name: string;
    created_at: string;
  };
  status: 'drafted' | 'simulated_sent' | 'rejected' | 'escalated';
  delivery_label: string;
  sent_at?: string | null;
  final_sent_reply?: string | null;
  created_at: string;
}

export interface FeedbackEntry {
  id: string;
  email_id: string;
  draft_id: string;
  predicted_category: EmailCategory;
  retrieved_sources: KnowledgeSource[];
  generated_draft: string;
  human_edited_reply: string | null;
  final_sent_reply: string | null;
  model_name: string;
  prompt_version: string;
  approval_outcome: 'approved_no_edit' | 'edited_and_approved' | 'rejected' | 'escalated';
  feedback_reason: string;
  reviewer: string;
  created_at: string;
}

export interface AutonomyCounter {
  category: EmailCategory;
  consecutive_no_edit: number;
  total_approved: number;
  total_edited_or_rejected: number;
  eligible_for_trial: boolean;
  autonomy_enabled: boolean;
  manual_kill_switch: boolean;
  high_risk_always_human: boolean;
  last_reset_reason: string;
  updated_at: string;
  audit_history: Array<{ timestamp: string; event: string; detail: string }>;
}

export interface PromptVersion {
  version: string;
  system_prompt: string;
  notes: string;
  regression_passed: boolean;
  is_active: boolean;
  created_at: string;
}
