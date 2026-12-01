import { apiClient } from './api-client';

/** Assist modes offered by the student Compiler page. */
export type CodeAssistMode = 'hint' | 'explain_error' | 'review' | 'ask';

export interface CodeAssistResponse {
  mode: CodeAssistMode;
  answer: string;
  language: string;
  is_fallback: boolean;
  model_used: string | null;
  latency_ms: number;
}

export interface HarnessGeneratedDoc {
  id: string;
  title: string;
  format: string;
  file_size_bytes: number;
  download_url: string;
  created_at?: string;
}

export interface HarnessSource {
  type?: 'document' | 'web' | string;
  filename?: string;
  doc_title?: string;
  page?: number;
  page_number?: number;
  section_title?: string;
  text?: string;
  excerpt?: string;
  title?: string;
  url?: string;
  snippet?: string;
}

export interface HarnessChatMessage {
  id: string;
  session_id: string;
  role: 'user' | 'assistant' | 'system';
  content: string;
  mode: 'chat' | 'agent';
  tool_calls?: Array<{ tool: string; args?: Record<string, any>; result?: any; error?: string }>;
  pending_action?: Record<string, any> | null;
  sources?: HarnessSource[];
  generated_doc?: HarnessGeneratedDoc | null;
  socratic_filtered?: boolean;
  total_tokens?: number;
  feedback_rating?: 'up' | 'down' | null;
  feedback_note?: string | null;
  feedback_at?: string | null;
  created_at: string;
  applied?: boolean;
}

export interface HarnessMemory {
  id: string;
  user_id: string;
  institution_id?: string | null;
  category: 'preference' | 'goal' | 'learning_style' | 'workflow' | 'context';
  content: string;
  source: 'user' | 'auto';
  is_active: boolean;
  created_at: string;
  updated_at?: string | null;
}

export interface HarnessNudge {
  id: string;
  severity: 'info' | 'warning' | 'critical';
  badge: string;
  title: string;
  description: string;
  prompt: string;
}

export interface HarnessAsyncJob {
  id: string;
  job_type: string;
  title: string;
  status: 'queued' | 'running' | 'completed' | 'failed';
  progress_pct: number;
  step_message: string;
  result_payload?: Record<string, any> | null;
  error_message?: string | null;
  created_at: string;
  completed_at?: string | null;
}

export interface AdminTraceItem {
  id: string;
  session_id?: string | null;
  user_name: string;
  user_email: string;
  role: string;
  institution_name: string;
  prompt: string;
  status: string;
  provider_used: string;
  model_used: string;
  total_tokens: number;
  estimated_cost_usd: number;
  latency_ms: number;
  tool_count: number;
  tool_calls: Array<{ tool: string; duration_ms: number; ok: boolean; error?: string | null }>;
  created_at: string;
}

export interface AdminTracesResponse {
  traces: AdminTraceItem[];
  per_tool_metrics: Array<{
    tool: string;
    calls: number;
    errors: number;
    failure_rate_pct: number;
    avg_latency_ms: number;
  }>;
  feedback_summary: {
    thumbs_up: number;
    thumbs_down: number;
    total_rated: number;
    satisfaction_pct: number | null;
  };
}

export interface ToolPolicyResponse {
  policy: {
    institution_id: string;
    disabled_tools: Record<string, string[]>;
    monthly_budget_usd: number | null;
    auto_downgrade_at_pct: number;
  };
  budget_status: {
    spend_usd: number;
    monthly_budget_usd: number | null;
    auto_downgrade_at_pct: number;
    utilization_pct: number;
    downgraded: boolean;
  };
  available_tools: Record<string, string[]>;
}

export interface HarnessChatSession {
  id: string;
  institution_id?: string | null;
  user_id: string;
  role_scope?: string;
  title: string;
  mode: 'chat' | 'agent';
  is_pinned: boolean;
  compact_memory?: string | null;
  page_context?: Record<string, any>;
  message_count: number;
  last_message?: {
    id: string;
    role: string;
    content: string;
    created_at: string;
  } | null;
  created_at: string;
  updated_at: string;
}

export interface HarnessDocument {
  id: string;
  institution_id?: string | null;
  uploaded_by: string;
  scope_type?: string;
  doc_type?: string;
  filename: string;
  file_size: number;
  page_count: number;
  chunk_count: number;
  status: string;
  created_at: string;
}

export interface HarnessMessageResponse {
  session_id: string;
  session_title: string;
  user_message: HarnessChatMessage;
  assistant_message: HarnessChatMessage;
  pending_action?: Record<string, any> | null;
  generated_doc?: HarnessGeneratedDoc | null;
  socratic_filtered?: boolean;
  sources?: HarnessSource[];
  run_id?: string | null;
}

export interface ApprovalRequestItem {
  id: string;
  reference?: string;
  action: string;
  title?: string;
  summary?: string;
  args?: Record<string, any>;
  payload?: Record<string, any>;
  preview_digest?: string | null;
  status: 'pending' | 'approved' | 'rejected' | 'escalated' | 'expired' | string;
  requested_by?: string;
  requested_by_name?: string;
  requested_by_email?: string;
  requested_by_role?: string;
  institution_id?: string | null;
  session_id?: string | null;
  run_id?: string | null;
  decision_note?: string | null;
  decided_by?: string | null;
  decided_at?: string | null;
  escalated_reason?: string | null;
  expires_at?: string | null;
  created_at?: string;
  updated_at?: string;
}

export interface CreateApprovalRequestPayload {
  action: string;
  title?: string;
  summary?: string;
  args?: Record<string, any>;
  payload?: Record<string, any>;
  preview_digest?: string;
  session_id?: string;
  run_id?: string;
  expires_in_hours?: number;
}

export interface ApprovalListResponse {
  approvals: ApprovalRequestItem[];
  total?: number;
}

export interface BudgetAlertItem {
  id: string;
  institution_id?: string | null;
  institution_name?: string;
  severity?: 'info' | 'warning' | 'critical' | string;
  threshold_pct?: number;
  utilization_pct?: number;
  spend_usd?: number;
  monthly_budget_usd?: number | null;
  message?: string;
  status?: string;
  acknowledged?: boolean;
  acknowledged_by?: string | null;
  acknowledged_at?: string | null;
  created_at?: string;
}

export interface PolicyVersionItem {
  id: string;
  version?: number | string;
  institution_id?: string | null;
  disabled_tools?: Record<string, string[]>;
  monthly_budget_usd?: number | null;
  auto_downgrade_at_pct?: number;
  changed_by?: string | null;
  changed_by_name?: string | null;
  note?: string | null;
  created_at?: string;
  is_current?: boolean;
}

export interface EvalRunItem {
  id: string;
  suite?: string;
  status: 'queued' | 'running' | 'passed' | 'failed' | 'completed' | string;
  total_cases?: number;
  passed_cases?: number;
  failed_cases?: number;
  pass_rate_pct?: number;
  duration_ms?: number;
  details?: Record<string, any>;
  triggered_by?: string | null;
  created_at?: string;
  completed_at?: string | null;
}

export const aiService = {

  // ── Unified Multi-Role AI Harness (Student, Free Learner, Instructor, Institution Admin, Platform Admin) ──

  async listHarnessSessions(): Promise<HarnessChatSession[]> {
    const { data } = await apiClient.get<{ sessions: HarnessChatSession[] }>('/ai/harness/sessions');
    return data.sessions || [];
  },

  async createHarnessSession(payload?: {
    title?: string;
    mode?: 'chat' | 'agent';
    page_context?: Record<string, any>;
  }): Promise<HarnessChatSession> {
    const { data } = await apiClient.post<{ session: HarnessChatSession }>('/ai/harness/sessions', payload ?? {});
    return data.session;
  },

  async getHarnessSession(sessionId: string): Promise<{ session: HarnessChatSession; messages: HarnessChatMessage[] }> {
    const { data } = await apiClient.get<{ session: HarnessChatSession; messages: HarnessChatMessage[] }>(
      `/ai/harness/sessions/${sessionId}`
    );
    return data;
  },

  async updateHarnessSession(
    sessionId: string,
    payload: { title?: string; is_pinned?: boolean; page_context?: Record<string, any> }
  ): Promise<HarnessChatSession> {
    const { data } = await apiClient.patch<{ session: HarnessChatSession }>(
      `/ai/harness/sessions/${sessionId}`,
      payload
    );
    return data.session;
  },

  async deleteHarnessSession(sessionId: string): Promise<void> {
    await apiClient.delete(`/ai/harness/sessions/${sessionId}`);
  },

  async sendHarnessMessage(payload: {
    prompt: string;
    mode?: 'chat' | 'agent';
    session_id?: string;
    doc_id?: string;
    web_search?: boolean;
    page_context?: Record<string, any>;
    attached_images?: Array<{ filename: string; mime_type: string; data_url?: string; caption?: string }>;
  }): Promise<HarnessMessageResponse> {
    const { data } = await apiClient.post<HarnessMessageResponse>('/ai/harness/message', payload, {
      timeout: 200_000,
    });
    return data;
  },

  async executeHarnessAction(payload: {
    action_payload?: Record<string, any>;
    message_id: string;
  }): Promise<{ success: boolean; result: any; error?: string }> {
    const { data } = await apiClient.post<{ success: boolean; result: any; error?: string }>(
      '/ai/harness/actions/execute',
      {
        message_id: payload.message_id,
        ...(payload.action_payload ? { action_payload: payload.action_payload } : {}),
      }
    );
    return data;
  },

  async cancelHarnessRun(runId: string, messageId?: string): Promise<{ status?: string }> {
    const { data } = await apiClient.post<{ status?: string }>(
      `/ai/harness/runs/${runId}/cancel`,
      messageId ? { message_id: messageId } : {}
    );
    return data;
  },

  async resumeHarnessRun(
    runId: string,
    payload: { args?: Record<string, any>; preview_digest?: string; approved?: boolean }
  ): Promise<{ success?: boolean; status?: string; result?: any; message?: string; error?: string }> {
    const { data } = await apiClient.post<{
      success?: boolean;
      status?: string;
      result?: any;
      message?: string;
      error?: string;
    }>(`/ai/harness/runs/${runId}/resume`, payload);
    return data;
  },

  async listHarnessDocuments(): Promise<HarnessDocument[]> {
    const { data } = await apiClient.get<{ documents: HarnessDocument[] }>('/ai/harness/documents');
    return data.documents || [];
  },

  async uploadHarnessDocument(file: File, scopeType?: string): Promise<{ document: HarnessDocument; message: string }> {
    const formData = new FormData();
    formData.append('file', file);
    if (scopeType) formData.append('scope_type', scopeType);
    const { data } = await apiClient.post<{ success: boolean; document: HarnessDocument; message: string }>(
      '/ai/harness/documents/upload',
      formData,
      { headers: { 'Content-Type': 'multipart/form-data' }, timeout: 60_000 }
    );
    return data;
  },

  async deleteHarnessDocument(docId: string): Promise<void> {
    await apiClient.delete(`/ai/harness/documents/${docId}`);
  },

  // ── v4 Structured Long-Term User Memory ───────────────────────────────────
  async listHarnessMemories(): Promise<HarnessMemory[]> {
    const { data } = await apiClient.get<{ memories: HarnessMemory[] }>('/ai/harness/memories');
    return data.memories || [];
  },

  async createHarnessMemory(payload: { content: string; category?: string }): Promise<HarnessMemory> {
    const { data } = await apiClient.post<{ memory: HarnessMemory }>('/ai/harness/memories', payload);
    return data.memory;
  },

  async updateHarnessMemory(
    memoryId: string,
    payload: { content?: string; category?: string; is_active?: boolean }
  ): Promise<HarnessMemory> {
    const { data } = await apiClient.patch<{ memory: HarnessMemory }>(`/ai/harness/memories/${memoryId}`, payload);
    return data.memory;
  },

  async deleteHarnessMemory(memoryId: string): Promise<void> {
    await apiClient.delete(`/ai/harness/memories/${memoryId}`);
  },

  // ── v4 Proactive Event-Driven Nudges ──────────────────────────────────────
  async getHarnessNudges(): Promise<HarnessNudge[]> {
    const { data } = await apiClient.get<{ nudges: HarnessNudge[] }>('/ai/harness/nudges');
    return data.nudges || [];
  },

  // ── v4 Async Background Jobs ──────────────────────────────────────────────
  async createHarnessAsyncJob(payload: {
    job_type: 'bulk_autograde' | 'bulk_csv_import' | 'experiment_suite' | 'report_export';
    title: string;
    input_payload?: Record<string, any>;
  }): Promise<HarnessAsyncJob> {
    const { data } = await apiClient.post<{ job: HarnessAsyncJob }>('/ai/harness/jobs', payload);
    return data.job;
  },

  async listHarnessAsyncJobs(): Promise<HarnessAsyncJob[]> {
    const { data } = await apiClient.get<{ jobs: HarnessAsyncJob[] }>('/ai/harness/jobs');
    return data.jobs || [];
  },

  async getHarnessAsyncJob(jobId: string): Promise<HarnessAsyncJob> {
    const { data } = await apiClient.get<{ job: HarnessAsyncJob }>(`/ai/harness/jobs/${jobId}`);
    return data.job;
  },

  // ── v4 Message Feedback Loop ──────────────────────────────────────────────
  async submitMessageFeedback(
    messageId: string,
    rating: 'up' | 'down' | null,
    note?: string
  ): Promise<HarnessChatMessage> {
    const { data } = await apiClient.post<{ success: boolean; message: HarnessChatMessage }>(
      `/ai/harness/messages/${messageId}/feedback`,
      { rating, ...(note ? { note } : {}) }
    );
    return data.message;
  },

  // ── v4 Platform Admin Trace Inspector & Tool Policy ───────────────────────
  async getAdminTraces(days = 30, limit = 40): Promise<AdminTracesResponse> {
    const { data } = await apiClient.get<AdminTracesResponse>('/ai/harness/admin/traces', {
      params: { days, limit },
    });
    return data;
  },

  async getToolPolicy(institutionId?: string): Promise<ToolPolicyResponse> {
    const { data } = await apiClient.get<ToolPolicyResponse>('/ai/harness/policy/tools', {
      params: institutionId ? { institution_id: institutionId } : undefined,
    });
    return data;
  },

  async updateToolPolicy(
    payload: {
      disabled_tools?: Record<string, string[]>;
      monthly_budget_usd?: number | null;
      auto_downgrade_at_pct?: number;
    },
    institutionId?: string
  ): Promise<ToolPolicyResponse> {
    const { data } = await apiClient.put<ToolPolicyResponse>('/ai/harness/policy/tools', payload, {
      params: institutionId ? { institution_id: institutionId } : undefined,
    });
    return data;
  },

  // ── v5 HITL Approval Queue ────────────────────────────────────────────────
  async listApprovals(params?: {
    status?: string;
    institution_id?: string;
    mine?: boolean;
    limit?: number;
    offset?: number;
  }): Promise<ApprovalListResponse> {
    const { data } = await apiClient.get<ApprovalListResponse>('/ai/approvals', { params });
    return {
      approvals: data?.approvals || [],
      total: data?.total ?? (data?.approvals?.length ?? 0),
    };
  },

  async createApprovalRequest(payload: CreateApprovalRequestPayload): Promise<ApprovalRequestItem> {
    const { data } = await apiClient.post<{ approval?: ApprovalRequestItem; request?: ApprovalRequestItem } & ApprovalRequestItem>(
      '/ai/approvals',
      payload
    );
    return (data?.approval || data?.request || data) as ApprovalRequestItem;
  },

  async approveRequest(
    id: string,
    note?: string,
    digest?: string
  ): Promise<{ success?: boolean; approval?: ApprovalRequestItem; result?: any; error?: string }> {
    const { data } = await apiClient.post<{ success?: boolean; approval?: ApprovalRequestItem; result?: any; error?: string }>(
      `/ai/approvals/${id}/approve`,
      {
        ...(note ? { note } : {}),
        ...(digest ? { preview_digest: digest, digest } : {}),
      }
    );
    return data;
  },

  async rejectRequest(
    id: string,
    note: string
  ): Promise<{ success?: boolean; approval?: ApprovalRequestItem; error?: string }> {
    const { data } = await apiClient.post<{ success?: boolean; approval?: ApprovalRequestItem; error?: string }>(
      `/ai/approvals/${id}/reject`,
      { note }
    );
    return data;
  },

  async escalateRequest(
    id: string,
    reason?: string
  ): Promise<{ success?: boolean; approval?: ApprovalRequestItem; error?: string }> {
    const { data } = await apiClient.post<{ success?: boolean; approval?: ApprovalRequestItem; error?: string }>(
      `/ai/approvals/${id}/escalate`,
      reason ? { reason } : {}
    );
    return data;
  },

  // ── v5 Budget Alerts (Admin & Institution) ────────────────────────────────
  async listAdminBudgetAlerts(params?: {
    status?: string;
    institution_id?: string;
    acknowledged?: boolean;
    limit?: number;
  }): Promise<BudgetAlertItem[]> {
    const { data } = await apiClient.get<{ alerts?: BudgetAlertItem[] }>('/ai/harness/admin/budget-alerts', { params });
    return data?.alerts || [];
  },

  async ackAdminBudgetAlert(id: string): Promise<{ success?: boolean; alert?: BudgetAlertItem }> {
    const { data } = await apiClient.post<{ success?: boolean; alert?: BudgetAlertItem }>(
      `/ai/harness/admin/budget-alerts/${id}/ack`
    );
    return data;
  },

  async listInstitutionBudgetAlerts(params?: {
    status?: string;
    acknowledged?: boolean;
    limit?: number;
  }): Promise<BudgetAlertItem[]> {
    const { data } = await apiClient.get<{ alerts?: BudgetAlertItem[] }>('/institution/ai/budget-alerts', { params });
    return data?.alerts || [];
  },

  async ackInstitutionBudgetAlert(id: string): Promise<{ success?: boolean; alert?: BudgetAlertItem }> {
    const { data } = await apiClient.post<{ success?: boolean; alert?: BudgetAlertItem }>(
      `/institution/ai/budget-alerts/${id}/ack`
    );
    return data;
  },

  // ── v5 Policy Version History & Rollback ──────────────────────────────────
  async listPolicyVersions(institutionId?: string): Promise<PolicyVersionItem[]> {
    const { data } = await apiClient.get<{ versions?: PolicyVersionItem[] }>('/ai/harness/admin/policy-versions', {
      params: institutionId ? { institution_id: institutionId } : undefined,
    });
    return data?.versions || [];
  },

  async rollbackPolicyVersion(versionId: string): Promise<{ success?: boolean; policy?: ToolPolicyResponse['policy']; version?: PolicyVersionItem }> {
    const { data } = await apiClient.post<{ success?: boolean; policy?: ToolPolicyResponse['policy']; version?: PolicyVersionItem }>(
      `/ai/harness/admin/policy-versions/${versionId}/rollback`
    );
    return data;
  },

  // ── v5 Golden Eval Runs ───────────────────────────────────────────────────
  async listEvalRuns(): Promise<EvalRunItem[]> {
    const { data } = await apiClient.get<{ runs?: EvalRunItem[]; eval_runs?: EvalRunItem[] }>('/ai/harness/admin/evals');
    return data?.runs || data?.eval_runs || [];
  },

  async runGoldenEvals(): Promise<EvalRunItem> {
    const { data } = await apiClient.post<{ run?: EvalRunItem; eval_run?: EvalRunItem } & EvalRunItem>(
      '/ai/harness/admin/evals/run',
      {},
      { timeout: 120_000 }
    );
    return (data?.run || data?.eval_run || data) as EvalRunItem;
  },

  async downloadGeneratedDocument(docId: string, defaultFilename = 'nexlab_document.md'): Promise<void> {
    const resp = await apiClient.get(`/ai/generated-docs/${docId}/download`, { responseType: 'blob' });
    const url = window.URL.createObjectURL(resp.data);
    const a = document.createElement('a');
    a.href = url;
    const cd = resp.headers['content-disposition'] as string | undefined;
    const match = cd?.match(/filename="?([^";]+)"?/);
    a.download = match?.[1] ?? defaultFilename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    window.URL.revokeObjectURL(url);
  },

  // ── Playground Code Assistant ───────────────────────────────────────────────
  async codeAssist(payload: {
    mode: CodeAssistMode;
    code: string;
    language: string;
    error?: string;
    stdout?: string;
    question?: string;
  }): Promise<CodeAssistResponse> {
    const { data } = await apiClient.post<CodeAssistResponse>(
      '/ai/code-assist', payload, { timeout: 40_000 },
    );
    return data;
  },

  // ── Progressive 3-Level Hint ────────────────────────────────────────────────
  async getHint(payload: {
    experiment_id: string;
    session_id?: string;
    hint_level: 1 | 2 | 3;
    code: string;
    error?: string;
    language: string;
  }) {
    const { data } = await apiClient.post('/ai/hint', payload);
    return data;
  },

  // ── Multi-turn Help Chat ────────────────────────────────────────────────────
  async chat(payload: {
    experiment_id?: string;
    messages: Array<{ role: 'user' | 'assistant'; content: string }>;
    language?: string;
  }): Promise<{ response: string }> {
    const { data } = await apiClient.post<{ response: string }>('/ai/chat', payload);
    return data;
  },

  // ── Topic Explainer (P5) ────────────────────────────────────────────────────
  async explainTopic(topic: string): Promise<{ explanation: string; model_used: string | null; is_fallback: boolean }> {
    const { data } = await apiClient.post<{ explanation: string; model_used: string | null; is_fallback: boolean }>(
      '/ai/explain-topic', { topic }, { timeout: 40_000 },
    );
    return data;
  },

  // ── Generate Viva Questions (instructor only) ───────────────────────────────
  async generateViva(payload: {
    student_id: string;
    experiment_id: string;
    code: string;
    grade_id?: string;
  }) {
    const { data } = await apiClient.post('/ai/viva/generate', payload);
    return data;
  },

  // ── Evaluate a Viva Answer ──────────────────────────────────────────────────
  async evaluateVivaAnswer(payload: {
    viva_session_id: string;
    question_index: number;
    question: string;
    answer: string;
    code?: string;
  }) {
    const { data } = await apiClient.post('/ai/viva/evaluate', payload);
    return data;
  },

  // ── Finish Viva Session (instructor) ────────────────────────────────────────
  async finishViva(vivaSessionId: string) {
    const { data } = await apiClient.post(`/ai/viva/${vivaSessionId}/finish`);
    return data;
  },

  // ── Get Viva Session Record ─────────────────────────────────────────────────
  async getVivaSession(vivaSessionId: string) {
    const { data } = await apiClient.get(`/ai/viva/${vivaSessionId}`);
    return data;
  },
};
