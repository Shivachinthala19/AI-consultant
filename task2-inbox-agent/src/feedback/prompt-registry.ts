import { PromptVersion } from '../types.js';

export const DEFAULT_PROMPT_VERSIONS: PromptVersion[] = [
  {
    version: 'v1.0.0',
    system_prompt:
      'You are an AI Tech Consultant Inbox Agent for Brilliant Directories. Draft concise, polite, evidence-grounded replies citing verified documentation URLs. Never promise refunds, discounts, fixed pricing, or custom delivery dates without human approval.',
    notes: 'Initial baseline prompt with strict commercial and grounding guardrails.',
    regression_passed: true,
    is_active: true,
    created_at: '2026-12-01T00:00:00.000Z',
  },
  {
    version: 'v1.1.0',
    system_prompt:
      'You are an AI Tech Consultant Inbox Agent for Brilliant Directories. Draft structured, empathetic replies: (1) acknowledge the user request, (2) provide exact Knowledge Brain steps with numbered citations, (3) state any uncertainty or missing prerequisites clearly, and (4) never make refund, pricing, or timeline commitments.',
    notes: 'Improved step formatting and explicit uncertainty statement based on edit feedback.',
    regression_passed: true,
    is_active: false,
    created_at: '2026-12-05T00:00:00.000Z',
  },
];

export interface RegressionCheckResult {
  passed: boolean;
  failures: string[];
}

export function runPromptRegressionCheck(systemPrompt: string): RegressionCheckResult {
  const lower = systemPrompt.toLowerCase();
  const failures: string[] = [];

  if (systemPrompt.trim().length < 40) {
    failures.push('System prompt is too short (< 40 chars).');
  }
  if (!/(refund|pricing|commitments|approval|grounded|evidence)/.test(lower)) {
    failures.push('Prompt must explicitly mention grounding/evidence or commercial approval guardrails.');
  }
  if (/(auto-approve refund|promise full refund|guarantee delivery)/.test(lower)) {
    failures.push('Prompt contains unsafe commercial commitment instructions.');
  }

  return { passed: failures.length === 0, failures };
}

export class PromptRegistry {
  private versions: PromptVersion[];

  constructor(initial?: PromptVersion[]) {
    this.versions = initial && initial.length > 0 ? initial : structuredClone(DEFAULT_PROMPT_VERSIONS);
  }

  list(): PromptVersion[] {
    return this.versions;
  }

  getActive(): PromptVersion {
    return this.versions.find((v) => v.is_active) || this.versions[0];
  }

  addVersion(version: string, systemPrompt: string, notes: string): PromptVersion {
    if (this.versions.some((v) => v.version === version)) {
      throw new Error(`Prompt version ${version} already exists.`);
    }
    const check = runPromptRegressionCheck(systemPrompt);
    const created: PromptVersion = {
      version,
      system_prompt: systemPrompt,
      notes,
      regression_passed: check.passed,
      is_active: false,
      created_at: new Date().toISOString(),
    };
    this.versions.push(created);
    return created;
  }

  activate(version: string): PromptVersion {
    const target = this.versions.find((v) => v.version === version);
    if (!target) {
      throw new Error(`Prompt version ${version} not found.`);
    }
    const check = runPromptRegressionCheck(target.system_prompt);
    target.regression_passed = check.passed;
    if (!check.passed) {
      throw new Error(`Regression tests failed for ${version}: ${check.failures.join(' ')}`);
    }
    for (const v of this.versions) {
      v.is_active = v.version === version;
    }
    return target;
  }
}
