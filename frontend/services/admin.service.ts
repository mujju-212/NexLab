import { apiClient } from './api-client';
import type { PlatformContentBlock } from '@/types/platform-content';

// ── Types ──────────────────────────────────────────────────────────────────────

export interface Institution {
  id: string;
  name: string;
  code: string;
  email_domain: string | null;
  logo_url: string | null;
  plan: 'free' | 'starter' | 'pro' | 'enterprise';
  is_active: boolean;
  contact_email: string;
  address: string | null;
  phone?: string | null;
  website?: string | null;
  institution_type?: string | null;
  onboarded_at: string;
  onboarding_status: 'pending' | 'active' | 'suspended';
  plan_updated_at: string | null;
  billing_email: string | null;
  billing_notes: string | null;
  groq_limit_override: number | null;
  checklist: {
    has_users: boolean;
    has_experiments: boolean;
    has_environment: boolean;
  };
}

export interface CreateInstitutionDto {
  name: string;
  code: string;
  contact_email: string;
  email_domain?: string;
  address?: string;
  plan?: 'free' | 'pro' | 'enterprise';
  admin_name?: string;
}

export interface PlatformDashboard {
  institutions: { total: number; active: number; inactive?: number };
  users: { total: number; by_role?: Record<string, number> };
  live_sessions: { active: number; scheduled_today?: number };
  pending_approvals?: { environments: number; user_change_requests: number; plan_requests?: number; total: number };
  sessions_trend?: { date: string; day: string; count: number }[];
  recent_institutions?: {
    id: string;
    name: string;
    code: string;
    plan: string;
    is_active: boolean;
    created_at: string | null;
  }[];
}

export interface PlatformAnalytics {
  period_days: number;
  total_users: number;
  new_users: number;
  total_sessions: number;
  sessions_in_period: number;
  active_institutions: number;
}

export interface AuditLogEntry {
  id: string;
  actor_id: string;
  actor_name: string;
  actor_email?: string | null;
  actor_role?: string | null;
  action: string;
  module?: string | null;
  target_type: string | null;
  target_id: string | null;
  detail: string | null;
  ip_address?: string | null;
  severity?: string | null;
  created_at: string | null;
}

// ── Admin Service ──────────────────────────────────────────────────────────────


export interface AdminSupportTicketReply {
  id: string;
  ticket_id: string;
  sender_id: string;
  sender_role: string;
  sender_name: string;
  body: string;
  is_internal: boolean;
  created_at: string | null;
  formatted_date: string;
}

export interface AdminSupportTicket {
  id: string;
  ticket_number: string;
  institution_id: string;
  institution_name: string;
  institution_code: string;
  user_id: string;
  requester_name: string;
  requester_email: string;
  assigned_to_user_id?: string | null;
  subject: string;
  category: string;
  priority: 'low' | 'medium' | 'high' | 'urgent';
  message: string;
  status: 'open' | 'in_progress' | 'resolved' | 'closed';
  resolution_note?: string | null;
  resolved_at?: string | null;
  created_at: string | null;
  updated_at?: string | null;
  formatted_date: string;
  reply_count?: number;
  replies?: AdminSupportTicketReply[];
}

export interface AdminSupportCounts {
  total: number;
  open: number;
  in_progress: number;
  resolved: number;
  closed: number;
  urgent_open: number;
}

export interface HostTelemetry {
  host?: {
    cpu_percent?: number;
    cpu_count?: number;
    memory_used_mb?: number;
    memory_total_mb?: number;
    memory_percent?: number;
    disk_used_gb?: number;
    disk_total_gb?: number;
    disk_percent?: number;
    load_avg?: number[];
    uptime_seconds?: number;
    [key: string]: unknown;
  };
  execution_pool?: {
    active_runs?: number;
    max_concurrent?: number;
    queued_runs?: number;
    per_institution_active?: Record<string, number>;
    [key: string]: unknown;
  };
  cpu_percent?: number;
  cpu_count?: number;
  memory_used_mb?: number;
  memory_total_mb?: number;
  memory_percent?: number;
  disk_used_gb?: number;
  disk_total_gb?: number;
  disk_percent?: number;
  load_avg?: number[];
  admission?: {
    active_runs?: number;
    max_concurrent?: number;
    queued_runs?: number;
    per_institution_active?: Record<string, number>;
    [key: string]: unknown;
  };
  timestamp?: string;
  [key: string]: unknown;
}

export interface EnvironmentProfile {
  id: string;
  name: string;
  display_name: string;
  docker_image: string;
  institution_id: string | null;
  institution_name?: string | null;
  requester_name?: string | null;
  reviewer_name?: string | null;
  review_note?: string | null;
  decided_at?: string | null;
  is_platform_default: boolean;
  pip_packages?: string[];
  apt_packages?: string[];
  build_status: string;
  cpu_limit?: number | null;
  memory_mb?: number | null;
  disk_mb?: number | null;
  timeout_sec?: number | null;
  run_timeout_sec?: number | null;
  compile_timeout_sec?: number | null;
  pids_limit?: number | null;
  created_at?: string | null;
}

export interface EnvironmentResourcesPayload {
  cpu_limit?: number | null;
  memory_mb?: number | null;
  disk_mb?: number | null;
  timeout_sec?: number | null;
  compile_timeout_sec?: number | null;
  pids_limit?: number | null;
}

export const adminService = {

  // ── Institution CRUD ─────────────────────────────────────────────────────────

  // GET /api/admin/institutions
  async listInstitutions(): Promise<Institution[]> {
    const { data } = await apiClient.get<{ institutions: Institution[] }>('/admin/institutions');
    return data.institutions;
  },

  // POST /api/admin/institutions
  // Creates institution + institution_admin user automatically
  async createInstitution(dto: CreateInstitutionDto): Promise<{
    institution: Institution;
    admin_user: { id: string; email: string; full_name: string };
    temp_password: string;
  }> {
    const { data } = await apiClient.post('/admin/institutions', dto);
    return data;
  },

  // GET /api/admin/institutions/<id>
  async getInstitution(id: string): Promise<{ institution: Institution; stats: Record<string, number> }> {
    const { data } = await apiClient.get(`/admin/institutions/${id}`);
    return data;
  },

  // PATCH /api/admin/institutions/<id>
  async updateInstitution(id: string, payload: Partial<Pick<Institution, 'name' | 'contact_email' | 'email_domain' | 'address' | 'phone' | 'website'>>): Promise<Institution> {
    const { data } = await apiClient.patch<{ institution: Institution }>(`/admin/institutions/${id}`, payload);
    return data.institution;
  },

  // POST /api/admin/institutions/<id>/suspend
  async suspendInstitution(id: string, reason?: string): Promise<void> {
    await apiClient.post(`/admin/institutions/${id}/suspend`, { reason });
  },

  // POST /api/admin/institutions/<id>/activate
  async activateInstitution(id: string): Promise<void> {
    await apiClient.post(`/admin/institutions/${id}/activate`);
  },

  // POST /api/admin/institutions/<id>/reset-admin-password
  async resetAdminPassword(id: string): Promise<{ email: string; temp_password: string; must_change_password: boolean }> {
    const { data } = await apiClient.post(`/admin/institutions/${id}/reset-admin-password`, {});
    return data;
  },

  // ── Platform Dashboard ───────────────────────────────────────────────────────

  // GET /api/admin/dashboard
  async getDashboard(): Promise<PlatformDashboard> {
    const { data } = await apiClient.get<PlatformDashboard>('/admin/dashboard');
    return data;
  },

  // GET /api/admin/health
  async getHealth(): Promise<{ health: Record<string, string> }> {
    const { data } = await apiClient.get('/admin/health');
    return data;
  },

  // GET /api/admin/stats/snapshot
  async getStatsSnapshot() {
    const { data } = await apiClient.get('/admin/stats/snapshot');
    return data;
  },

  // ── Platform Analytics (platform blueprint) ──────────────────────────────────

  // GET /api/platform/analytics/overview
  async getAnalyticsOverview(days = 30): Promise<PlatformAnalytics> {
    const { data } = await apiClient.get<PlatformAnalytics>('/platform/analytics/overview', { params: { days } });
    return data;
  },

  // GET /api/platform/analytics/groq-trend
  async getGroqTrend(days = 7) {
    const { data } = await apiClient.get<{ days: number; trend: { date: string; total: number }[] }>('/platform/analytics/groq-trend', { params: { days } });
    return data.trend;
  },

  // GET /api/platform/analytics/sessions-trend
  async getSessionsTrend(days = 14) {
    const { data } = await apiClient.get<{ trend: { date: string; sessions: number }[] }>('/platform/analytics/sessions-trend', { params: { days } });
    return data.trend;
  },

  // GET /api/platform/analytics/cross-institution
  async getCrossInstitutionAnalytics() {
    const { data } = await apiClient.get<{ institutions: { id: string; name: string; plan: string; users: number; sessions: number; sessions_per_user: number }[] }>('/platform/analytics/cross-institution');
    return data.institutions;
  },

  // ── Onboarding ───────────────────────────────────────────────────────────────

  // GET /api/platform/institutions/pending
  async getPendingInstitutions() {
    const { data } = await apiClient.get('/platform/institutions/pending');
    return data;
  },

  async getPendingEnvironments(status: 'pending' | 'approved' | 'rejected' | 'all' = 'pending') {
    const { data } = await apiClient.get('/admin/environments/pending', { params: { status } });
    return data as {
      pending: Array<{
        id: string; name: string; display_name: string; docker_image: string;
        institution_id: string | null; institution_name?: string; requester_name?: string;
        reviewer_name?: string | null; review_note?: string; decided_at?: string | null;
        is_platform_default: boolean; pip_packages: string[]; apt_packages: string[];
        build_status: string; created_at: string | null;
      }>;
      environments?: Array<{
        id: string; name: string; display_name: string; docker_image: string;
        institution_id: string | null; institution_name?: string; requester_name?: string;
        reviewer_name?: string | null; review_note?: string; decided_at?: string | null;
        is_platform_default: boolean; pip_packages: string[]; apt_packages: string[];
        build_status: string; created_at: string | null;
      }>;
      counts?: { pending: number; approved: number; rejected: number };
    };
  },
  async approveEnvironment(id: string, review_note = '') {
    const { data } = await apiClient.post(`/admin/environments/${id}/approve`, { review_note });
    return data;
  },
  async rejectEnvironment(id: string, review_note = '') {
    const { data } = await apiClient.post(`/admin/environments/${id}/reject`, { review_note });
    return data;
  },
  async getHostTelemetry(): Promise<HostTelemetry> {
    const { data } = await apiClient.get<HostTelemetry>('/admin/telemetry/host');
    return data;
  },
  async listAllEnvironments(): Promise<{ environments: EnvironmentProfile[] }> {
    const { data } = await apiClient.get<{ environments: EnvironmentProfile[] }>('/admin/environments');
    return data;
  },
  async updateEnvironmentResources(envId: string, payload: EnvironmentResourcesPayload): Promise<{ message?: string; environment?: EnvironmentProfile }> {
    const { data } = await apiClient.patch<{ message?: string; environment?: EnvironmentProfile }>(`/admin/environments/${envId}/resources`, payload);
    return data;
  },
  async getAnnouncementPreview(): Promise<{ recipient_count: number }> {
    const { data } = await apiClient.get('/admin/announcements/preview');
    return data;
  },
  async sendPlatformAnnouncement(payload: { title: string; message: string; expected_recipients: number }) {
    const { data } = await apiClient.post('/admin/announcements', payload);
    return data;
  },
  async getPlatformAnnouncements(): Promise<{ announcements: Array<{ id: string; title: string; message: string; sent_to: number; actor_id: string | null; created_at: string | null }> }> {
    const { data } = await apiClient.get('/admin/announcements');
    return data;
  },
  async getUserChangeRequests(status = 'pending') {
    const { data } = await apiClient.get('/admin/user-change-requests', { params: { status } });
    return data;
  },
  async createUserChangeRequest(payload: { user_id: string; to_role: string; to_institution_id: string; reason: string }) {
    const { data } = await apiClient.post('/admin/user-change-requests', payload);
    return data;
  },
  async approveUserChangeRequest(id: string, review_note = '') {
    const { data } = await apiClient.post(`/admin/user-change-requests/${id}/approve`, { review_note });
    return data;
  },
  async rejectUserChangeRequest(id: string, review_note = '') {
    const { data } = await apiClient.post(`/admin/user-change-requests/${id}/reject`, { review_note });
    return data;
  },

  // GET /api/platform/institutions/<iid>/onboarding
  async getOnboardingChecklist(iid: string) {
    const { data } = await apiClient.get(`/platform/institutions/${iid}/onboarding`);
    return data;
  },
  async completeOnboarding(iid: string) {
    const { data } = await apiClient.post(`/platform/institutions/${iid}/onboarding/complete`);
    return data;
  },
  async resetOnboarding(iid: string) {
    const { data } = await apiClient.post(`/platform/institutions/${iid}/onboarding/reset`);
    return data;
  },

  // ── Platform Config & Feature Flags ─────────────────────────────────────────

  // GET /api/platform/config
  async getPlatformConfig(): Promise<{ config: Record<string, string> }> {
    const { data } = await apiClient.get('/platform/config');
    return data;
  },

  // PATCH /api/platform/config
  async updatePlatformConfig(updates: Record<string, string>): Promise<void> {
    await apiClient.patch('/platform/config', updates);
  },

  async setMaintenance(enabled: boolean, message: string): Promise<{ maintenance_mode: boolean; message: string }> {
    const { data } = await apiClient.post('/platform/config/maintenance', { enabled, message });
    return data;
  },

  // GET /api/platform/config/features
  async getFeatureFlags(): Promise<{ features: Record<string, boolean> }> {
    const { data } = await apiClient.get('/platform/config/features');
    return data;
  },

  // PATCH /api/platform/config/features/<flag>
  async toggleFeatureFlag(flag: string, enabled: boolean): Promise<void> {
    await apiClient.patch(`/platform/config/features/${flag}`, { enabled });
  },

  // ── Groq Usage ───────────────────────────────────────────────────────────────

  // GET /api/admin/groq-usage
  async getGroqUsage() {
    const { data } = await apiClient.get<{
      date: string;
      usage: Array<{
        institution_id: string | null;
        institution_name?: string;
        plan?: string;
        count: number;
        tokens?: number;
        cost_usd?: number;
      }>;
    }>('/admin/groq-usage');
    return data;
  },

  // GET /api/platform/analytics/ai-usage/cross-institution
  async getAiUsageCrossInstitution(days = 30): Promise<{
    days: number;
    institutions: Array<{
      institution_id: string;
      name: string;
      plan: string;
      calls: number;
      tokens: number;
      cost_usd: number;
      failed_calls?: number;
      failure_rate_pct?: number;
      avg_latency_ms?: number;
      monthly_token_quota?: number;
      groq_daily_limit?: number;
      utilization_pct?: number;
      by_feature: Record<string, number>;
    }>;
    platform_unscoped?: {
      calls: number;
      tokens: number;
      cost_usd: number;
      failed_calls: number;
      failure_rate_pct: number;
      avg_latency_ms: number;
      by_feature: Record<string, number>;
    };
  }> {
    const { data } = await apiClient.get('/platform/analytics/ai-usage/cross-institution', { params: { days } });
    return data;
  },

  // PATCH /api/platform/institutions/<iid>/billing/groq-limit
  async updateGroqLimit(iid: string, limit: number | null): Promise<void> {
    await apiClient.patch(`/platform/institutions/${iid}/billing/groq-limit`, { limit });
  },

  // GET /api/platform/institutions/<iid>/billing
  async getBilling(iid: string) {
    const { data } = await apiClient.get(`/platform/institutions/${iid}/billing`);
    return data;
  },
  async updateBillingPlan(
    iid: string,
    payload: {
      plan: 'free' | 'starter' | 'pro' | 'enterprise';
      billing_email?: string;
      billing_notes?: string;
      billing_cycle?: 'monthly' | 'yearly';
      auto_renewal?: boolean;
      next_billing_date?: string;
    },
  ) {
    const { data } = await apiClient.patch(`/platform/institutions/${iid}/billing/plan`, payload);
    return data;
  },

  async getPlanChangeRequests(params?: { status?: string; institution_id?: string }) {
    const { data } = await apiClient.get('/platform/billing/requests', { params });
    return data as {
      requests: Array<{
        id: string;
        institution_id: string;
        institution_name: string;
        requested_by: string | null;
        requester_name: string;
        current_plan: string;
        requested_plan: string;
        billing_cycle: string;
        notes: string;
        status: string;
        review_note: string;
        decided_at: string | null;
        created_at: string | null;
      }>;
      counts: { pending: number; approved: number; rejected: number };
    };
  },

  async approvePlanChangeRequest(
    reqId: string,
    payload?: { review_note?: string; create_invoice?: boolean; amount?: number; invoice_status?: 'paid' | 'pending' | 'failed'; payment_method?: string },
  ) {
    const { data } = await apiClient.post(`/platform/billing/requests/${reqId}/approve`, payload || {});
    return data;
  },

  async rejectPlanChangeRequest(reqId: string, review_note = '') {
    const { data } = await apiClient.post(`/platform/billing/requests/${reqId}/reject`, { review_note });
    return data;
  },

  async getInstitutionInvoices(iid: string) {
    const { data } = await apiClient.get(`/platform/institutions/${iid}/invoices`);
    return data as {
      invoices: Array<{
        id: string;
        invoice_number: string;
        amount: number;
        amount_formatted: string;
        currency: string;
        plan: string;
        billing_cycle: string;
        date: string;
        due_date_formatted: string | null;
        status: string;
        payment_method: string;
        notes: string;
      }>;
      summary: { total_count: number; paid_total: number; pending_total: number };
    };
  },

  async createInstitutionInvoice(
    iid: string,
    payload: { amount: number; plan?: string; billing_cycle?: string; status?: string; payment_method?: string; due_date?: string; notes?: string },
  ) {
    const { data } = await apiClient.post(`/platform/institutions/${iid}/invoices`, payload);
    return data;
  },

  async updatePlatformInvoice(
    invoiceId: string,
    payload: { status?: 'paid' | 'pending' | 'failed' | 'void'; payment_method?: string; notes?: string; amount?: number },
  ) {
    const { data } = await apiClient.patch(`/platform/invoices/${invoiceId}`, payload);
    return data;
  },
  async setInstitutionGroqLimit(iid: string, limit: number | null) {
    const { data } = await apiClient.patch(`/platform/institutions/${iid}/billing/groq-limit`, { limit });
    return data;
  },

  // PATCH /api/platform/institutions/<iid>/billing/plan
  async updatePlan(iid: string, plan: string, billingEmail?: string): Promise<void> {
    await apiClient.patch(`/platform/institutions/${iid}/billing/plan`, { plan, billing_email: billingEmail });
  },

  // ── User Search ───────────────────────────────────────────────────────────────

  // GET /api/admin/users/search?q=&role=&institution_id=
  async searchUsers(params: { q?: string; role?: string; institution_id?: string }) {
    const { data } = await apiClient.get('/admin/users/search', { params });
    return data;
  },


  // ── Audit Logs ────────────────────────────────────────────────────────────────


  // GET /api/platform/audit-logs
  async getAuditLogs(params?: { institution_id?: string; actor_id?: string; action?: string; severity?: string; days?: number; page?: number }) {
    const { data } = await apiClient.get<{ total: number; page: number; pages: number; logs: AuditLogEntry[] }>('/platform/audit-logs', { params });
    return data;
  },

  // GET /api/platform/audit-logs/summary — action frequency, last `days`
  async getAuditLogSummary(days = 30): Promise<{ summary: Record<string, number> }> {
    const { data } = await apiClient.get('/platform/audit-logs/summary', { params: { days } });
    return data;
  },

  async listSupportTickets(params?: { status?: string; priority?: string; category?: string; q?: string }): Promise<{ tickets: AdminSupportTicket[]; counts: AdminSupportCounts }> {
    const { data } = await apiClient.get('/admin/support/tickets', { params });
    return data;
  },

  async getSupportTicket(ticketId: string): Promise<{ ticket: AdminSupportTicket }> {
    const { data } = await apiClient.get(`/admin/support/tickets/${ticketId}`);
    return data;
  },

  async replySupportTicket(ticketId: string, body: string, is_internal = false): Promise<{ message: string; reply: AdminSupportTicketReply; ticket: AdminSupportTicket }> {
    const { data } = await apiClient.post(`/admin/support/tickets/${ticketId}/replies`, { body, is_internal });
    return data;
  },

  async updateSupportTicket(ticketId: string, payload: { status?: string; priority?: string; resolution_note?: string }): Promise<{ message: string; ticket: AdminSupportTicket }> {
    const { data } = await apiClient.patch(`/admin/support/tickets/${ticketId}`, payload);
    return data;
  },

};


// ═══ Platform Admin — User Management + User-360 (Phase 1) ═══════════════════

export interface AdminDirectoryUser {
  id: string;
  full_name: string;
  email: string;
  role: string;
  institution_id: string | null;
  institution_name: string | null;
  account_type: 'institution' | 'direct';
  status: 'active' | 'suspended' | 'pending_deletion' | string;
  is_active: boolean;
  must_change_password: boolean;
  created_at: string | null;
  last_login: string | null;
}

export interface AdminUser360 {
  user: AdminDirectoryUser & {
    suspension_reason?: string | null;
    suspended_until?: string | null;
    institution_name?: string | null;
  };
  stats: {
    course_solves: number;
    practice_submissions: number;
    practice_accepted: number;
    total_xp: number;
    level: number | null;
    level_name: string | null;
    grades: number;
    exam_attempts: number;
  };
}

export interface AdminUserProgress {
  xp: { total_xp: number; level: number; level_name: string; streak_days: number; problems_solved: number } | null;
  rating: { rating: number | null; global_rank: number | null; easy_solved?: number; medium_solved?: number; hard_solved?: number } | null;
  topic_strength: { topic: string; strength: number; total_solved: number; total_attempted: number }[];
  courses: { courses: { id: string; title: string; completion_pct: number; xp_earned: number; cert_eligible: boolean }[]; enrolled_courses: number; completed_courses: number };
  activity_summary: { total_submissions?: number; current_streak?: number; longest_streak?: number } | null;
  heatmap: { date: string; count: number; level: number }[];
}

export interface AdminUserGrades {
  grades: { id: string; final_grade: number | null; source_kind?: string; source_title?: string | null; graded_at?: string | null }[];
  exam_attempts: { id: string; exam_id: string; status: string; score: number | null; submitted_at: string | null }[];
  certificates: { course_id: string; certificate_id?: string; course_title?: string }[];
}

export interface AdminUserAttempts {
  lab_attempts: { total: number; items: { id: string; experiment_title: string | null; compile_status: string | null; execution_time_ms: number | null; created_at: string | null }[] };
  practice_submissions: { total: number; items: { id: string; problem_title: string | null; language: string; status: string; passed: number | null; total_cases: number | null; xp_earned: number | null; submitted_at: string | null }[] };
}

export interface AdminUserActivity {
  by_user: { id: string; action: string; severity: string; detail: string | null; created_at: string }[];
  about_user: { id: string; action: string; severity: string; detail: string | null; created_at: string }[];
}

export const adminUsersService = {
  async createUser(dto: { email: string; full_name: string; role: string; institution_id?: string }): Promise<{ user: AdminDirectoryUser; temp_password: string; must_change_password: boolean }> {
    const { data } = await apiClient.post('/admin/users', dto);
    return data;
  },

  async listUsers(params: { q?: string; role?: string; institution_id?: string; status?: string; sort?: string; page?: number; per_page?: number }): Promise<{ total: number; page: number; pages: number; users: AdminDirectoryUser[] }> {
    const { data } = await apiClient.get('/admin/users', { params });
    return data;
  },

  async getUser360(userId: string): Promise<AdminUser360> {
    const { data } = await apiClient.get(`/admin/users/${userId}`);
    return data;
  },

  async getUserProgress(userId: string): Promise<AdminUserProgress> {
    const { data } = await apiClient.get(`/admin/users/${userId}/progress`);
    return data;
  },

  async getUserGrades(userId: string): Promise<AdminUserGrades> {
    const { data } = await apiClient.get(`/admin/users/${userId}/grades`);
    return data;
  },

  async getUserAttempts(userId: string, page = 1): Promise<AdminUserAttempts> {
    const { data } = await apiClient.get(`/admin/users/${userId}/attempts`, { params: { page } });
    return data;
  },

  async getUserActivity(userId: string): Promise<AdminUserActivity> {
    const { data } = await apiClient.get(`/admin/users/${userId}/activity`);
    return data;
  },

  async renameUser(userId: string, fullName: string): Promise<{ user: AdminDirectoryUser }> {
    const { data } = await apiClient.patch(`/admin/users/${userId}`, { full_name: fullName });
    return data;
  },

  async suspendUser(userId: string, reason: string, until?: string): Promise<{ user: AdminDirectoryUser }> {
    const { data } = await apiClient.post(`/admin/users/${userId}/suspend`, { reason, until });
    return data;
  },

  async activateUser(userId: string): Promise<{ user: AdminDirectoryUser }> {
    const { data } = await apiClient.post(`/admin/users/${userId}/activate`, {});
    return data;
  },

  async resetUserPassword(userId: string): Promise<{ temp_password: string; must_change_password: boolean }> {
    const { data } = await apiClient.post(`/admin/users/${userId}/reset-password`, {});
    return data;
  },

  async forceLogoutUser(userId: string): Promise<{ forced: boolean }> {
    const { data } = await apiClient.post(`/admin/users/${userId}/force-logout`, {});
    return data;
  },
};


// ═══ Platform Admin — Institution Drill-down (Phase 2) ═══════════════════════

export interface TenantAnalytics {
  institution: { id: string; name: string; plan: string };
  window_days: number;
  people: { total_users: number; role_counts: Record<string, number>; active_users_30d: number; suspended_users: number };
  sessions: { total: number; live: number; trend: { date: string; count: number }[] };
  ai: { calls_in_window: number; trend: { date: string; count: number }[] };
  executions: { runs_in_window: number; trend: { date: string; count: number }[] };
  learning: { practice_solves_in_window: number; solves_trend: { date: string; count: number }[]; course_solves_total: number };
}

export const adminTenantService = {
  async getInstitutionUsers(iid: string, params: { q?: string; role?: string; status?: string; page?: number; per_page?: number }): Promise<{ institution: { id: string; name: string }; total: number; page: number; pages: number; users: AdminDirectoryUser[] }> {
    const { data } = await apiClient.get(`/admin/institutions/${iid}/users`, { params });
    return data;
  },

  async getInstitutionAnalytics(iid: string, days = 30): Promise<TenantAnalytics> {
    const { data } = await apiClient.get(`/admin/institutions/${iid}/analytics`, { params: { days } });
    return data;
  },
};


// ═══ Platform Admin — Content + Growth Analytics (Phase 3) ══════════════════

export interface AdminPlatformCourse {
  id: string; slug: string; title: string; description: string | null;
  difficulty: string; language: string; tags: string[];
  is_published: boolean; order_index: number;
  exercise_count: number; solves_count: number; created_at: string | null;
}

export interface AdminPlatformExercise {
  id: string; course_id: string; order_index: number; title: string;
  description: string | null; exercise_type: string; difficulty: string;
  xp_reward: number; tags: string[]; solves_count: number; is_published: boolean;
  test_case_count: number; test_cases: { input: string; expected: string; hidden?: boolean }[];
  mcq_options: string[] | null; mcq_answer: string | null; mcq_explanation: string | null;
  starter_code: Record<string, string> | null; allowed_languages: string[] | null;
  simulation_path: string | null; hint_text: string | null;
  content_blocks: PlatformContentBlock[];
}

export interface AdminProblemBankRow {
  id: string; slug: string; lc_id: string | null; title: string;
  difficulty: string; nexlab_topic: string; is_active: boolean; acceptance: number | null;
}

export interface AdminProblemDetail extends AdminProblemBankRow {
  description: string;
  topics: string[];
  constraints: string[];
  hints: string[];
  examples: { input?: string; output?: string; explanation?: string }[];
  starter_code: Record<string, string>;
  test_cases: { id: string; input_data: string; expected: string; is_sample: boolean }[];
}

export interface AdminFunnelStage { key: string; label: string; count: number; pct: number; }
export interface AdminCohort { cohort: string; size: number; cells: { week: number; count: number; pct: number | null }[]; }

export const adminContentService = {
  async listCourses(): Promise<{ courses: AdminPlatformCourse[] }> {
    const { data } = await apiClient.get('/admin/content/courses');
    return data;
  },
  async createCourse(dto: { title: string; slug: string; description?: string; difficulty?: string; language?: string; is_published?: boolean }): Promise<{ course: AdminPlatformCourse }> {
    const { data } = await apiClient.post('/admin/content/courses', dto);
    return data;
  },
  async updateCourse(id: string, patch: Record<string, unknown>): Promise<{ course: AdminPlatformCourse }> {
    const { data } = await apiClient.patch(`/admin/content/courses/${id}`, patch);
    return data;
  },
  async deleteCourse(id: string): Promise<void> {
    await apiClient.delete(`/admin/content/courses/${id}`);
  },
  async listExercises(courseId: string): Promise<{ exercises: AdminPlatformExercise[] }> {
    const { data } = await apiClient.get(`/admin/content/courses/${courseId}/exercises`);
    return data;
  },
  async listSimulationAssets(): Promise<{ assets: { path: string; name: string }[] }> {
    const { data } = await apiClient.get('/admin/content/simulation-assets');
    return data;
  },
  async getSimulationAssetSource(path: string): Promise<{ path: string; html: string }> {
    const { data } = await apiClient.get('/admin/content/simulation-assets/source', { params: { path } });
    return data;
  },
  async createExercise(courseId: string, dto: Record<string, unknown>): Promise<{ exercise: AdminPlatformExercise }> {
    const { data } = await apiClient.post(`/admin/content/courses/${courseId}/exercises`, dto);
    return data;
  },
  async updateExercise(id: string, patch: Record<string, unknown>): Promise<{ exercise: AdminPlatformExercise }> {
    const { data } = await apiClient.patch(`/admin/content/exercises/${id}`, patch);
    return data;
  },
  async deleteExercise(id: string): Promise<void> {
    await apiClient.delete(`/admin/content/exercises/${id}`);
  },
  async listProblems(filter: string, page = 1): Promise<{ filter: string; total: number; page: number; pages: number; summary: { no_test_cases: number; disabled: number; total: number }; problems: AdminProblemBankRow[] }> {
    const { data } = await apiClient.get('/admin/content/problems', { params: { filter, page, per_page: 25 } });
    return data;
  },
  async getProblem(id: string): Promise<{ problem: AdminProblemDetail }> {
    const { data } = await apiClient.get(`/admin/content/problems/${id}`);
    return data;
  },
  async createProblem(dto: Record<string, unknown>): Promise<{ problem: AdminProblemDetail }> {
    const { data } = await apiClient.post('/admin/content/problems', dto);
    return data;
  },
  async updateProblem(id: string, patch: Record<string, unknown>): Promise<{ problem: AdminProblemDetail }> {
    const { data } = await apiClient.patch(`/admin/content/problems/${id}`, patch);
    return data;
  },
  async toggleProblem(id: string, isActive: boolean): Promise<void> {
    await apiClient.patch(`/admin/content/problems/${id}`, { is_active: isActive });
  },
};

export const adminGrowthService = {
  async getFunnel(days = 60): Promise<{ window_days: number; stages: AdminFunnelStage[] }> {
    const { data } = await apiClient.get('/admin/analytics/funnel', { params: { days } });
    return data;
  },
  async getCohorts(weeks = 8): Promise<{ weeks: number; cohorts: AdminCohort[] }> {
    const { data } = await apiClient.get('/admin/analytics/cohorts', { params: { weeks } });
    return data;
  },
  async getPlatformUsers(days = 30): Promise<{
    total: number; active: number; signups_in_window: number;
    growth: { date: string; count: number }[]; dau: { date: string; count: number }[];
    xp_distribution: Record<string, number>;
    top_learners: { id: string; name: string; xp: number }[];
  }> {
    const { data } = await apiClient.get('/admin/analytics/platform-users', { params: { days } });
    return data;
  },
  exportUrl(report: 'users' | 'activity'): string {
    return `/api/admin/analytics/export?report=${report}`;
  },
};


// ═══ Platform Admin — Governance (Phase 4) ══════════════════════════════════

export interface ImpersonationInfo {
  active: boolean; session_id: string; impersonator_id: string;
  impersonator_name?: string; reason?: string; read_only: boolean;
}

export interface ImpersonationSessionRow {
  id: string; admin_name?: string; target_name?: string; target_email?: string;
  reason: string; started_at: string; ended_at: string | null; revoked: boolean; active: boolean;
}

export interface ExportJobRow {
  id: string; user_id: string; kind: string; status: string;
  created_at: string; expires_at: string;
}

export interface JobsMonitor {
  scheduler_running: boolean;
  jobs: { id: string; trigger: string; next_run: string | null }[];
  metric_snapshots: { metric: string; last_day: string | null; last_computed: string | null }[];
}

export const adminGovernanceService = {
  async impersonate(userId: string, reason: string): Promise<{ token: string; session_id: string; expires_in_minutes: number; read_only: boolean }> {
    const { data } = await apiClient.post(`/admin/users/${userId}/impersonate`, { reason });
    return data;
  },

  async endImpersonation(sessionId?: string): Promise<void> {
    await apiClient.post('/admin/impersonation/end', sessionId ? { session_id: sessionId } : {});
  },

  async getImpersonationHistory(): Promise<{ sessions: ImpersonationSessionRow[] }> {
    const { data } = await apiClient.get('/admin/impersonation/history');
    return data;
  },

  async createExport(userId: string, kind: 'gdpr' = 'gdpr'): Promise<{ job: ExportJobRow }> {
    const { data } = await apiClient.post(`/admin/users/${userId}/export`, { kind });
    return data;
  },

  async listExports(): Promise<{ jobs: ExportJobRow[] }> {
    const { data } = await apiClient.get('/admin/exports');
    return data;
  },

  async downloadExport(jobId: string): Promise<Blob> {
    const { data } = await apiClient.get(`/admin/exports/${jobId}`, { responseType: 'blob' });
    return data as Blob;
  },

  async downloadAuditCsv(days = 30): Promise<Blob> {
    const { data } = await apiClient.get('/admin/governance/audit-logs/export', {
      params: { days }, responseType: 'blob',
    });
    return data as Blob;
  },

  async getJobsMonitor(): Promise<JobsMonitor> {
    const { data } = await apiClient.get('/admin/jobs');
    return data;
  },

  async runJobNow(jobId: string): Promise<{ status: string; job_id: string; message?: string }> {
    const { data } = await apiClient.post(`/admin/jobs/${jobId}/run`, {});
    return data;
  },

  async toggleJob(jobId: string): Promise<{ status: string; job_id: string; paused?: boolean; message?: string }> {
    const { data } = await apiClient.post(`/admin/jobs/${jobId}/toggle`, {});
    return data;
  },

  async getIntegrityEscalations(params?: { status?: string; severity?: string; institution_id?: string; page?: number; per_page?: number }): Promise<Record<string, unknown>> {
    const { data } = await apiClient.get('/admin/integrity/escalations', { params });
    return data;
  },

  async gdprEraseUser(userId: string): Promise<{ erased: boolean; user_id: string; message?: string }> {
    const { data } = await apiClient.post(`/admin/users/${userId}/gdpr-erase`, {});
    return data;
  },

  async getGovernanceFeatures(): Promise<{ features: Record<string, boolean> }> {
    const { data } = await apiClient.get('/admin/governance/features');
    return data;
  },

  async updateGovernanceFeatures(updates: Record<string, boolean>): Promise<{ features: Record<string, boolean> }> {
    const { data } = await apiClient.patch('/admin/governance/features', updates);
    return data;
  },
};


// ═══ Platform Admin — Wave 1 Types & Extended Endpoints ══════════════════════

export interface BillingSummary {
  mrr_inr?: number;
  arr_inr?: number;
  mrr_usd?: number;
  arr_usd?: number;
  total_institutions?: number;
  active_subscriptions?: number;
  paid_revenue_total?: number;
  pending_invoices_total?: number;
  pending_invoices_count?: number;
  overdue_invoices_count?: number;
  pending_requests_count?: number;
  plan_breakdown?: Record<string, number>;
  individual_mrr?: number;
  individual_active_count?: number;
  individual_plan_distribution?: Record<string, number>;
  [key: string]: unknown;
}

export interface BillingPlan {
  id: string;
  code: string;
  name: string;
  scope: 'institution' | 'individual' | string;
  description?: string | null;
  price_monthly_inr: number;
  price_yearly_inr: number;
  seat_limit?: number | null;
  monthly_ai_tokens?: number | null;
  features?: Record<string, unknown> | string[];
  is_active: boolean;
  is_popular?: boolean;
  sort_order?: number;
  created_at?: string | null;
}

export interface GlobalInvoice {
  id: string;
  invoice_number: string;
  institution_id?: string | null;
  institution_name?: string | null;
  user_id?: string | null;
  amount: number;
  amount_formatted?: string;
  currency: string;
  plan: string;
  billing_cycle: string;
  status: 'paid' | 'pending' | 'failed' | 'void' | string;
  payment_method?: string | null;
  due_date?: string | null;
  paid_at?: string | null;
  notes?: string | null;
  created_at?: string | null;
}

export interface PaymentGatewayConfig {
  provider: string;
  enabled: boolean;
  mode?: 'test' | 'live' | string;
  key_id?: string | null;
  webhook_url?: string | null;
  updated_at?: string | null;
  [key: string]: unknown;
}

export interface UserSubscriptionRow {
  user_id: string;
  full_name: string;
  email: string;
  role: string;
  institution_id?: string | null;
  institution_name?: string | null;
  account_type: 'direct' | 'institutional' | string;
  plan_key: string;
  status: string;
  billing_cycle: string;
  ai_limit_daily?: number;
  started_at?: string | null;
  expires_at?: string | null;
  trial_ends_at?: string | null;
  billing_notes?: string | null;
  updated_at?: string | null;
}

export interface IndividualPlanRequest {
  id: string;
  user_id: string;
  user_name?: string | null;
  user_email?: string | null;
  current_plan?: string | null;
  requested_plan: string;
  billing_cycle?: string | null;
  notes?: string | null;
  status: 'pending' | 'approved' | 'rejected' | string;
  review_note?: string | null;
  decided_at?: string | null;
  created_at?: string | null;
}

export interface PlatformCertificate {
  id: string;
  verification_code: string;
  user_id: string;
  user_name?: string | null;
  user_email?: string | null;
  course_id?: string | null;
  course_title?: string | null;
  template_id?: string | null;
  title?: string | null;
  status: 'valid' | 'revoked' | string;
  issued_at?: string | null;
  revoked_at?: string | null;
  revoke_reason?: string | null;
}

export interface CertificateTemplate {
  id: string;
  name: string;
  slug?: string | null;
  description?: string | null;
  issuer_name?: string | null;
  signatory_name?: string | null;
  signatory_title?: string | null;
  accent_color?: string | null;
  layout_style?: string | null;
  layout_json?: Record<string, unknown> | null;
  is_default?: boolean;
  is_active?: boolean;
  created_at?: string | null;
}

export interface InstitutionBenchmarkRow {
  institution_id: string;
  name: string;
  code: string;
  plan: string;
  is_active: boolean;
  students: number;
  seat_limit: number;
  seats_pct: number;
  ai_tokens: number;
  ai_quota_monthly: number;
  ai_quota_pct: number;
  active_sessions: number;
  sessions_in_window: number;
  open_tickets: number;
  health_score: number;
  churn_risk: 'low' | 'medium' | 'high';
}

export interface UnitEconomicsResponse {
  window_days: number;
  currency_note: string;
  active_institutions: number;
  billed_institutions?: number;
  past_due_institutions?: number;
  plan_mix: Record<string, number>;
  assigned_plan_mrr_inr?: number;
  assigned_plan_arr_inr?: number;
  invoiced_paid_inr_window?: number;
  invoiced_pending_inr_window?: number;
  collected_mrr_inr?: number;
  mrr_inr: number;
  arr_inr: number;
  mrr_usd: number;
  arr_usd: number;
  ai_cost_usd_window: number;
  ai_cost_usd_monthly_run_rate: number;
  estimated_gross_margin_usd: number;
  estimated_gross_margin_pct: number;
}

export interface AIPricingEntry {
  id: string;
  provider: string;
  model: string;
  input_cost_per_1m_usd: number;
  output_cost_per_1m_usd: number;
  is_active?: boolean;
  updated_at?: string | null;
}

export interface SupportAgent {
  id: string;
  full_name: string;
  email: string;
  role?: string;
}

export interface CannedReply {
  id: string;
  title: string;
  category?: string | null;
  body: string;
  is_active?: boolean;
  created_at?: string | null;
}

export interface LiveSessionOpsRow {
  id: string;
  title?: string;
  institution_id?: string | null;
  institution_name?: string | null;
  instructor_name?: string | null;
  status: string;
  participant_count?: number;
  started_at?: string | null;
  scheduled_at?: string | null;
}

export interface PlatformIncident {
  id: string;
  fingerprint: string;
  source: string;
  severity: 'low' | 'medium' | 'high' | 'critical' | string;
  title: string;
  detail: string;
  metadata?: Record<string, unknown>;
  institution_id?: string | null;
  user_id?: string | null;
  occurrence_count: number;
  first_seen_at: string | null;
  last_seen_at: string | null;
  status: 'open' | 'acknowledged' | 'resolved' | string;
  acknowledged_by?: string | null;
  acknowledged_at?: string | null;
  resolved_by?: string | null;
  resolved_at?: string | null;
  resolution_note?: string | null;
  linked_ticket_id?: string | null;
}

export interface PlatformIncidentsResponse {
  incidents: PlatformIncident[];
  total: number;
  page: number;
  per_page: number;
  counts: {
    open: number;
    acknowledged: number;
    resolved: number;
    critical_open: number;
  };
}

/**
 * Downloads a protected admin CSV/binary endpoint using the Bearer token
 * attached by apiClient (fixing cookie-only `<a href>` downloads).
 */
export async function downloadAdminBlob(path: string, filename: string): Promise<void> {
  const normalized = path.startsWith('/api/') ? path.slice(4) : path;
  const response = await apiClient.get(normalized, { responseType: 'blob' });
  const blob = response.data instanceof Blob
    ? response.data
    : new Blob([response.data], { type: 'text/csv;charset=utf-8;' });
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.setAttribute('download', filename);
  document.body.appendChild(link);
  link.click();
  link.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}

/**
 * Wave 1 Admin Operations API client.
 * Kept as a clean exported object alongside existing `adminService`,
 * `adminUsersService`, `adminContentService`, `adminGrowthService`, and `adminGovernanceService`.
 */
export const adminOpsService = {
  // ── Billing & Plans ────────────────────────────────────────────────────────
  async getBillingSummary(): Promise<BillingSummary> {
    const { data } = await apiClient.get('/platform/billing/summary');
    return data;
  },

  async getBillingPlans(scope?: 'institution' | 'individual' | 'all'): Promise<{ plans: BillingPlan[] }> {
    const { data } = await apiClient.get('/platform/billing/plans', { params: scope && scope !== 'all' ? { scope } : undefined });
    return data;
  },

  async createBillingPlan(payload: Partial<BillingPlan> & { code: string; name: string; scope: string }): Promise<{ plan: BillingPlan }> {
    const { data } = await apiClient.post('/platform/billing/plans', payload);
    return data;
  },

  async updateBillingPlan(planId: string, payload: Partial<BillingPlan>): Promise<{ plan: BillingPlan }> {
    const { data } = await apiClient.patch(`/platform/billing/plans/${planId}`, payload);
    return data;
  },

  async deleteBillingPlan(planId: string): Promise<void> {
    await apiClient.delete(`/platform/billing/plans/${planId}`);
  },

  async getGlobalInvoices(params?: { status?: string; scope?: string; institution_id?: string; q?: string; search?: string; overdue_only?: boolean; page?: number; per_page?: number }): Promise<{ invoices: GlobalInvoice[]; total?: number; summary?: Record<string, number> }> {
    const { data } = await apiClient.get('/platform/billing/invoices', { params });
    return data;
  },

  async extendTrial(institutionId: string, payload: { days: number; reason?: string }): Promise<Record<string, unknown>> {
    const { data } = await apiClient.post(`/platform/billing/trials/${institutionId}/extend`, payload);
    return data;
  },

  async getPaymentGateways(): Promise<{ gateways: PaymentGatewayConfig[] }> {
    const { data } = await apiClient.get('/platform/billing/gateways');
    return data;
  },

  async updatePaymentGateway(payload: Record<string, unknown>): Promise<Record<string, unknown>> {
    const { data } = await apiClient.patch('/platform/billing/gateways', payload);
    return data;
  },

  // ── Individual Plan Requests & Subscription Override ───────────────────────
  async getIndividualPlanRequests(params?: { status?: string; page?: number; per_page?: number }): Promise<{ requests: IndividualPlanRequest[]; counts?: Record<string, number> }> {
    const { data } = await apiClient.get('/admin/billing/individual-requests', { params });
    return data;
  },

  async approveIndividualPlanRequest(reqId: string, payload?: { admin_note?: string; review_note?: string; amount_inr?: number | null; duration_days?: number }): Promise<Record<string, unknown>> {
    const body: Record<string, unknown> = {};
    const note = payload?.admin_note ?? payload?.review_note;
    if (note !== undefined) body.admin_note = note;
    if (payload?.amount_inr !== undefined) body.amount_inr = payload.amount_inr;
    if (payload?.duration_days !== undefined) body.duration_days = payload.duration_days;
    const { data } = await apiClient.post(`/admin/billing/individual-requests/${reqId}/approve`, body);
    return data;
  },

  async rejectIndividualPlanRequest(reqId: string, admin_note = '', amount_inr?: number | null): Promise<Record<string, unknown>> {
    const body: Record<string, unknown> = { admin_note };
    if (amount_inr !== undefined) body.amount_inr = amount_inr;
    const { data } = await apiClient.post(`/admin/billing/individual-requests/${reqId}/reject`, body);
    return data;
  },

  async getUserSubscriptions(params?: {
    plan_key?: string;
    plan?: string;
    status?: string;
    account_type?: 'all' | 'direct' | 'institutional';
    q?: string;
    search?: string;
    page?: number;
    per_page?: number;
  }): Promise<{
    subscriptions: UserSubscriptionRow[];
    total: number;
    page: number;
    per_page: number;
    pages: number;
    summary?: {
      total_users: number;
      by_plan: Record<string, number>;
      by_status: Record<string, number>;
      direct_count: number;
      institutional_count: number;
    };
  }> {
    const queryParams = params ? {
      plan_key: params.plan_key ?? params.plan,
      status: params.status,
      account_type: params.account_type,
      q: params.q ?? params.search,
      page: params.page,
      per_page: params.per_page,
    } : undefined;
    const { data } = await apiClient.get('/admin/billing/user-subscriptions', { params: queryParams });
    return data;
  },

  // ── Platform Incidents ─────────────────────────────────────────────────────
  async listIncidents(params?: {
    status?: string;
    severity?: string;
    source?: string;
    q?: string;
    page?: number;
    per_page?: number;
  }): Promise<PlatformIncidentsResponse> {
    const { data } = await apiClient.get('/admin/incidents', { params });
    return data;
  },

  async acknowledgeIncident(id: string): Promise<{ incident: PlatformIncident }> {
    const { data } = await apiClient.post(`/admin/incidents/${id}/acknowledge`, {});
    return data;
  },

  async resolveIncident(id: string, resolution_note?: string): Promise<{ incident: PlatformIncident }> {
    const { data } = await apiClient.post(`/admin/incidents/${id}/resolve`, {
      resolution_note: resolution_note ?? '',
    });
    return data;
  },

  async reopenIncident(id: string): Promise<{ incident: PlatformIncident }> {
    const { data } = await apiClient.post(`/admin/incidents/${id}/reopen`, {});
    return data;
  },

  async createTicketFromIncident(id: string): Promise<{ incident: PlatformIncident; ticket: AdminSupportTicket; already_linked?: boolean }> {
    const { data } = await apiClient.post(`/admin/incidents/${id}/create-ticket`, {});
    return data;
  },

  async overrideUserSubscription(
    userId: string,
    payload: {
      plan?: string;
      plan_key?: string;
      status?: string;
      billing_cycle?: string;
      expires_at?: string | null;
      trial_ends_at?: string | null;
      billing_notes?: string | null;
      reason?: string;
    }
  ): Promise<Record<string, unknown>> {
    const { data } = await apiClient.patch(`/admin/users/${userId}/subscription`, payload);
    return data;
  },

  // ── Certificates & Templates ───────────────────────────────────────────────
  async getCertificates(params?: { status?: string; q?: string; course_id?: string; user_id?: string; page?: number; per_page?: number }): Promise<{ certificates: PlatformCertificate[]; total?: number }> {
    const { data } = await apiClient.get('/admin/certificates', { params });
    return data;
  },

  async issueCertificate(payload: { user_id: string; course_id?: string; template_id?: string; title?: string; notes?: string }): Promise<{ certificate: PlatformCertificate }> {
    const { data } = await apiClient.post('/admin/certificates', payload);
    return data;
  },

  async reissueCertificate(certId: string, payload?: { reason?: string }): Promise<{ certificate: PlatformCertificate }> {
    const { data } = await apiClient.post(`/admin/certificates/${certId}/reissue`, payload || {});
    return data;
  },

  async revokeCertificate(certId: string, reason = ''): Promise<{ certificate: PlatformCertificate }> {
    const { data } = await apiClient.post(`/admin/certificates/${certId}/revoke`, { reason });
    return data;
  },

  async getCertificateTemplates(): Promise<{ templates: CertificateTemplate[] }> {
    const { data } = await apiClient.get('/admin/certificate-templates');
    return data;
  },

  async createCertificateTemplate(payload: Partial<CertificateTemplate> & { name: string }): Promise<{ template: CertificateTemplate }> {
    const { data } = await apiClient.post('/admin/certificate-templates', payload);
    return data;
  },

  async updateCertificateTemplate(tplId: string, payload: Partial<CertificateTemplate>): Promise<{ template: CertificateTemplate }> {
    const { data } = await apiClient.patch(`/admin/certificate-templates/${tplId}`, payload);
    return data;
  },

  async deleteCertificateTemplate(tplId: string): Promise<void> {
    await apiClient.delete(`/admin/certificate-templates/${tplId}`);
  },

  async verifyCertificatePublic(code: string): Promise<Record<string, unknown>> {
    const { data } = await apiClient.get(`/certificates/verify/${encodeURIComponent(code)}`);
    return data;
  },

  // ── Content: Study Plans, Daily Schedule, Quests, Badges, Contests ─────────
  async getStudyPlans(params?: { q?: string; difficulty?: string; is_published?: boolean }): Promise<{ study_plans: Record<string, unknown>[] }> {
    const { data } = await apiClient.get('/admin/content/study-plans', { params });
    return data;
  },

  async createStudyPlan(payload: Record<string, unknown>): Promise<Record<string, unknown>> {
    const { data } = await apiClient.post('/admin/content/study-plans', payload);
    return data;
  },

  async updateStudyPlan(planId: string, payload: Record<string, unknown>): Promise<Record<string, unknown>> {
    const { data } = await apiClient.patch(`/admin/content/study-plans/${planId}`, payload);
    return data;
  },

  async deleteStudyPlan(planId: string): Promise<void> {
    await apiClient.delete(`/admin/content/study-plans/${planId}`);
  },

  async addStudyPlanSection(planId: string, payload: Record<string, unknown>): Promise<Record<string, unknown>> {
    const { data } = await apiClient.post(`/admin/content/study-plans/${planId}/sections`, payload);
    return data;
  },

  async deleteStudyPlanSection(planId: string, sectionId: string): Promise<void> {
    await apiClient.delete(`/admin/content/study-plans/${planId}/sections/${sectionId}`);
  },

  async getDailySchedule(): Promise<{ schedule: Record<string, unknown>[] }> {
    const { data } = await apiClient.get('/admin/content/daily-schedule');
    return data;
  },

  async assignDailyChallenge(payload: { date: string; problem_id: string; bonus_xp?: number }): Promise<Record<string, unknown>> {
    const { data } = await apiClient.post('/admin/content/daily-schedule', payload);
    return data;
  },

  async getQuests(): Promise<{ quests: Record<string, unknown>[] }> {
    const { data } = await apiClient.get('/admin/content/quests');
    return data;
  },

  async createQuest(payload: Record<string, unknown>): Promise<Record<string, unknown>> {
    const { data } = await apiClient.post('/admin/content/quests', payload);
    return data;
  },

  async updateQuest(questId: string, payload: Record<string, unknown>): Promise<Record<string, unknown>> {
    const { data } = await apiClient.patch(`/admin/content/quests/${questId}`, payload);
    return data;
  },

  async deleteQuest(questId: string): Promise<void> {
    await apiClient.delete(`/admin/content/quests/${questId}`);
  },

  async getBadges(): Promise<{ badges: Record<string, unknown>[] }> {
    const { data } = await apiClient.get('/admin/content/badges');
    return data;
  },

  async createBadge(payload: Record<string, unknown>): Promise<Record<string, unknown>> {
    const { data } = await apiClient.post('/admin/content/badges', payload);
    return data;
  },

  async updateBadge(badgeId: string, payload: Record<string, unknown>): Promise<Record<string, unknown>> {
    const { data } = await apiClient.patch(`/admin/content/badges/${badgeId}`, payload);
    return data;
  },

  async deleteBadge(badgeId: string): Promise<void> {
    await apiClient.delete(`/admin/content/badges/${badgeId}`);
  },

  async getContests(): Promise<{ contests: Record<string, unknown>[] }> {
    const { data } = await apiClient.get('/admin/content/contests');
    return data;
  },

  async createContest(payload: Record<string, unknown>): Promise<Record<string, unknown>> {
    const { data } = await apiClient.post('/admin/content/contests', payload);
    return data;
  },

  async updateContest(contestId: string, payload: Record<string, unknown>): Promise<Record<string, unknown>> {
    const { data } = await apiClient.patch(`/admin/content/contests/${contestId}`, payload);
    return data;
  },

  async deleteContest(contestId: string): Promise<void> {
    await apiClient.delete(`/admin/content/contests/${contestId}`);
  },

  // ── User XP, Badges & Moderation ───────────────────────────────────────────
  async adjustUserXp(userId: string, payload: { delta: number; reason?: string }): Promise<Record<string, unknown>> {
    const { data } = await apiClient.post(`/admin/users/${userId}/adjust-xp`, payload);
    return data;
  },

  async manageUserBadge(userId: string, payload: { badge_id: string; action: 'grant' | 'revoke'; reason?: string }): Promise<Record<string, unknown>> {
    const { data } = await apiClient.post(`/admin/users/${userId}/badges`, payload);
    return data;
  },

  async updateUserModeration(userId: string, payload: Record<string, unknown>): Promise<Record<string, unknown>> {
    const { data } = await apiClient.patch(`/admin/users/${userId}/moderation`, payload);
    return data;
  },

  // ── Support Agents & Canned Replies ────────────────────────────────────────
  async getSupportAgents(): Promise<{ agents: SupportAgent[] }> {
    const { data } = await apiClient.get('/admin/support/agents');
    return data;
  },

  async getCannedReplies(): Promise<{ replies: CannedReply[] }> {
    const { data } = await apiClient.get('/admin/support/canned-replies');
    return data;
  },

  async createCannedReply(payload: { title: string; body: string; category?: string }): Promise<{ reply: CannedReply }> {
    const { data } = await apiClient.post('/admin/support/canned-replies', payload);
    return data;
  },

  async updateCannedReply(replyId: string, payload: Partial<CannedReply>): Promise<{ reply: CannedReply }> {
    const { data } = await apiClient.patch(`/admin/support/canned-replies/${replyId}`, payload);
    return data;
  },

  async deleteCannedReply(replyId: string): Promise<void> {
    await apiClient.delete(`/admin/support/canned-replies/${replyId}`);
  },

  // ── Announcements, AI Telemetry, Benchmarking, Unit Economics & Live Ops ───
  async retryAnnouncement(announcementId: string): Promise<Record<string, unknown>> {
    const { data } = await apiClient.post(`/admin/announcements/${announcementId}/retry`, {});
    return data;
  },

  async getAIPricing(): Promise<{ pricing: AIPricingEntry[] }> {
    const { data } = await apiClient.get('/admin/ai/pricing');
    return data;
  },

  async upsertAIPricing(payload: { id?: string; provider: string; model: string; input_cost_per_1m_usd: number; output_cost_per_1m_usd: number; is_active?: boolean }): Promise<Record<string, unknown>> {
    if (payload.id) {
      const { id, ...rest } = payload;
      const { data } = await apiClient.patch(`/admin/ai/pricing/${id}`, rest);
      return data;
    }
    const { data } = await apiClient.post('/admin/ai/pricing', payload);
    return data;
  },

  async getAIAgentRuns(params?: { days?: number; status?: string; provider?: string; page?: number; per_page?: number }): Promise<Record<string, unknown>> {
    const { data } = await apiClient.get('/admin/ai/agent-runs', { params });
    return data;
  },

  async getAIUsageByUsers(params?: { days?: number; limit?: number; account_type?: string }): Promise<{
    days?: number;
    users?: Array<{
      user_id: string;
      full_name?: string;
      email?: string;
      role?: string;
      institution_name?: string | null;
      account_type?: string;
      calls: number;
      tokens: number;
      cost_usd: number;
    }>;
  }> {
    const { data } = await apiClient.get('/admin/analytics/ai-usage/users', { params });
    return data;
  },

  async getInstitutionBenchmark(params?: { days?: number }): Promise<{ days: number; institutions: InstitutionBenchmarkRow[] }> {
    const { data } = await apiClient.get('/admin/analytics/institutions/benchmark', { params });
    return data;
  },

  async getUnitEconomics(params?: { days?: number }): Promise<UnitEconomicsResponse> {
    const { data } = await apiClient.get('/admin/analytics/unit-economics', { params });
    return data;
  },

  async getLiveSessions(): Promise<{ sessions: LiveSessionOpsRow[] }> {
    const { data } = await apiClient.get('/admin/ops/live-sessions');
    return data;
  },

  async forceEndLiveSession(sessionId: string): Promise<Record<string, unknown>> {
    const { data } = await apiClient.post(`/admin/ops/live-sessions/${sessionId}/force-end`, {});
    return data;
  },

  // ── Governance & Jobs delegates ────────────────────────────────────────────
  runJobNow: adminGovernanceService.runJobNow,
  toggleJob: adminGovernanceService.toggleJob,
  getIntegrityEscalations: adminGovernanceService.getIntegrityEscalations,
  gdprEraseUser: adminGovernanceService.gdprEraseUser,
  getGovernanceFeatures: adminGovernanceService.getGovernanceFeatures,
  updateGovernanceFeatures: adminGovernanceService.updateGovernanceFeatures,

  // ── Bearer-authenticated download helper ───────────────────────────────────
  downloadAdminBlob,
};

