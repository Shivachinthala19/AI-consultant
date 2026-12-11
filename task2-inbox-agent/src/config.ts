import dotenv from 'dotenv';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
dotenv.config({ path: path.resolve(__dirname, '../../.env') });

export const config = {
  port: Number(process.env.PORT || process.env.TASK2_PORT || 8002),
  task1BaseUrl: (process.env.TASK1_BASE_URL || 'http://127.0.0.1:8001').replace(/\/$/, ''),
  anthropicApiKey: (process.env.ANTHROPIC_API_KEY || '').trim(),
  claudePrimaryModel: process.env.CLAUDE_PRIMARY_MODEL || 'claude-sonnet-5-5',
  claudeFastModel: process.env.CLAUDE_FAST_MODEL || 'claude-haiku-5-5',
  llmProvider: (process.env.LLM_PROVIDER || 'anthropic').toLowerCase(),
  dataDir: path.resolve(__dirname, '..', process.env.TASK2_DATA_DIR || './data'),
  autonomyThreshold: Number(process.env.AUTONOMY_CONSECUTIVE_THRESHOLD || 20),
  emailDeliveryMode: process.env.EMAIL_DELIVERY_MODE || 'simulated',
  get useMockLlm(): boolean {
    return (
      this.llmProvider === 'mock' ||
      !this.anthropicApiKey ||
      this.anthropicApiKey === 'your_anthropic_api_key_here'
    );
  },
};
