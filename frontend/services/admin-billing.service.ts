import { apiClient } from '@/services/api-client';
import type { Institution, CreateInstitutionDto } from '@/services/admin.service';

// ── Types ─────────────────────────────────────────────────────────────────────

export type PlanScope = 'institution' | 'individual';
export type BillingCycle = 'monthly' | 'yearly';
export type InvoiceStatus = 'pending' | 'paid' | 'failed' | 'void';
export type GatewayProvider = 'manual' | 'stripe' | 'razorpay';
export type GatewayMode = 'test' | 'live';

export interface PlanTier {
  id: string;
  key: string;
  scope: PlanScope;
  name: string;
  description: string;
  price_monthly: number | null;
  price_yearly: number | null;
  currency: string;
  price_label: string | null;
  students_limit: number | null;
  instructors_limit: number | null;
  subjects_limit: number | null;
  ai_daily_calls: number;
  ai_tokens_monthly: number;
  cpu_limit_per_run?: number | null;
  memory_mb_per_run?: number | null;
  disk_mb_per_run?: number | null;
  storage_gb_limit?: number | null;
  run_timeout_sec?: number | null;
  compile_timeout_sec?: number | null;
  max_concurrent_runs?: number | null;
  daily_exec_runs_limit?: number | null;
  pids_limit?: number | null;
  allow_custom_envs?: boolean | null;
  features: string[];
  is_public: boolean;
  is_active: boolean;
  sort_order: number;
  created_at?: string | null;
  updated_at?: string | null;
}

export interface PlanTierInput {
  key?: string;
  scope: PlanScope;
  name: string;
  description?: string;
  price_monthly: number | null;
  price_yearly: number | null;
  currency?: string;
  price_label?: string | null;
  students_limit: number | null;
  instructors_limit: number | null;
  subjects_limit: number | null;
  ai_daily_calls: number;
  ai_tokens_monthly: number;
  cpu_limit_per_run?: number | null;
  memory_mb_per_run?: number | null;
  disk_mb_per_run?: number | null;
  storage_gb_limit?: number | null;
  run_timeout_sec?: number | null;
  compile_timeout_sec?: number | null;
  max_concurrent_runs?: number | null;
  daily_exec_runs_limit?: number | null;
  pids_limit?: number | null;
  allow_custom_envs?: boolean | null;
  features: string[];
  is_public: boolean;
  is_active: boolean;
  sort_order?: number;
}

export interface BillingSummary {
  mrr: number;
  arr: number;
  collected_total: number;
  pending_total: number;
  overdue_total: number;
  overdue_count: number;
  plan_distribution: Record<string, number>;
  expiring_trials_count: number;
  total_institutions: number;
  currency: string;
}

export interface GlobalInvoice {
  id: string;
  institution_id: string;
  institution_name: string;
  invoice_number: string;
  amount: number;
  currency?: string;
  plan?: string;
  billing_cycle?: string;
  billing_date?: string | null;
  due_date?: string | null;
  status: string;
  payment_method?: string;
  notes?: string | null;
  is_overdue?: boolean;
  created_at?: string | null;
}

export interface GlobalInvoicesResponse {
  invoices: GlobalInvoice[];
  total: number;
  page: number;
  per_page: number;
  pages: number;
}

export interface GlobalInvoicesParams {
  page?: number;
  per_page?: number;
  status?: string;
  institution_id?: string;
  search?: string;
  overdue_only?: boolean;
}

export interface PaymentGatewayConfig {
  id: string;
  provider: GatewayProvider;
  display_name: string;
  is_enabled: boolean;
  mode: GatewayMode;
  public_key_hint: string | null;
  has_secret_configured: boolean;
  webhook_url: string | null;
  payment_instructions?: string | null;
  supported_currencies: string[];
  updated_at?: string | null;
}

export interface UpdateGatewayInput {
  provider: GatewayProvider;
  display_name?: string;
  is_enabled?: boolean;
  mode?: GatewayMode;
  public_key_hint?: string | null;
  has_secret_configured?: boolean;
  webhook_url?: string | null;
  payment_instructions?: string | null;
  supported_currencies?: string[];
}

export interface PlanChangeRequest {
  id: string;
  institution_id: string;
  institution_name: string;
  requested_by: string | null;
  requester_name: string;
  reviewer_name?: string | null;
  current_plan: string;
  requested_plan: string;
  billing_cycle: string;
  notes: string;
  status: 'pending' | 'approved' | 'rejected' | string;
  review_note: string | null;
  decided_at: string | null;
  created_at: string | null;
}

export interface ApprovePlanRequestInput {
  review_note?: string;
  create_invoice?: boolean;
  invoice_amount?: number;
  billing_cycle?: BillingCycle | 'custom';
  invoice_status?: InvoiceStatus;
  due_date?: string;
  payment_method?: string;
}

export interface PlanChangeRequestsResponse {
  requests: PlanChangeRequest[];
  counts: { pending: number; approved: number; rejected: number };
}

export interface IndividualPlanRequest {
  id: string;
  user_id: string;
  user_name: string | null;
  user_email: string | null;
  current_plan: string;
  requested_plan: string;
  billing_cycle: string;
  reason?: string | null;
  amount_inr?: number | null;
  status: 'pending' | 'approved' | 'rejected' | string;
  admin_note: string | null;
  reviewed_by?: string | null;
  reviewer_name?: string | null;
  reviewed_at?: string | null;
  created_at: string | null;
}

export interface IndividualPlanRequestsResponse {
  total: number;
  page: number;
  per_page: number;
  pages: number;
  requests: IndividualPlanRequest[];
}

export interface InstitutionAIPolicy {
  id?: string;
  institution_id: string;
  monthly_token_quota: number | null;
  daily_token_quota: number | null;
  per_student_daily_quota: number | null;
  hard_stop: boolean;
  ai_enabled_global: boolean;
  ai_enabled_students: boolean;
  ai_enabled_instructors: boolean;
  features_enabled: Record<string, boolean>;
  updated_at?: string | null;
}

export interface InstitutionCustomLimits {
  students_limit?: number | null;
  instructors_limit?: number | null;
  subjects_limit?: number | null;
  ai_daily_calls?: number | null;
  ai_tokens_monthly?: number | null;
  storage_gb?: number | null;
  cpu_limit_per_run?: number | null;
  memory_mb_per_run?: number | null;
  disk_mb_per_run?: number | null;
  storage_gb_limit?: number | null;
  run_timeout_sec?: number | null;
  compile_timeout_sec?: number | null;
  max_concurrent_runs?: number | null;
  daily_exec_runs_limit?: number | null;
  pids_limit?: number | null;
  allow_custom_envs?: boolean | null;
}

export interface CampusItem extends Institution {
  user_count: number;
}

export interface CampusesResponse {
  parent_institution_id: string;
  parent_name: string;
  campuses: CampusItem[];
  count: number;
}

export interface BulkStatusPayload {
  institution_ids: string[];
  action: 'suspend' | 'activate';
  reason?: string;
}

export interface TrialExtendResponse {
  message: string;
  institution_id: string;
  subscription_status: string;
  trial_ends_at: string;
}

export interface InstitutionQueryParams {
  plan?: string;
  status?: string;
  onboarding_status?: string;
  institution_type?: string;
  search?: string;
}

export interface UserChangeRequest {
  id: string;
  user_id: string;
  requested_by: string;
  approved_by: string | null;
  from_role: string;
  from_institution_id: string | null;
  to_role: string;
  to_institution_id: string;
  reason: string;
  review_note: string | null;
  status: 'pending' | 'approved' | 'rejected';
  created_at: string;
  decided_at: string | null;
  user_name: string | null;
  user_email: string | null;
  requester_name: string | null;
  reviewer_name: string | null;
  from_institution_name: string | null;
  to_institution_name: string | null;
}

export interface PendingInstitution extends Institution {
  created_at?: string | null;
}

export type AdminCreateInstitutionDto = Omit<CreateInstitutionDto, 'plan'> & {
  plan?: 'free' | 'starter' | 'pro' | 'enterprise';
};

// Helper to surface Flask JSON error messages cleanly
export function getApiErrorMessage(err: unknown, fallback = 'Request failed.'): string {
  const e = err as { response?: { data?: { error?: string; message?: string } }; message?: string };
  return e?.response?.data?.error || e?.response?.data?.message || e?.message || fallback;
}

// ── Self-Contained Service ────────────────────────────────────────────────────

export const adminBillingService = {
  // ── Plan Catalog (/api/platform/billing/plans) ───────────────────────────
  async listPlans(scope?: PlanScope): Promise<PlanTier[]> {
    const { data } = await apiClient.get<{ plans: PlanTier[] }>('/platform/billing/plans', {
      params: scope ? { scope } : undefined,
    });
    return data.plans ?? [];
  },

  async createPlan(payload: PlanTierInput): Promise<{ message: string; plan: PlanTier }> {
    const { data } = await apiClient.post<{ message: string; plan: PlanTier }>('/platform/billing/plans', payload);
    return data;
  },

  async updatePlan(id: string, payload: Partial<PlanTierInput>): Promise<{ message: string; plan: PlanTier }> {
    const { data } = await apiClient.patch<{ message: string; plan: PlanTier }>(`/platform/billing/plans/${id}`, payload);
    return data;
  },

  async deletePlan(id: string): Promise<{ message: string }> {
    const { data } = await apiClient.delete<{ message: string }>(`/platform/billing/plans/${id}`);
    return data;
  },

  // ── Revenue Summary & Global Invoices (/api/platform/billing/*) ──────────
  async getSummary(): Promise<BillingSummary> {
    const { data } = await apiClient.get<BillingSummary>('/platform/billing/summary');
    return data;
  },

  async listGlobalInvoices(params?: GlobalInvoicesParams): Promise<GlobalInvoicesResponse> {
    const { data } = await apiClient.get<GlobalInvoicesResponse>('/platform/billing/invoices', { params });
    return data;
  },

  async updateInvoiceStatus(invoiceId: string, status: InvoiceStatus): Promise<{ message?: string }> {
    const { data } = await apiClient.patch<{ message?: string }>(`/platform/invoices/${invoiceId}`, { status });
    return data;
  },

  async extendTrial(iid: string, days = 14, reason?: string): Promise<TrialExtendResponse> {
    const { data } = await apiClient.post<TrialExtendResponse>(`/platform/billing/trials/${iid}/extend`, {
      days,
      reason: reason || undefined,
    });
    return data;
  },

  // ── Payment Gateways (/api/platform/billing/gateways) ────────────────────
  async listGateways(): Promise<PaymentGatewayConfig[]> {
    const { data } = await apiClient.get<{ gateways: PaymentGatewayConfig[] }>('/platform/billing/gateways');
    return data.gateways ?? [];
  },

  async updateGateway(payload: UpdateGatewayInput): Promise<{ message: string; gateway: PaymentGatewayConfig }> {
    const { data } = await apiClient.patch<{ message: string; gateway: PaymentGatewayConfig }>('/platform/billing/gateways', payload);
    return data;
  },

  // ── Institution Plan Upgrade Requests (/api/platform/billing/requests) ───
  async listPlanRequests(params?: { status?: string; institution_id?: string }): Promise<PlanChangeRequestsResponse> {
    const { data } = await apiClient.get<PlanChangeRequestsResponse>('/platform/billing/requests', { params });
    return data;
  },

  async approvePlanRequest(reqId: string, payload: ApprovePlanRequestInput): Promise<{ message: string; request: PlanChangeRequest; invoice?: GlobalInvoice | null }> {
    const { data } = await apiClient.post(`/platform/billing/requests/${reqId}/approve`, payload);
    return data;
  },

  async rejectPlanRequest(reqId: string, review_note = ''): Promise<{ message: string; request: PlanChangeRequest }> {
    const { data } = await apiClient.post(`/platform/billing/requests/${reqId}/reject`, { review_note });
    return data;
  },

  // ── Direct Individual Pro Requests (/api/admin/billing/individual-requests)
  async listIndividualRequests(params?: { status?: string; page?: number; per_page?: number }): Promise<IndividualPlanRequestsResponse> {
    const { data } = await apiClient.get<IndividualPlanRequestsResponse>('/admin/billing/individual-requests', { params });
    return data;
  },

  async approveIndividualRequest(reqId: string, payload: { admin_note?: string; amount_inr?: number | null }): Promise<{ request: IndividualPlanRequest }> {
    const { data } = await apiClient.post(`/admin/billing/individual-requests/${reqId}/approve`, payload);
    return data;
  },

  async rejectIndividualRequest(reqId: string, admin_note: string): Promise<{ request: IndividualPlanRequest }> {
    const { data } = await apiClient.post(`/admin/billing/individual-requests/${reqId}/reject`, { admin_note });
    return data;
  },

  // ── Institution AI Policy, Custom Limits & Multi-Campus ──────────────────
  async getInstitutionAIPolicy(iid: string): Promise<InstitutionAIPolicy> {
    const { data } = await apiClient.get<{ ai_policy: InstitutionAIPolicy }>(`/platform/institutions/${iid}/ai-policy`);
    return data.ai_policy;
  },

  async updateInstitutionAIPolicy(iid: string, payload: Partial<InstitutionAIPolicy>): Promise<{ message: string; ai_policy: InstitutionAIPolicy }> {
    const { data } = await apiClient.patch<{ message: string; ai_policy: InstitutionAIPolicy }>(`/platform/institutions/${iid}/ai-policy`, payload);
    return data;
  },

  async updateInstitutionCustomLimits(
    iid: string,
    payload: { custom_limits?: InstitutionCustomLimits; parent_institution_id?: string | null },
  ): Promise<{ message: string; institution_id: string; parent_institution_id: string | null; custom_limits: InstitutionCustomLimits }> {
    const { data } = await apiClient.patch(`/platform/institutions/${iid}/custom-limits`, payload);
    return data;
  },

  async listInstitutionCampuses(iid: string): Promise<CampusesResponse> {
    const { data } = await apiClient.get<CampusesResponse>(`/platform/institutions/${iid}/campuses`);
    return data;
  },

  async bulkInstitutionStatus(payload: BulkStatusPayload): Promise<{ message: string; updated_ids?: string[] }> {
    const { data } = await apiClient.post('/platform/institutions/bulk-status', payload);
    return data;
  },

  // ── Institutions CRUD (/api/admin/institutions) ──────────────────────────
  async listInstitutions(params?: InstitutionQueryParams): Promise<Institution[]> {
    const { data } = await apiClient.get<{ institutions: Institution[] }>('/admin/institutions', { params });
    return data.institutions ?? [];
  },

  async createInstitution(dto: AdminCreateInstitutionDto): Promise<{
    institution: Institution;
    admin_user: { id: string; email: string; full_name: string };
    temp_password: string;
  }> {
    const { data } = await apiClient.post('/admin/institutions', dto);
    return data;
  },

  async suspendInstitution(id: string, reason: string): Promise<void> {
    await apiClient.post(`/admin/institutions/${id}/suspend`, { reason });
  },

  async activateInstitution(id: string): Promise<void> {
    await apiClient.post(`/admin/institutions/${id}/activate`);
  },

  // ── Governance User Changes & Pending Onboarding ─────────────────────────
  async listUserChangeRequests(status = 'pending'): Promise<{ requests: UserChangeRequest[] }> {
    const { data } = await apiClient.get('/admin/user-change-requests', { params: { status } });
    return data;
  },

  async createUserChangeRequest(payload: { user_id: string; to_role: string; to_institution_id: string; reason: string }) {
    const { data } = await apiClient.post('/admin/user-change-requests', payload);
    return data;
  },

  async approveUserChangeRequest(id: string, review_note = ''): Promise<{ message?: string }> {
    const { data } = await apiClient.post(`/admin/user-change-requests/${id}/approve`, { review_note });
    return data;
  },

  async rejectUserChangeRequest(id: string, review_note = ''): Promise<{ message?: string }> {
    const { data } = await apiClient.post(`/admin/user-change-requests/${id}/reject`, { review_note });
    return data;
  },

  async listPendingInstitutions(): Promise<{ pending: PendingInstitution[]; count: number }> {
    const { data } = await apiClient.get('/platform/institutions/pending');
    return data;
  },
};
