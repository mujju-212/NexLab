import { apiClient } from './api-client';

// ── Types ──────────────────────────────────────────────────────────────────────

export interface UserStats {
  total_users: number;
  total_users_growth: string;
  total_users_delta: string;
  students: number;
  students_growth: string;
  students_delta: string;
  instructors: number;
  instructors_growth: string;
  instructors_delta: string;
  active_accounts?: number;
  active_rate?: string;
  pending_invitations?: number;
  expired_invitations?: number;
}

export interface InstitutionUser {
  id: string;
  full_name: string;
  first_name?: string | null;
  last_name?: string | null;
  email: string;
  role: 'student' | 'instructor' | 'institution_admin';
  roll_number?: string;
  staff_id?: string | null;
  department_id?: string;
  department_name?: string;
  batch_section_name?: string | null;
  section_id?: string | null;
  location?: string | null;
  status?: 'active' | 'inactive';
  year_of_study?: number | null;
  semester?: number | null;
  phone?: string;
  is_active: boolean;
  must_change_password?: boolean;
  created_at: string;
}

export interface CreateUserDto {
  full_name: string;
  email: string;
  role: 'student' | 'instructor';
  password?: string;
  roll_number?: string;
  staff_id?: string;
  department_id?: string;
  section_id?: string;
  location?: string;
  year_of_study?: number;
  semester?: number;
  phone?: string;
}

export interface CreateUserResponse {
  user: InstitutionUser;
  temp_password?: string;
}

export interface BulkUploadResponse {
  created: number;
  skipped: number;
  skipped_emails: string[];
  credentials?: Array<{ email: string; temp_password: string }>;
  failed_rows?: Array<{ email: string; row: number; reason: string }>;
  rejected_over_limit?: string[];
  message?: string;
  async?: boolean;
  job_id?: string;
  poll_url?: string;
  row_count?: number;
  status?: string;
}

export interface UpdateUserDto {
  full_name?: string;
  first_name?: string;
  last_name?: string;
  email?: string;
  phone?: string;
  location?: string;
  section_id?: string | null;
  roll_number?: string;
  staff_id?: string;
  department_id?: string | null;
  year_of_study?: number;
  semester?: number;
}

export interface Department {
  id: string;
  name: string;
  code?: string | null;
  description?: string;
  color?: string;
  is_active?: boolean;
  students_count?: number;
  subjects_count?: number;
  created_at?: string;
}

export interface AcademicYear {
  id: string;
  year_label: string;
  is_active: boolean;
  batches_count?: number;
  students_count?: number;
  created_at?: string;
}

export interface Batch {
  id: string;
  name: string;
  program?: string;
  year_id: string;
  year_label?: string;
  department_id?: string;
  department_name?: string;
  sections_count?: number;
  students_count?: number;
}

export interface Section {
  id: string;
  name: string;
  batch_id: string;
  section_code?: string;
  max_students?: number;
  is_active?: boolean;
  class_teacher_id?: string | null;
  batch_name?: string | null;
  full_name?: string | null;
  program?: string;
  year_id?: string;
  year_label?: string;
  department_id?: string;
  department_name?: string;
  students_count?: number;
}

export interface Subject {
  id: string;
  name: string;
  code?: string;
  description?: string;
  icon?: string;
  color?: string;
  department_id?: string;
  department_name?: string;
  subject_type?: string;
  is_active?: boolean;
  env_profile_id?: string;
  total_marks?: number;
}

export interface DashboardGrowthPoint {
  month: string;
  students: number;
  instructors: number;
}

export interface DashboardSessionActivityPoint {
  day: string;
  scheduled: number;
  completed: number;
  live: number;
}

export interface DashboardSystemStatusItem {
  name: string;
  status: string;
  healthy: boolean;
  detail?: string;
}

export interface DashboardRecentActivityItem {
  id: string;
  title: string;
  description: string;
  time_ago: string;
  type: 'student' | 'instructor' | 'batch' | 'subject' | 'session' | 'system' | string;
  created_at?: string | null;
}

export interface DashboardUpcomingSession {
  id: string;
  title?: string;
  subject_name?: string | null;
  instructor_name?: string | null;
  scheduled_at: string;
  status: string;
  duration_minutes?: number;
}

export interface InstitutionDashboard {
  institution_name?: string;
  plan?: string;
  departments?: { id: string; name: string; code: string }[];
  selected_department_id?: string | null;
  stats: {
    instructors: number;
    instructors_growth?: string;
    instructors_delta?: string;
    students: number;
    students_growth?: string;
    students_delta?: string;
    batches?: number;
    batches_growth?: string;
    batches_delta?: string;
    subjects: number;
    subjects_growth?: string;
    subjects_delta?: string;
    active_sessions?: number;
    live_sessions: number;
    scheduled_sessions?: number;
  };
  growth_chart?: DashboardGrowthPoint[];
  session_activity?: DashboardSessionActivityPoint[];
  system_status?: DashboardSystemStatusItem[];
  recent_activity?: DashboardRecentActivityItem[];
  upcoming_sessions: DashboardUpcomingSession[];
  storage_usage?: {
    used_gb: number;
    total_gb: number;
    percent: number;
  };
}

export interface AnalyticsOverview {
  period_days: number;
  date_from: string;
  date_to: string;
  campus_avg_grade?: number;
  sessions: { total: number; completed: number; completion_rate_pct: number };
  students: {
    total: number;
    at_risk: number;
    at_risk_pct: number;
    bands?: { critical: number; high: number; watch: number; ok: number };
    avg_risk_score?: number;
  };
  top_risk_drivers?: Record<string, number>;
  wow_deltas?: {
    at_risk_delta?: number;
    avg_risk_delta?: number;
    sessions_delta?: number;
    students_delta?: number;
    instructors_delta?: number;
    completion_delta?: number;
    grade_delta?: number;
  };
  previous_period?: {
    students?: number;
    instructors?: number;
    at_risk?: number;
    campus_avg_grade?: number;
    completion_rate_pct?: number;
    sessions?: number;
  };
  sparklines?: {
    students?: number[];
    instructors?: number[];
    at_risk?: number[];
    grades?: number[];
    completion?: number[];
  };
  instructors: { active_this_period: number };
  peak_hours: Array<{ hour: number; session_count: number }>;
  day_hour_matrix?: Array<{ day: string; day_index: number; buckets: Array<{ hour: number; count: number }> }>;
  generated_at?: string;
}

export interface SubjectOutcomes {
  subject_id?: string;
  subject_name: string;
  pass_rate_pct?: number;
  avg_grade?: number;
  total_students?: number;
  [key: string]: any;
}

export interface AtRiskStudent {
  student_id: string;
  full_name: string;
  email: string;
  roll_number?: string;
  section_name?: string;
  department_name?: string;
  avg_mastery?: number;
  concepts_tracked?: number;
  risk_score?: number;
  risk_band?: string;
  is_at_risk?: boolean;
  primary_reason?: string;
  primary_component?: string;
  trend_arrow?: string;
  risk_delta?: number;
  components?: {
    mastery?: number;
    grade?: number;
    attendance?: number;
    focus?: number;
    consistency?: number;
    freshness?: number;
  };
  risk_contributions?: Record<string, number>;
  sample_size?: number;
  is_sufficient?: boolean;
  last_active?: string;
}

export interface SectionComparison {
  section_id: string;
  section_name: string;
  enrolled: number;
  avg_grade: number | null;
  attendance_rate?: number | null;
  focus_avg?: number | null;
  risk_score?: number | null;
  at_risk_count?: number;
  graded_count?: number;
  sample_size?: number;
  is_sufficient?: boolean;
  metrics?: Record<string, { value: number; mean: number; z_score?: number; percentile?: number }>;
}

// ── New analytics types (B1–B9 + Instructors + Proctoring) ─────────────────

export interface AttendanceTrendPoint {
  date: string;
  overall: number;
  present: number;
  absent: number;
  sessions_count: number;
}

export interface AttendanceDeptBar {
  name: string;
  rate: number;
  code: string;
  present_count?: number;
  total_records?: number;
}

export interface AttendanceHeatmapCell {
  day: string;
  day_index: number;
  hour: number;
  hour_label: string;
  attendance_rate: number | null;
  tier: string;
  session_count: number;
}

export interface LowAttendanceStudent {
  student_id: string;
  full_name: string;
  roll_number: string;
  department_name: string;
  attendance_rate: number;
  missed_sessions: number;
  total_sessions: number;
  sparkline: number[];
  risk_level: string;
}

export interface AttendanceReport {
  avg_attendance_rate: number;
  total_present_records: number;
  total_absent_records: number;
  total_scheduled_sessions: number;
  deltas: {
    attendance: number;
    present: number;
    absent: number;
    sessions: number;
  };
  sparklines: {
    attendance: number[];
    present: number[];
    absent: number[];
    sessions: number[];
  };
  attendance_trend: AttendanceTrendPoint[];
  by_department: AttendanceDeptBar[];
  heatmap: AttendanceHeatmapCell[];
  low_attendance_students: LowAttendanceStudent[];
  // Backward compatibility
  total_sessions?: number;
  total_attendance_records?: number;
  present_count?: number;
  absent_count?: number;
  by_status?: Record<string, number>;
  by_session?: Array<{
    session_id: string;
    session_title: string;
    scheduled_at: string;
    total: number;
    present: number;
    rate: number;
  }>;
  period: { from: string; to: string; days?: number };
  generated_at?: string;
}

export type AttendanceSummary = AttendanceReport;

export interface SubjectPerformanceItem {
  rank: number;
  subject_id: string;
  subject_name: string;
  subject_code: string;
  students_count: number;
  submissions_count?: number;
  avg_grade_gpa: number;
  avg_grade_pct: number;
  pass_rate: number;
  sparkline: number[];
}

export interface GradeHistogramBracket {
  bracket: string;
  count: number;
  pct: number;
  label: string;
}

export interface GradeTrendPoint {
  period: string;
  institution_avg: number;
  department_avg: number;
  top_performers: number;
}

export interface GradeKpis {
  avg_grade_score: number;
  avg_gpa: string;
  gpa_numeric: number;
  gpa_scale: number;
  gpa_delta_pct: number;
  gpa_delta_value: number;
  avg_grade_sparkline: number[];
  pass_rate: number;
  pass_rate_delta_pct: number;
  pass_rate_delta_value: number;
  pass_rate_sparkline: number[];
  total_submissions: number;
  submissions_delta_pct: number;
  submissions_delta_value: number;
  submissions_sparkline: number[];
  at_risk_count: number;
  at_risk_delta_pct: number;
  at_risk_subtext: string;
  at_risk_sparkline: number[];
}

export interface GradeDistribution {
  count?: number;
  total_grades?: number;
  avg_score?: number;
  median_score?: number | null;
  pass_rate?: number;
  kpis?: GradeKpis;
  histogram?: GradeHistogramBracket[];
  histogram_by_subject?: Record<string, GradeHistogramBracket[]>;
  trends?: GradeTrendPoint[];
  top_performing_subjects?: SubjectPerformanceItem[];
  needs_attention_subjects?: SubjectPerformanceItem[];
  subjects_list?: Array<{ id: string; name: string; code: string }>;
  distribution?: { range: string; count: number; pct: number }[] | Record<string, number>;
  by_section?: Array<{ section_id: string; section_name: string; avg_score: number; total: number }>;
  rows?: any[];
  period: { from: string; to: string };
}

export interface ExperimentUsage {
  total_experiments: number;
  experiments: Array<{
    experiment_id: string; title: string; subject_name: string;
    times_used: number; avg_score: number | null; avg_completion_pct: number | null;
  }>;
  period: { from: string; to: string };
}

export interface AnalyticsTrend {
  grain?: string;
  weeks_requested?: number;
  series: Array<{
    week?: string;
    period?: string;
    sessions?: number;
    sessions_held?: number;
    submissions?: number;
    avg_score?: number | null;
    avg_final_grade?: number | null;
    avg_attendance?: number | null;
    avg_focus_score?: number | null;
    grade_trend_slope?: number;
    risk_bands?: {
      critical?: number;
      high?: number;
      watch?: number;
      ok?: number;
    };
  }>;
  period: { from: string; to: string };
}

export interface InstructorKPIs {
  total_instructors: number;
  total_instructors_delta_pct: number;
  total_instructors_sparkline: number[];
  avg_student_performance: number;
  avg_student_performance_delta_pct: number;
  avg_student_performance_sparkline: number[];
  avg_attendance_rate: number;
  avg_attendance_rate_delta_pct: number;
  avg_attendance_rate_sparkline: number[];
  teaching_workload: number;
  teaching_workload_delta_pct: number;
  teaching_workload_sparkline: number[];
  student_feedback: number;
  student_feedback_delta_pct: number;
  student_feedback_responses: number;
  student_feedback_sparkline: number[];
}

export interface InstructorBenchmarkItem {
  name: string;
  full_name: string;
  avg_grade: number;
  department_name: string;
  sessions_run: number;
}

export interface InstructorDepartmentSlice {
  name: string;
  count: number;
  percentage: number;
  color: string;
}

export interface InstructorPerf {
  instructor_id: string;
  full_name: string;
  email: string;
  department_name?: string;
  sections_count?: number;
  students_count?: number;
  sessions_run?: number;
  subjects_count?: number;
  avg_attendance?: number | null;
  avg_final_grade?: number | null;
  avg_focus_score?: number | null;
  engagement_score?: number | null;
  avg_feedback?: number | null;
  trend_sparkline?: number[];
  status?: string;
}

export interface InstructorsReport {
  kpis: InstructorKPIs;
  grade_benchmark: {
    institution_avg: number;
    instructors: InstructorBenchmarkItem[];
  };
  department_distribution: InstructorDepartmentSlice[];
  instructors: InstructorPerf[];
  total_instructors: number;
  period: { from: string; to: string };
  generated_at?: string;
}

export interface ProctoringReport {
  total_records: number;
  institution_avg: Record<string, number | null>;
  proctor_event_totals: Record<string, number>;
  at_risk_students: Array<{
    student_id: string; full_name: string | null; roll_number: string | null;
    samples: number; avg_focus_score: number | null;
    signals: Record<string, number | null>;
    proctor_events: Record<string, number>;
  }>;
  period: { from: string; to: string };
}

export interface EngagementKPIs {
  engagement_rate: number;
  engagement_rate_delta_pct: number;
  engagement_rate_sparkline: number[];
  active_students: number;
  active_students_delta_pct: number;
  active_students_sparkline: number[];
  dormant_students: number;
  dormant_students_delta_pct: number;
  dormant_students_sparkline: number[];
  avg_focus_score: number;
  avg_focus_score_delta_pct: number;
  avg_focus_score_sparkline: number[];
}

export interface EngagementTrendPoint {
  date: string;
  active_learners: number;
  dormant_learners: number;
  total_students: number;
}

export interface DepartmentEngagement {
  department_id: string;
  department_name: string;
  code: string;
  engagement_rate: number;
  active_count: number;
  total_count: number;
}

export interface ActivityHeatmapCell {
  day: string;
  hour: string;
  intensity: number;
  sessions: number;
  minutes: number;
}

export interface LowEngagementStudent {
  student_id: string;
  full_name: string;
  roll_number: string;
  email: string;
  department_name: string;
  section_name: string;
  engagement_rate: number;
  last_activity: string;
  status: 'Dormant' | 'At Risk' | 'Watch' | 'Active' | string;
  focus_score: number;
  sparkline: number[];
}

export interface EngagementReport {
  kpis?: EngagementKPIs;
  engagement_trend?: EngagementTrendPoint[];
  engagement_by_department?: DepartmentEngagement[];
  activity_distribution?: ActivityHeatmapCell[];
  low_engagement_students?: LowEngagementStudent[];
  total_students: number;
  active_students: number;
  dormant_students: number;
  at_risk_count: number;
  engagement_rate: number;
  at_risk_students: Array<{
    student_id: string; full_name: string | null; roll_number: string | null;
    sessions_attended: number; total_time_minutes: number; avg_score: number | null;
    concept_mastery: number | null; focus_score: number | null;
  }>;
  period: { from: string; to: string };
  generated_at?: string;
}

export interface AIFeatureBreakdown {
  feature_key: string;
  name: string;
  calls: number;
  pct: number;
  color: string;
}

export interface AIUsageTrendPoint {
  date: string;
  queries: number;
  active_users: number;
}

export interface AISubjectUsage {
  subject_id?: string;
  subject_name: string;
  code?: string;
  queries: number;
  reliance_pct: number;
  tier: 'high' | 'medium' | 'low';
}

export interface AIRelianceBracket {
  bracket: string;
  count: number;
}

export interface HighAIRelianceStudent {
  student_id: string;
  full_name: string;
  roll_number: string;
  department_name: string;
  reliance_rate: number;
  total_queries: number;
  sparkline: number[];
  risk_band: 'critical' | 'warning' | 'ok';
}

export interface AIUsageReport {
  total_calls: number;
  total_queries?: number;
  total_tokens: number;
  active_consumers?: number;
  high_reliance_students_count?: number;
  deltas?: {
    queries: number;
    tokens: number;
    consumers: number;
    high_reliance: number;
  };
  sparklines?: {
    queries: number[];
    tokens: number[];
    consumers: number[];
    high_reliance: number[];
  };
  by_feature: Record<string, { calls: number; tokens: number }>;
  by_feature_breakdown?: AIFeatureBreakdown[];
  usage_trend?: AIUsageTrendPoint[];
  by_subject?: AISubjectUsage[];
  reliance_distribution?: AIRelianceBracket[];
  high_reliance_students?: HighAIRelianceStudent[];
  top_consumers: Array<{
    user_id: string; full_name: string | null; role: string;
    calls: number; tokens: number;
  }>;
  cost_projection?: {
    cost_usd: number;
    monthly_projection_usd: number;
    budget_cap_usd: number;
    budget_utilization_pct: number;
  };
  period: { from: string; to: string; days?: number };
  generated_at?: string;
}

export interface RiskOverviewReport {
  summary: {
    total_students: number;
    at_risk_count: number;
    at_risk_pct: number;
    avg_risk_score: number;
    risk_delta?: number;
    bands: {
      critical: number;
      high: number;
      watch: number;
      ok: number;
    };
    band_percentages?: {
      critical: number;
      high: number;
      watch: number;
      ok: number;
    };
    band_deltas?: {
      critical: number;
      high: number;
      watch: number;
      ok: number;
    };
    top_risk_drivers?: Record<string, number>;
  };
  top_risk_drivers?: Array<{ reason: string; count: number; pct: number }> | Record<string, number>;
  top_critical_students?: any[];
  students: Array<{
    student_id: string;
    full_name: string;
    email: string;
    roll_number?: string;
    section_name?: string;
    department_name?: string;
    risk_score: number;
    risk_band: 'critical' | 'high' | 'watch' | 'ok';
    is_at_risk?: boolean;
    primary_reason: string;
    mastery?: number;
    grade_avg?: number;
    attendance?: number;
    engagement?: number;
    consistency?: number;
    last_active?: string;
    risk_contributions?: Record<string, any>;
    trend_arrow?: string;
    components?: Record<string, number>;
    metrics?: Record<string, any>;
  }>;
  by_department?: Array<{
    department_id: string;
    name: string;
    code: string;
    avg_risk: number;
    total_students: number;
    bands: {
      critical: number;
      high: number;
      watch: number;
      ok: number;
    };
    band_percentages: {
      critical: number;
      high: number;
      watch: number;
      ok: number;
    };
  }>;
  trend_daily?: Array<{
    date: string;
    avg_risk: number;
    critical: number;
    high: number;
    watch: number;
    ok: number;
  }>;
  period: { days: number; from: string; to: string };
}

export interface RiskTrendsReport {
  weeks: number;
  weekly_bands: Array<{
    week: string;
    critical: number;
    high: number;
    watch: number;
    ok: number;
    avg_risk_score: number;
    total: number;
  }>;
  velocity?: {
    improving_count: number;
    deteriorating_count: number;
    stable_count: number;
  };
}

export interface FunnelReport {
  period: { days?: number; from: string; to: string };
  total_enrolled: number;
  stages: Array<{
    name: string;
    stage?: string;
    key: string;
    count: number;
    pct: number;
    pct_of_enrolled?: number;
    drop_off_pct: number;
    drop_off_count: number;
    drop_label?: string;
    description?: string;
    color?: string;
  }>;
  kpis?: {
    total_enrolled: { count: number; delta: number; is_positive?: boolean; note: string; sparkline: number[] };
    started: { count: number; pct: number; delta: number; is_positive?: boolean; note: string; sparkline: number[] };
    attempted: { count: number; pct: number; delta: number; is_positive?: boolean; note: string; sparkline: number[] };
    completed: { count: number; pct: number; delta: number; is_positive?: boolean; note: string; sparkline: number[] };
    mastered: { count: number; pct: number; delta: number; is_positive?: boolean; note: string; sparkline: number[] };
  };
  conversion_rates?: Array<{
    name: string;
    rate: number;
    count: number;
    color: string;
  }>;
  drop_off_analysis?: {
    total_drop_offs: number;
    breakdown: Array<{
      name: string;
      reason: string;
      count: number;
      pct: number;
      color: string;
    }>;
  };
  progress_trend?: Array<{
    date: string;
    enrolled: number;
    started: number;
    completed: number;
    mastered: number;
  }>;
  stuck_students?: Array<{
    student_id: string;
    full_name: string;
    roll_number: string;
    section_name?: string;
    department_name?: string;
    display_section?: string;
    current_stage: 'Enrolled' | 'Started' | 'Attempted' | 'Completed' | string;
    days_in_stage: number;
    last_activity: string;
    risk_reason: string;
    risk_score: number;
    risk_band?: string;
  }>;
  summary?: {
    overall_completion_rate: number;
    biggest_drop_off_stage: string | null;
    total_drop_offs?: number;
    thresholds?: {
      pass_grade: number;
      mastery: number;
    };
  };
}

export interface BenchmarkReport {
  entity_type?: string;
  benchmark_type?: string;
  entity_count?: number;
  baselines?: Record<string, { mean: number; median: number; std_dev?: number; stdev?: number; count: number; min?: number; max?: number }>;
  entities: Array<{
    id: string;
    name: string;
    section_name?: string;
    department_name?: string;
    student_count: number;
    avg_grade?: number;
    attendance_rate?: number;
    focus_avg?: number;
    risk_score?: number;
    z_score?: number;
    percentile?: number;
    percentile_rank?: string;
    vs_campus?: number;
    trend?: number[];
    benchmarks?: Record<string, { value: number | null; z_score: number; percentile: number; delta_vs_mean?: number; relative_status?: string; baseline_mean?: number }>;
    is_outlier_high?: boolean;
    is_outlier_low?: boolean;
  }>;
  kpis?: {
    total_sections: number;
    sections_delta: number;
    sections_sparkline?: number[];
    total_students: number;
    students_delta: number;
    students_sparkline?: number[];
    avg_z_score: number;
    z_score_delta: number;
    z_score_sparkline?: number[];
    top_section: {
      name: string;
      z_score: number;
      percentile: string;
    };
    top_section_sparkline?: number[];
  };
  distribution?: {
    total: number;
    above_average: { count: number; pct: number };
    on_par: { count: number; pct: number };
    below_average: { count: number; pct: number };
    significantly_below: { count: number; pct: number };
  };
  top_performing?: Array<{
    rank: number;
    section: string;
    avg_grade: number;
    z_score: number;
    percentile: string;
  }>;
  needs_attention?: Array<{
    rank: number;
    section: string;
    avg_grade: number;
    z_score: number;
    percentile: string;
  }>;
  departments?: Array<{
    department: string;
    students: number;
    avg_grade: number;
    z_score: number;
  }>;
  dual_axis_chart?: Array<{
    name: string;
    fullName?: string;
    sectionAverage: number;
    campusMean: number;
    zScore: number;
  }>;
  period?: { days: number; from: string; to: string };
  generated_at?: string;
}

export interface IntegrityReport {
  campus_integrity_score: number;
  total_violations: number;
  high_risk_students_count?: number;
  repeat_offenders_count?: number;
  students_affected_count?: number;
  sessions_affected_count?: number;
  by_type: Record<string, number>;
  by_event_type?: Record<string, number>;
  by_severity: Record<string, number>;
  trend_over_time?: Array<{ date: string; count: number }>;
  session_hotspots?: Array<{
    session_id: string;
    session_title: string;
    session_name?: string;
    event_count: number;
  }>;
  sparklines?: {
    integrity?: number[];
    violations?: number[];
    high_risk?: number[];
    repeat_offenders?: number[];
  };
  deltas?: {
    integrity?: number;
    violations?: number;
    high_risk?: number;
    repeat_offenders?: number;
  };
  watchlist_students?: Array<{
    student_id: string;
    full_name: string;
    email: string;
    roll_number: string;
    department_name: string;
    section_name: string;
    total_violations: number;
    high_severity_count: number;
    primary_violation: string;
    frequent_violation: string;
    severity_weight: number;
    most_recent?: string;
    last_occurrence?: string;
    risk_level: 'Critical' | 'High' | 'Watch' | 'Low';
  }>;
  high_risk_students: Array<any>;
  repeat_offenders?: Array<any>;
  period: { days: number; from: string; to: string };
}

export interface OutcomesReport {
  total_subjects?: number;
  kpis?: {
    campus_avg_grade?: {
      value: number;
      unit: string;
      delta: number;
      is_positive_good: boolean;
      subtitle: string;
      sparkline: number[];
    };
    concept_mastery_rate?: {
      value: number;
      unit: string;
      delta: number;
      is_positive_good: boolean;
      subtitle: string;
      sparkline: number[];
    };
    curriculum_completion?: {
      value: number;
      unit: string;
      delta: number;
      is_positive_good: boolean;
      subtitle: string;
      sparkline: number[];
    };
  };
  trend?: Array<{
    date: string;
    avg_grade: number;
    mastery_rate: number;
    completion_rate: number;
  }>;
  distribution?: {
    total_students: number;
    tiers: Array<{
      name: string;
      range: string;
      count: number;
      percentage: number;
      color: string;
    }>;
  };
  subjects: Array<{
    subject_id: string;
    subject_name: string;
    code: string;
    department_name: string;
    enrolled_count: number;
    completion_rate: number;
    avg_grade: number;
    mastery_rate: number;
    difficulty_index: number;
    trend?: number[];
    grade_distribution?: Record<string, number>;
  }>;
  summary: {
    campus_avg_grade: number;
    campus_mastery_rate: number;
    campus_completion_rate: number;
  };
  period?: { days: number; from: string; to: string };
}

export interface Student360Data {
  student: {
    id: string;
    full_name: string;
    email: string;
    roll_number: string;
    department_id?: string | null;
    department_name: string;
    section_id?: string | null;
    section_name: string;
    batch_name?: string | null;
    academic_year?: string | null;
    year_of_study?: number | null;
    semester?: number | null;
    profile_pic_url?: string | null;
    is_active: boolean;
    created_at?: string | null;
  };
  kpis: {
    current_mastery: number | null;
    institution_rank: number | null;
    total_institution_students: number;
    platform_rank: number | null;
    total_platform_students: number;
    completion_pct: number;
    completed_count: number;
    total_assigned: number;
    grade_avg: number | null;
    attendance_rate: number | null;
    focus_avg: number | null;
  };
  risk: {
    risk_score: number | null;
    risk_band: 'critical' | 'high' | 'watch' | 'ok';
    is_at_risk: boolean;
    primary_reason: string;
    risk_contributions: Record<string, number | null>;
    components?: Record<string, number | null>;
    weights?: Record<string, number>;
    coverage?: number;
    factors_used?: string[];
    factors_missing?: string[];
    primary_component?: string | null;
    risk_delta?: number | null;
    trend_arrow?: string;
  };
  metrics: Record<string, { value: number | null; sample_size: number; is_sufficient: boolean }>;
  radar: Array<{ concept: string; mastery_score: number; attempts: number; last_practiced?: string | null }>;
  grades: Array<{
    id: string;
    experiment_id?: string | null;
    exam_id?: string | null;
    title: string;
    type: string;
    subject_id?: string | null;
    subject_name?: string | null;
    final_grade: number;
    max_marks: number;
    auto_grade?: number | null;
    manual_grade?: number | null;
    viva_score?: number | null;
    quality_score?: number | null;
    hint_penalty?: number | null;
    is_passing: boolean;
    graded_at?: string | null;
  }>;
  exams?: Array<{
    id: string;
    exam_id: string;
    title: string;
    exam_type: string;
    subject_id?: string | null;
    subject_name?: string | null;
    score: number | null;
    total_points?: number | null;
    max_points?: number | null;
    pass_threshold: number;
    passed: boolean;
    status: string;
    submitted_at?: string | null;
  }>;
  subjects?: Array<{
    subject_id: string;
    subject_name: string;
    subject_code: string;
    subject_color?: string | null;
    section_id: string;
    section_name: string;
    academic_year?: string | null;
    is_current: boolean;
    instructor_name?: string | null;
    total_assigned: number;
    completed_count: number;
    completion_pct: number | null;
    avg_grade: number | null;
    exam_count: number;
    exam_avg: number | null;
    attendance_rate: number | null;
    sessions_attended: number;
    sessions_total: number;
  }>;
  academic_history?: Array<{
    section_id: string;
    section_name: string;
    batch_id?: string | null;
    batch_name?: string | null;
    program?: string | null;
    academic_year?: string | null;
    is_current: boolean;
    enrolled_at?: string | null;
    subjects: Array<{
      subject_id: string;
      subject_name: string;
      subject_code: string;
      instructor_name?: string | null;
    }>;
  }>;
  practice?: {
    total_xp: number;
    level: number;
    level_name: string;
    current_level_xp?: number;
    next_level_xp?: number | null;
    streak_days: number;
    problems_solved: number;
    easy_solved: number;
    medium_solved: number;
    hard_solved: number;
    total_submissions: number;
    accepted_submissions: number;
    acceptance_rate: number | null;
    rating?: {
      rating: number;
      global_rank?: number | null;
      global_percentile?: number | null;
      problems_solved?: number;
    } | null;
    courses: Array<{
      course_id: string;
      slug: string;
      title: string;
      difficulty: string;
      language: string;
      solved_count: number;
      attempted_count: number;
      total_exercises: number;
      completion_pct: number;
      xp_earned: number;
      last_activity_at?: string | null;
    }>;
    study_plans: Array<{
      plan_id: string;
      slug: string;
      title: string;
      difficulty_mix: string;
      solved_count: number;
      total_problems: number;
      completion_pct: number;
      started_at?: string | null;
      completed_at?: string | null;
    }>;
    badges: Array<{
      id?: string;
      badge_id: string;
      name?: string;
      description?: string;
      icon?: string;
      earned_at?: string | null;
    }>;
  };
  attendance: {
    rate: number | null;
    present_count: number;
    late_count?: number;
    partial_count?: number;
    absent_count?: number;
    total_count: number;
    records: Array<{
      session_id: string;
      session_title: string;
      subject_name?: string | null;
      scheduled_at?: string | null;
      status: string;
      joined_at?: string | null;
    }>;
  };
  integrity: {
    total_violations: number;
    sessions_monitored?: number;
    integrity_score?: number | null;
    events: Array<{ id: string; session_id: string; event_type: string; severity: string; recorded_at?: string | null; payload?: any }>;
  };
  trends: Array<{
    date: string;
    risk_score: number | null;
    grade_avg: number | null;
    mastery_avg: number | null;
    attendance_rate: number | null;
    focus_avg: number | null;
  }>;
}

export interface AnalyticsConfig {
  institution_id?: string;
  risk_weights: {
    mastery: number;
    grade: number;
    attendance: number;
    focus: number;
    consistency: number;
    freshness: number;
  };
  risk_bands: {
    critical: number;
    high: number;
    watch: number;
  };
  pass_threshold?: number;
  mastery_halflife_days: number;
  min_sample_size: number;
  updated_at?: string;
}

export interface AcademicYearCompareRow {
  id: string;
  name: string;
  year_label: string;
  is_active: boolean;
  is_current: boolean;
  is_archived: boolean;
  created_at: string | null;
  batches: number;
  sections: number;
  students: number;
  sessions: number;
  avg_score: number | null;
  pass_rate: number | null;
  attendance_rate: number | null;
  completion_rate: number | null;
  at_risk_pct: number | null;
}

export interface AcademicYearsCompareReport {
  years: AcademicYearCompareRow[];
  pass_threshold: number;
}

export interface SectionDetailReport {
  section: {
    id: string;
    name: string;
    batch_name: string | null;
    department_name: string | null;
    student_count: number;
  };
  kpis: {
    avg_score: number | null;
    lab_avg: number | null;
    exam_avg: number | null;
    lab_count: number;
    exam_count: number;
    pass_rate: number | null;
    attendance_rate: number | null;
    at_risk_count: number;
    pass_threshold: number;
  };
  subjects: Array<{
    subject_id: string;
    name: string;
    code: string;
    instructor_name: string;
    avg_score: number | null;
    pass_rate: number | null;
    graded_count: number;
  }>;
  students: Array<{
    student_id: string;
    full_name: string;
    roll_number: string;
    email: string;
    grade_avg: number | null;
    attendance_rate: number | null;
    mastery_avg: number | null;
    risk_score: number | null;
    risk_band: string;
  }>;
}

/** Feature keys toggleable via AIPolicy.features_enabled */
export const AI_FEATURES: { key: string; label: string; desc: string }[] = [
  { key: 'hint',          label: 'Progressive Hints',        desc: 'Step-by-step guidance when students get stuck' },
  { key: 'chat',          label: 'Help Chat',                desc: 'Multi-turn assistant inside the lab' },
  { key: 'code_assist',   label: 'Playground Assistant',     desc: 'Free-practice code hints & error explanations' },
  { key: 'viva_generate', label: 'Viva Question Generation', desc: 'Auto-generated questions from submitted code' },
  { key: 'viva_evaluate', label: 'Viva Answer Evaluation',   desc: 'AI scoring of viva answers' },
  { key: 'agent',         label: 'Agentic Assistant (Beta)', desc: 'Autonomous tool-using assistant — off until launched' },
];

export interface AIPolicy {
  institution_id: string;
  ai_enabled_global: boolean;
  ai_enabled_students: boolean;
  ai_enabled_instructors: boolean;
  features_enabled: Record<string, boolean>;
  daily_token_quota: number | null;
  monthly_token_quota: number | null;
  per_student_daily_quota: number | null;
  hard_stop: boolean;
  updated_at: string | null;
}

export interface ScheduledAnnouncementDto {
  title: string;
  message: string;
  target: 'all' | 'students' | 'instructors';
  send_at: string;   // ISO datetime in the future
  department_id?: string;
  batch_id?: string;
  section_id?: string;
  academic_year?: number;
}

export interface GlobalSearchHit {
  type: 'user' | 'section' | 'session';
  id: string;
  label: string;
  sub_label?: string | null;
  role?: string;
  is_active?: boolean;
  status?: string;
  scheduled_at?: string;
}

export interface GroqBudget {
  used_tokens: number;
  limit_tokens: number;
  remaining_tokens: number;
  exhausted: boolean;
  limit_source: string;
  cost_usd_today: number;
  trend_7d: Array<{ date: string; tokens: number; calls: number }>;
}

export interface AIUsageSummary {
  institution_id: string;
  window_days: number;
  summary: {
    calls: number;
    tokens: number;
    cost_usd: number;
    by_feature: Record<string, { calls: number; tokens: number }>;
    by_model: Record<string, { calls: number; tokens: number }>;
  };
  logs: Array<{
    id: string; user_id: string | null; role: string; feature: string;
    model: string; provider: string; total_tokens: number;
    estimated_cost_usd: number; success: boolean; created_at: string;
  }>;
  total: number;
  limit: number;
  offset: number;
}

export interface AgentRun {
  id: string;
  institution_id: string;
  user_id: string;
  prompt: string;
  tool_calls: Array<{ tool: string; args: Record<string, unknown>; result?: unknown; error?: string }>;
  result: string;
  total_tokens: number;
  status: 'completed' | 'pending_confirm' | 'error';
  created_at: string;
  pending_action?: { tool: string; payload: Record<string, unknown> } | null;
  answer?: string;
}

export interface CopilotChatSession {
  id: string;
  institution_id: string;
  user_id: string;
  title: string;
  mode: 'chat' | 'agent';
  is_pinned: boolean;
  message_count: number;
  last_message?: { id: string; role: string; content: string; created_at: string } | null;
  created_at: string;
  updated_at: string;
}

export interface CopilotSource {
  type: 'document' | 'web';
  filename?: string;
  page?: number;
  text?: string;
  title?: string;
  url?: string;
  snippet?: string;
}

export interface CopilotChatMessage {
  id: string;
  session_id: string;
  role: 'user' | 'assistant' | 'system';
  content: string;
  mode: 'chat' | 'agent';
  tool_calls?: Array<{ tool: string; args: Record<string, unknown>; result?: unknown; error?: string }>;
  pending_action?: Record<string, any> | null;
  sources?: CopilotSource[];
  total_tokens?: number;
  created_at: string;
  applied?: boolean;
}

export interface CopilotDocument {
  id: string;
  institution_id: string;
  uploaded_by: string;
  filename: string;
  file_size: number;
  page_count: number;
  chunk_count: number;
  status: string;
  created_at: string;
}

export interface CopilotMessageResponse {
  session_id: string;
  session_title: string;
  user_message: CopilotChatMessage;
  assistant_message: CopilotChatMessage;
  pending_action?: Record<string, any> | null;
  sources?: CopilotSource[];
  run_id?: string;
}

export interface AuditLog {
  id: string;
  action: string;
  target_type: string;
  target_id: string;
  detail: string;
  created_at: string;
  actor_id: string;
  actor_name?: string;
  actor_email?: string;
  actor_role?: string;
  module?: string;
  ip_address?: string;
  severity?: 'low' | 'medium' | 'high' | string;
}

export interface AuditLogPage {
  logs: AuditLog[];
  total: number;
  page?: number;
  per_page?: number;
  total_pages?: number;
  limit?: number;
  offset?: number;
  days?: number;
  // The backend nests the dropdown choices under `filters` — the old flat
  // keys never existed in the response, so dropdowns silently stayed empty.
  filters?: {
    users?: Array<{ id: string; name: string; email?: string; role?: string }>;
    modules?: string[];
    actions?: string[];
    severities?: string[];
  };
}

export interface AuditLogStats {
  kpis: {
    total_events: number;
    total_events_change: string;
    active_users: number;
    active_users_subtitle: string;
    modules_affected: number;
    modules_subtitle: string;
    critical_events: number;
    critical_events_badge: string;
  };
  activity_overview: Array<{
    date: string;
    day: string | number;
    count: number;
  }>;
  events_by_module: Array<{
    module: string;
    count: number;
    color: string;
    percent?: number;
  }>;
  recent_critical_events: Array<{
    id: string;
    title: string;
    actor: string;
    actor_id?: string;
    created_at: string;
    formatted_time: string;
    module: string;
    detail: string;
    ip_address?: string;
  }>;
  quick_insights: {
    most_active_user: { name: string; count: number };
    most_common_action: { action: string; count: number };
    peak_activity_time: { range: string };
    top_module: { module: string; count: number };
  };
}

export interface AuditLogFilterParams {
  user_id?: string;
  module?: string;
  action?: string;
  severity?: string;
  q?: string;
  from?: string;
  to?: string;
  page?: number;
  per_page?: number;
  days?: number;
  limit?: number;
  offset?: number;
}

export interface UserProfileData {
  id: string;
  email: string;
  full_name: string;
  first_name?: string;
  last_name?: string;
  role: string;
  role_display?: string;
  phone?: string;
  location?: string;
  profile_pic_url?: string;
  bio?: string;
  timezone?: string;
  language?: string;
  two_factor_enabled: boolean;
  is_active: boolean;
  created_at?: string;
  last_login?: string;
}

export interface InstitutionProfileResponse {
  user: UserProfileData;
  institution: {
    id: string;
    name: string;
    code: string;
    plan: string;
    plan_display: string;
    email_domain?: string;
    website?: string;
  };
  security: {
    two_factor_enabled: boolean;
    active_sessions_count: number;
    current_session: {
      ip_address: string;
      device: string;
      last_active: string;
    };
  };
}

export interface UpdateProfilePayload {
  full_name?: string;
  phone?: string;
  bio?: string;
  timezone?: string;
  language?: string;
  profile_pic_url?: string;
}

export interface NotificationChannelConfig {
  email: boolean;
  in_app: boolean;
  sms: boolean;
  push: boolean;
}

export interface NotificationEventItem {
  id: string;
  title: string;
  description: string;
  enabled: boolean;
  email: boolean;
  in_app: boolean;
  sms: boolean;
  push: boolean;
}

export interface NotificationCategoryConfig {
  id: string;
  title: string;
  subtitle: string;
  icon?: string;
  events: NotificationEventItem[];
}

export interface RecentNotificationItem {
  id: string;
  title: string;
  message: string;
  type: string;
  is_read: boolean;
  created_at?: string;
  relative_time: string;
}

export interface NotificationSettingsResponse {
  channels: NotificationChannelConfig;
  categories: Record<string, NotificationCategoryConfig>;
  recent_notifications: RecentNotificationItem[];
}

export interface BillingPlanInfo {
  id: string;
  name: string;
  description: string;
  status: string;
  price: number;
  currency: string;
  billing_cycle: 'monthly' | 'yearly';
  next_billing_date: string;
  auto_renewal: boolean;
}

export interface PlanUsageMetric {
  used: number;
  limit: number;
  percent: number;
}

export interface PlanUsageBreakdown {
  resets_on: string;
  students: PlanUsageMetric;
  instructors: PlanUsageMetric;
  subjects: PlanUsageMetric;
  ai_tokens?: PlanUsageMetric;
}

export interface BillingContactInfo {
  institution_name: string;
  billing_email: string;
  contact_person: string;
  phone: string;
  address: string;
}

export interface PaymentMethodItem {
  id: string;
  institution_id: string;
  card_brand: string;
  brand: string;
  last4: string;
  exp_month: number;
  exp_year: number;
  expiry: string;
  cardholder_name: string;
  is_default: boolean;
}

export interface InvoiceItem {
  id: string;
  institution_id: string;
  invoice_number: string;
  amount: number;
  amount_formatted: string;
  currency: string;
  plan: string;
  billing_date?: string;
  date: string;
  status: 'paid' | 'pending' | 'failed' | string;
  payment_method: string;
  items?: Array<{ description: string; amount?: number; quantity?: number; unit_price?: number; total?: number }>;
}

export interface PlanCatalogItem {
  key: string;
  name: string;
  subtitle: string;
  price_monthly: number | null;
  price_yearly: number | null;
  price_label?: string;
  popular: boolean;
  features: string[];
}

export interface PlanChangeRequestItem {
  id: string;
  institution_id: string;
  institution_name?: string | null;
  requested_by?: string | null;
  requester_name?: string | null;
  current_plan: string;
  requested_plan: string;
  billing_cycle: string;
  notes: string;
  status: 'pending' | 'approved' | 'rejected' | 'cancelled' | string;
  review_note?: string;
  decided_at?: string | null;
  created_at?: string | null;
}

export interface PlanHistoryItem {
  id: string;
  date: string;
  action: string;
  details: string;
  status: string;
}

export interface BillingOverviewResponse {
  plan: BillingPlanInfo & {
    price_monthly?: number | null;
    price_yearly?: number | null;
    price_label?: string | null;
    groq_daily_limit?: number;
  };
  usage: PlanUsageBreakdown;
  billing_info: BillingContactInfo;
  payment_methods: PaymentMethodItem[];
  recent_invoices: InvoiceItem[];
  plans_catalog: PlanCatalogItem[];
  plan_requests?: PlanChangeRequestItem[];
  pending_requests?: PlanChangeRequestItem[];
  plan_history?: PlanHistoryItem[];
}

export interface HelpTopicItem {
  id: string;
  title: string;
  description: string;
  icon: string;
  article_count: number;
}

export interface FAQItem {
  id: string;
  category: string;
  category_title: string;
  question: string;
  answer: string;
  helpful_count: number;
  unhelpful_count: number;
  is_published: boolean;
  order: number;
  tags: string[];
  created_at?: string;
}

export interface SupportInfo {
  live_chat: {
    available: boolean;
    status: string;
  };
  email: string;
  support_hours: string;
  avg_response_time: string;
}

export interface HelpfulResourceItem {
  id: string;
  title: string;
  description: string;
  icon: string;
  link: string;
}

export interface InAppAlertPreferences {
  support_updates: boolean;
  billing_alerts: boolean;
  environment_updates: boolean;
  session_alerts: boolean;
  announcements: boolean;
  security_alerts: boolean;
}

export interface SupportTicketReplyItem {
  id: string;
  ticket_id: string;
  sender_id: string;
  sender_role: 'institution_admin' | 'platform_admin' | string;
  sender_name: string;
  body: string;
  is_internal: boolean;
  created_at: string | null;
  formatted_date: string;
}

export interface SupportTicketItem {
  id: string;
  ticket_number: string;
  institution_id: string;
  user_id: string;
  assigned_to_user_id?: string | null;
  created_by_name?: string;
  subject: string;
  category: string;
  priority: string;
  message: string;
  status: string;
  resolution_note?: string | null;
  resolved_at?: string | null;
  created_at?: string | null;
  updated_at?: string | null;
  formatted_date: string;
  reply_count?: number;
  replies?: SupportTicketReplyItem[];
}

export interface SupportTicketCounts {
  all: number;
  open: number;
  in_progress: number;
  resolved: number;
  closed: number;
}

export interface HelpOverviewResponse {
  topics: HelpTopicItem[];
  popular_searches: string[];
  support_info: SupportInfo;
  resources: HelpfulResourceItem[];
  faqs: FAQItem[];
}

export interface CreateTicketPayload {
  subject: string;
  category?: string;
  priority?: string;
  message: string;
}

// ── AI Usage & Governance Types ──────────────────────────────────────────────

export interface AIKpiMetric {
  value: string;
  raw?: number;
  change?: string;
  sub?: string;
  percent?: number;
}

export interface AIUsageTrendPoint {
  date: string;
  label: string;
  calls: number;
  unique_users: number;
}

export interface AIFeatureBreakdownItem {
  feature: string;
  percent: number;
  calls: number;
  color: string;
}

export interface AIGovernanceConfig {
  ai_master_switch: boolean;
  allow_students: boolean;
  allow_instructors: boolean;
  content_safety_filter: boolean;
  data_retention: boolean;
}

export interface AITopUserItem {
  rank: number;
  id?: string;
  name: string;
  email: string;
  role: string;
  department: string;
  calls: number;
  tokens: string;
  tokens_raw?: number;
  est_cost: string;
  last_used: string;
}

export interface AIQuotaUsageSummary {
  institution: { used_formatted: string; limit_formatted: string; percent: number };
  student_avg: { used_formatted: string; limit_formatted: string; percent: number };
  instructor_avg: { used_formatted: string; limit_formatted: string; percent: number };
}

export interface AIDepartmentUsageItem {
  name: string;
  percent: number;
  color: string;
}

export interface AIRecentActivityItem {
  id: string;
  type: string;
  title: string;
  user: string;
  time: string;
  color: string;
}

export interface AIOverviewResponse {
  kpis: {
    total_calls: AIKpiMetric;
    active_users: AIKpiMetric;
    total_tokens: AIKpiMetric;
    estimated_cost: AIKpiMetric;
    blocked_requests: AIKpiMetric;
  };
  trend: AIUsageTrendPoint[];
  feature_breakdown: AIFeatureBreakdownItem[];
  governance: AIGovernanceConfig;
  top_users: AITopUserItem[];
  quota_usage: AIQuotaUsageSummary;
  department_usage: AIDepartmentUsageItem[];
  recent_activity: AIRecentActivityItem[];
}

export interface AIUserUsageItem {
  index: number;
  id: string;
  name: string;
  email: string;
  role: string;
  department: string;
  total_calls: number;
  tokens_used: string;
  tokens_used_raw: number;
  est_cost: string;
  last_active: string;
  quota_percent: number;
  status: 'Active' | 'Warning' | 'Blocked';
}

export interface AIUserUsageResponse {
  kpis: {
    total_users: number;
    active_users: number;
    total_api_calls: string;
    total_tokens_used: string;
    estimated_cost: string;
  };
  users: AIUserUsageItem[];
  total: number;
  page: number;
  per_page: number;
  total_pages: number;
}

export interface AIQuotaItem {
  index: number;
  id: string;
  user_id: string;
  name: string;
  email: string;
  role: string;
  department: string;
  current_usage: string;
  current_usage_raw: number;
  allocated_quota: string;
  allocated_quota_raw: number;
  remaining: string;
  usage_percent: number;
  reset_date: string;
  status: 'Active' | 'Warning' | 'Blocked';
}

export interface AIQuotaDistributionItem {
  role: string;
  percent: number;
  amount: string;
  tokens: number;
  color: string;
}

export interface AIQuotasResponse {
  kpis: {
    institution_quota: AIKpiMetric;
    total_allocated: AIKpiMetric;
    remaining_quota: AIKpiMetric;
    active_users: AIKpiMetric;
  };
  distribution: AIQuotaDistributionItem[];
  trend: Array<{ label: string; used_tokens: number; allocated_tokens: number }>;
  user_quotas: AIQuotaItem[];
}

export interface AIFeatureItem {
  id: string;
  feature_id: string;
  name: string;
  category: string;
  description: string;
  enabled: boolean;
  available_roles: string[];
  default_model: string;
  rate_limit_per_hour: number;
  cost_per_1k: number;
  supported_content: string;
  enabled_since: string;
}

export interface AIFeaturesResponse {
  kpis: {
    total_features: number;
    enabled_features: number;
    disabled_features: number;
    role_configurations: number;
  };
  features: AIFeatureItem[];
}

export interface SecurityEventItem {
  id: string;
  user_id?: string;
  user_name: string;
  event_type: string;
  title: string;
  ip_address: string;
  location: string;
  severity: 'low' | 'medium' | 'high' | 'critical';
  details: string;
  created_at: string;
  formatted_time: string;
}

export interface ComplianceFrameworkItem {
  id: string;
  name: string;
  title: string;
  status: string;
}

export interface AISecurityOverviewResponse {
  kpis: {
    security_score: AIKpiMetric;
    active_users: AIKpiMetric;
    security_alerts: AIKpiMetric;
    compliance_status: AIKpiMetric;
  };
  trend: Array<{ label: string; successful_logins: number; failed_logins: number; policy_violations: number }>;
  locations: Array<{ country: string; percent: number; users: number; color: string }>;
  recent_events: SecurityEventItem[];
  compliance_frameworks: ComplianceFrameworkItem[];
  data_retention: Record<string, string>;
}

export interface AILogItem {
  id: string;
  request_id: string;
  timestamp: string;
  user_name: string;
  user_email: string;
  role: string;
  event_type: string;
  feature: string;
  model: string;
  tokens: number;
  input_tokens: number;
  output_tokens: number;
  status: 'Success' | 'Blocked' | 'Failed';
  response_time: string;
  ip_address: string;
  location: string;
  prompt: string;
  response: string;
}

export interface AILogsResponse {
  kpis: {
    total_logs: AIKpiMetric;
    unique_users: AIKpiMetric;
    total_tokens: AIKpiMetric;
    failed_requests: AIKpiMetric;
  };
  activity_trend: Array<{
    date: string;
    label: string;
    total_requests: number;
    successful: number;
    failed: number;
    avg_response_time: number;
  }>;
  event_type_breakdown: Array<{
    name: string;
    percent: number;
    color: string;
  }>;
  logs: AILogItem[];
  total: number;
  page: number;
  per_page: number;
  total_pages: number;
}

export interface RecurringPlan {
  id: string;
  institution_id: string;
  name: string;
  description?: string;
  department_id?: string;
  department_name?: string;
  department_code?: string;
  batch_id?: string;
  batch_name?: string;
  academic_year_id?: string;
  academic_year_label?: string;
  sections: Array<string | { id?: string; name: string }>;
  subjects: Array<{ id?: string; name: string; code?: string }>;
  subject_count: number;
  schedule_days: string[];
  schedule_display: string;
  start_time: string;
  raw_start_time?: string;
  duration_minutes: number;
  start_date: string;
  end_date: string;
  date_range_display: string;
  room?: string;
  instructor_id?: string;
  instructor_name?: string;
  status: 'active' | 'draft' | 'paused';
  sessions_generated_count: number;
  created_at?: string;
  updated_at?: string;
}

export interface PlannerStats {
  total_plans: number;
  active_plans: number;
  sessions_generated: number;
  sections_covered: number;
  conflict_rate: number;
  on_track_pct: number;
}

export interface PlanTemplate {
  id: string;
  name: string;
  description: string;
  department_name: string;
  schedule_days: string[];
  start_time: string;
  duration_minutes: number;
  subjects_suggested: string[];
  sections_suggested: string[];
}

export interface PlanConflict {
  has_conflicts: boolean;
  conflict_count: number;
  conflicts: Array<{
    date: string;
    section_name?: string;
    instructor_name?: string;
    reason: string;
  }>;
  on_track_pct: number;
  message: string;
}

export interface PlanUsage {
  plan: string;
  students: { used: number; limit: number; remaining: number; percent: number };
  instructors: { used: number; limit: number | null };
  subjects: number;
}

export interface NotificationPrefs {
  email_sessions: boolean;
  email_announcements: boolean;
  email_user_activity: boolean;
  email_weekly_digest: boolean;
  push_sessions: boolean;
  push_announcements: boolean;
}

export interface DashboardActivity {
  days: Array<{ date: string; label: string; sessions: number; submissions: number; total: number }>;
  total_week: number;
  delta_pct: number;
}

export interface SystemHealth {
  components: Array<{ label: string; status: string; ok: boolean }>;
  all_ok: boolean;
  maintenance: boolean;
}

export interface ScheduleSessionDto {
  title: string;
  section_id?: string;
  section_ids?: string[];
  subject_id: string;
  scheduled_at: string;
  duration_minutes: number;
  instructor_id?: string;
}

export interface BulkScheduleDto {
  section_id: string;
  subject_id: string;
  instructor_id?: string;
  title_prefix: string;
  day_of_week: number; // 0=Mon … 6=Sun
  start_time: string;  // HH:MM (24-h)
  start_date: string;  // YYYY-MM-DD
  end_date: string;    // YYYY-MM-DD
  duration_minutes: number;
}

export interface BulkScheduleConflict {
  date: string;
  time: string;
  reason: string;
}

export interface BulkScheduleResult {
  created: SessionEnriched[];
  conflicts: BulkScheduleConflict[];
  created_count: number;
  skipped_count: number;
  warnings?: string[];
  message?: string;
}

export interface SessionEnriched {
  id: string;
  title?: string;
  status: string;
  scheduled_at: string;
  started_at?: string;
  ended_at?: string;
  duration_minutes: number;
  instructor_id?: string;
  instructor_name?: string;
  instructor_email?: string;
  subject_name?: string;
  subject_code?: string;
  section_name?: string;
  section_id?: string;
  student_count?: number;
  batch_name?: string;
  batch_id?: string;
  program?: string;
  academic_year_label?: string;
  department_code?: string;
  department_name?: string;
  students_online_count?: number;
  students_total_count?: number;
  students_online_percent?: number;
  elapsed_minutes?: number;
  room?: string;
  color?: string;
  clean_title?: string;
  topic?: string;
  attendance_attended?: number;
  attendance_total?: number;
  attendance_percent?: number;
  notes?: string;
  resources?: Array<{ name: string; type: string; size: string; url?: string }>;
  is_recurring_projection?: boolean;
}

export interface LiveSessionsSummary {
  total_live_sessions: number;
  total_students_online: number;
  total_students_enrolled: number;
  students_online_percent: number;
  active_instructors_count: number;
  total_duration_today_hours: number;
}

export interface LiveActivityItem {
  id: string;
  event_type: string;
  event_label: string;
  time: string;
  timestamp: string;
  session_name: string;
  details: string;
}

export interface LiveSessionsResponse {
  live_sessions: SessionEnriched[];
  count: number;
  summary: LiveSessionsSummary;
  recent_activity: LiveActivityItem[];
}

export interface LiveRosterStudent {
  student_id: string;
  name: string;
  email: string;
  roll_number?: string;
  status: string;
  is_online: boolean;
  joined_at?: string;
  left_at?: string;
  reconnect_count?: number;
}

export interface LiveRosterResponse {
  session_id: string;
  session_title: string;
  students: LiveRosterStudent[];
  total_enrolled: number;
  total_online: number;
}

export interface CreateLiveSessionDto {
  title: string;
  section_id?: string;
  section_ids?: string[];
  subject_id: string;
  instructor_id?: string;
  scheduled_at?: string;
  duration_minutes: number;
  room?: string;
  start_immediately?: boolean;
}

export interface SectionSubjectDetail {
  id: string;
  section_id: string;
  section_name?: string | null;
  subject_id: string;
  subject_name: string;
  subject_code?: string;
  instructor_id: string;
  instructor_name: string;
  instructor_email?: string | null;
  co_instructor_id?: string | null;
  co_instructor_name?: string | null;
}

export interface AcademicStructureResponse {
  years: AcademicYear[];
  batches: Batch[];
  sections: Section[];
  subjects: Subject[];
  departments: Department[];
  assignments: SectionSubjectDetail[];
  instructors: InstitutionUser[];
  stats: {
    total_students: number;
    total_enrolled_students?: number;
    total_instructors: number;
    total_sections: number;
    total_batches: number;
    total_subjects: number;
  };
}

export interface UserDetail extends InstitutionUser {
  sections: Array<{
    section_id: string;
    section_name: string;
    batch_name: string;
    year_label: string;
  }>;
  subjects?: Array<{
    subject_name: string;
    subject_code?: string;
    instructor_name?: string;
  }>;
}

export interface UserEnrolment {
  section_id: string;
  section_name: string;
  batch_id: string;
  batch_name?: string | null;
  program?: string | null;
  enrolled_at?: string | null;
}

export interface UserRecord {
  user: InstitutionUser & { department_name?: string | null };
  enrolments: UserEnrolment[];
  teaching: SectionSubjectDetail[];
  metrics?: {
    sessions_attended: number;
    experiments_count: number;
    current_grade: string;
    attendance_rate: number;
  };
}

// ── Institution Service ────────────────────────────────────────────────────────

export const institutionService = {

  // ── Dashboard ────────────────────────────────────────────────────────────────

  async getDashboard(departmentId?: string): Promise<InstitutionDashboard> {
    const { data } = await apiClient.get<InstitutionDashboard>('/institution/dashboard', {
      params: departmentId ? { department_id: departmentId } : undefined,
    });
    return data;
  },

  // ── User Management ───────────────────────────────────────────────────────────

  async listUsersWithStats(params?: { role?: string; department_id?: string; status?: string; q?: string; page?: number; per_page?: number }): Promise<{ users: InstitutionUser[]; total: number; page?: number; pages?: number; per_page?: number; stats?: UserStats }> {
    const { data } = await apiClient.get<{ users: InstitutionUser[]; total: number; page?: number; pages?: number; per_page?: number; stats?: UserStats }>('/institution/users', { params });
    return data;
  },

  // params.q searches full_name, email, roll_number, and staff_id
  async listUsers(params?: { role?: string; department_id?: string; status?: string; q?: string }): Promise<InstitutionUser[]> {
    const { data } = await apiClient.get<{ users: InstitutionUser[] }>('/institution/users', { params });
    return data.users;
  },

  async getUser(userId: string): Promise<UserRecord> {
    const { data } = await apiClient.get<UserRecord>(`/institution/users/${userId}`);
    return data;
  },

  async createUser(dto: CreateUserDto): Promise<CreateUserResponse> {
    const { data } = await apiClient.post<CreateUserResponse>('/institution/users', dto);
    return data;
  },

  async updateUser(userId: string, dto: UpdateUserDto): Promise<InstitutionUser> {
    const { data } = await apiClient.patch<{ user: InstitutionUser }>(`/institution/users/${userId}`, dto);
    return data.user;
  },

  async changeUserRole(userId: string, role: 'student' | 'instructor' | 'institution_admin'): Promise<InstitutionUser> {
    const { data } = await apiClient.patch<{ user: InstitutionUser }>(`/institution/users/${userId}/role`, { role });
    return data.user;
  },

  async deleteUser(userId: string): Promise<{ message: string }> {
    const { data } = await apiClient.delete(`/institution/users/${userId}`);
    return data;
  },

  async toggleUserActive(userId: string): Promise<{ is_active: boolean }> {
    const { data } = await apiClient.patch(`/institution/users/${userId}/toggle-active`);
    return data;
  },

  async resetUserPassword(userId: string, newPassword?: string, mustChangePassword = true): Promise<{ message: string; user_id: string; new_password?: string; temp_password?: string; force_logout_applied?: boolean }> {
    const { data } = await apiClient.post(`/institution/users/${userId}/reset-password`, {
      new_password: newPassword || undefined,
      must_change_password: mustChangePassword,
    });
    return data;
  },

  // ── Departments ────────────────────────────────────────────────────────────

  async listDepartments(): Promise<Department[]> {
    const { data } = await apiClient.get<{ departments: Department[] }>('/institution/departments');
    return data.departments;
  },

  async createDepartment(dto: { name: string; code?: string; description?: string; color?: string; is_active?: boolean }): Promise<Department> {
    const { data } = await apiClient.post<{ department: Department }>('/institution/departments', dto);
    return data.department;
  },

  async updateDepartment(deptId: string, dto: { name?: string; code?: string; description?: string; color?: string; is_active?: boolean }): Promise<Department> {
    const { data } = await apiClient.patch<{ department: Department }>(`/institution/departments/${deptId}`, dto);
    return data.department;
  },

  async deleteDepartment(deptId: string): Promise<{ message: string }> {
    const { data } = await apiClient.delete(`/institution/departments/${deptId}`);
    return data;
  },

  // ── Section update/delete (create + list already exist below) ──────────────

  async updateSection(sectionId: string, dto: { name?: string; section_code?: string; max_students?: number; is_active?: boolean; batch_id?: string; class_teacher_id?: string | null }): Promise<Section> {
    const { data } = await apiClient.patch<{ section: Section }>(`/institution/sections/${sectionId}`, dto);
    return data.section;
  },

  async deleteSection(sectionId: string): Promise<{ message: string }> {
    const { data } = await apiClient.delete(`/institution/sections/${sectionId}`);
    return data;
  },

  async forceLogoutUser(userId: string): Promise<void> {
    await apiClient.post(`/institution/users/${userId}/force-logout`);
  },

  async bulkUploadUsers(file: File): Promise<BulkUploadResponse> {
    const form = new FormData();
    form.append('file', file);
    const { data } = await apiClient.post<BulkUploadResponse>('/institution/users/bulk-upload', form, {
      headers: { 'Content-Type': 'multipart/form-data' },
    });
    return data;
  },

  async getJobStatus(jobId: string): Promise<any> {
    const { data } = await apiClient.get('/institution/jobs/' + encodeURIComponent(jobId));
    return data;
  },

  // ── Academic Structure ────────────────────────────────────────────────────────

  _academicCache: null as { data: AcademicStructureResponse; timestamp: number } | null,

  async getAcademicStructure(forceFresh = false): Promise<AcademicStructureResponse> {
    const now = Date.now();
    if (!forceFresh && this._academicCache && (now - this._academicCache.timestamp < 30000)) {
      return this._academicCache.data;
    }
    const { data } = await apiClient.get<AcademicStructureResponse>('/institution/academic/structure');
    this._academicCache = { data, timestamp: now };
    return data;
  },

  invalidateAcademicCache() {
    this._academicCache = null;
  },

  async getAcademicYears(): Promise<AcademicYear[]> {
    const { data } = await apiClient.get<{ years: AcademicYear[] }>('/institution/academic-years');
    return data.years;
  },

  async createAcademicYear(payload: string | { year_label: string; is_active?: boolean; create_batch?: boolean; batch_name?: string; program?: string; total_sections?: number; max_students?: number }): Promise<AcademicYear> {
    const body = typeof payload === 'string' ? { year_label: payload } : payload;
    const { data } = await apiClient.post<{ year: AcademicYear }>('/institution/academic-years', body);
    return data.year;
  },

  async getBatches(yearId?: string): Promise<Batch[]> {
    const { data } = await apiClient.get<{ batches: Batch[] }>('/institution/batches', {
      params: yearId ? { year_id: yearId } : {},
    });
    return data.batches;
  },

  async createBatch(dto: { year_id: string; name: string; program?: string; department_id?: string | null; total_sections?: number; max_students?: number }): Promise<Batch> {
    const { data } = await apiClient.post<{ batch: Batch }>('/institution/batches', dto);
    return data.batch;
  },

  async getSections(batchId?: string): Promise<Section[]> {
    const { data } = await apiClient.get<{ sections: Section[] }>('/institution/sections', {
      params: batchId ? { batch_id: batchId } : {},
    });
    return data.sections;
  },

  async createSection(dto: { batch_id: string; name: string; section_code?: string; max_students?: number; is_active?: boolean; class_teacher_id?: string | null }): Promise<Section> {
    const { data } = await apiClient.post<{ section: Section }>('/institution/sections', dto);
    return data.section;
  },

  async enrollStudents(sectionId: string, studentIds: string[]): Promise<{ enrolled: number; rejected?: string[] }> {
    const { data } = await apiClient.post(`/institution/sections/${sectionId}/enroll`, { student_ids: studentIds });
    return data;
  },

  // ── Subjects ──────────────────────────────────────────────────────────────────

  async getSubjects(params?: { department_id?: string; is_active?: boolean }): Promise<Subject[]> {
    const { data } = await apiClient.get<{ subjects: Subject[] }>('/institution/subjects', { params });
    return data.subjects;
  },

  async createSubject(dto: { name: string; code?: string; description?: string; total_marks?: number; icon?: string; color?: string; department_id?: string; subject_type?: string; is_active?: boolean }): Promise<Subject> {
    const { data } = await apiClient.post<{ subject: Subject }>('/institution/subjects', dto);
    return data.subject;
  },

  async getEnvironments(): Promise<{ environments: Array<{ id: string; name: string; display_name: string; docker_image: string; build_status: string; is_platform_default: boolean; institution_id: string | null; pip_packages: string[]; apt_packages: string[] }>; runtime_supported: boolean; notice: string }> {
    const { data } = await apiClient.get('/institution/environments');
    return data;
  },
  async requestEnvironmentProfile(payload: { name: string; display_name: string; docker_image: string; pip_packages: string[]; apt_packages: string[] }) {
    const { data } = await apiClient.post('/institution/environments', payload);
    return data;
  },

  async assignSubjectToSection(dto: {
    section_id: string;
    subject_id: string;
    instructor_id: string;
  }): Promise<void> {
    await apiClient.post('/institution/section-subjects', dto);
  },

  // ── Analytics ─────────────────────────────────────────────────────────────────

  async getAnalyticsOverview(params?: { days?: number; academic_year_id?: string; department_id?: string; section_id?: string; batch_id?: string; subject_id?: string; compare?: boolean; from?: string; to?: string } | number): Promise<AnalyticsOverview> {
    const queryParams = typeof params === 'number' ? { days: params } : (params || { days: 30 });
    const resp = await apiClient.get('/institution/analytics/overview', { params: queryParams });
    return resp.data as AnalyticsOverview;
  },

  async getAtRiskStudents(params?: { threshold?: number; days?: number; band?: string; academic_year_id?: string; department_id?: string; section_id?: string; batch_id?: string } | number): Promise<AtRiskStudent[]> {
    const queryParams = typeof params === 'number' ? { threshold: params } : (params || {});
    const { data } = await apiClient.get<{ at_risk_students: AtRiskStudent[] }>(
      '/institution/analytics/students-at-risk',
      { params: queryParams },
    );
    return data.at_risk_students;
  },

  async getSectionComparison(params?: { days?: number; from?: string; to?: string; academic_year_id?: string; department_id?: string; batch_id?: string }): Promise<SectionComparison[]> {
    const { data } = await apiClient.get<{ sections: SectionComparison[] }>(
      '/institution/analytics/section-comparison',
      { params },
    );
    return data.sections;
  },

  async getAnalyticsAttendance(params?: {
    days?: number;
    from?: string;
    to?: string;
    academic_year_id?: string; department_id?: string;
    section_id?: string;
    batch_id?: string;
    subject_id?: string;
    compare?: boolean;
  }): Promise<AttendanceReport> {
    const { data } = await apiClient.get<AttendanceReport>('/institution/analytics/attendance', { params });
    return data;
  },

  async getAnalyticsGrades(params?: {
    days?: number;
    from?: string;
    to?: string;
    academic_year_id?: string; department_id?: string;
    section_id?: string;
    batch_id?: string;
    subject_id?: string;
    granularity?: string;
    compare?: boolean;
  }): Promise<GradeDistribution> {
    const { data } = await apiClient.get<GradeDistribution>('/institution/analytics/grades', { params });
    return data;
  },

  async getAnalyticsExperiments(params?: { academic_year_id?: string; days?: number; from?: string; to?: string }): Promise<ExperimentUsage> {
    const { data } = await apiClient.get<ExperimentUsage>('/institution/analytics/experiment-usage', { params });
    return data;
  },

  async getAnalyticsTrends(params?: { grain?: string; days?: number; academic_year_id?: string; department_id?: string; section_id?: string; batch_id?: string; subject_id?: string; weeks?: number; from?: string; to?: string }): Promise<AnalyticsTrend> {
    const { data } = await apiClient.get<AnalyticsTrend>('/institution/analytics/trends', { params });
    return data;
  },

  async getAnalyticsInstructors(params?: {
    days?: number;
    academic_year_id?: string; department_id?: string;
    section_id?: string;
    batch_id?: string;
    subject_id?: string;
    compare?: boolean;
    from?: string;
    to?: string;
  }): Promise<InstructorsReport> {
    const { data } = await apiClient.get<InstructorsReport>('/institution/analytics/instructors', { params });
    return data;
  },

  async getAnalyticsProctoring(params?: { days?: number; session_id?: string; student_id?: string }): Promise<ProctoringReport> {
    const { data } = await apiClient.get<ProctoringReport>('/institution/analytics/proctoring', { params });
    return data;
  },

  async getAnalyticsEngagement(params?: {
    days?: number;
    from?: string;
    to?: string;
    academic_year_id?: string; department_id?: string;
    section_id?: string;
    batch_id?: string;
    subject_id?: string;
    compare?: boolean;
  }): Promise<EngagementReport> {
    const { data } = await apiClient.get<EngagementReport>('/institution/analytics/engagement', { params });
    return data;
  },

  async getAnalyticsAIUsage(params?: {
    days?: number;
    academic_year_id?: string; department_id?: string;
    section_id?: string;
    batch_id?: string;
    subject_id?: string;
    compare?: boolean;
  }): Promise<AIUsageReport> {
    const { data } = await apiClient.get<AIUsageReport>('/institution/analytics/ai-usage', { params }).catch(() => ({
      data: { total_calls: 0, total_tokens: 0, by_feature: {}, top_consumers: [], period: { from: '', to: '' } },
    }));
    return data as AIUsageReport;
  },

  async getRiskOverview(params?: { days?: number; academic_year_id?: string; department_id?: string; section_id?: string; batch_id?: string; subject_id?: string; threshold?: number }): Promise<RiskOverviewReport> {
    const { data } = await apiClient.get<RiskOverviewReport>('/institution/analytics/risk/overview', { params });
    return data;
  },

  async getRiskTrends(params?: { weeks?: number; academic_year_id?: string; department_id?: string; section_id?: string; batch_id?: string }): Promise<RiskTrendsReport> {
    const { data } = await apiClient.get<RiskTrendsReport>('/institution/analytics/risk/trends', { params });
    return data;
  },

  async getFunnel(params?: { days?: number; academic_year_id?: string; department_id?: string; section_id?: string; batch_id?: string; subject_id?: string }): Promise<FunnelReport> {
    const { data } = await apiClient.get<FunnelReport>('/institution/analytics/funnel', { params });
    return data;
  },

  async getBenchmark(params?: { entity_type?: string; days?: number; academic_year_id?: string; department_id?: string; batch_id?: string }): Promise<BenchmarkReport> {
    const { data } = await apiClient.get<BenchmarkReport>('/institution/analytics/benchmark', { params });
    return data;
  },

  async getIntegrity(params?: { days?: number; academic_year_id?: string; department_id?: string; section_id?: string; batch_id?: string }): Promise<IntegrityReport> {
    const { data } = await apiClient.get<IntegrityReport>('/institution/analytics/integrity', { params });
    return data;
  },

  async getOutcomes(params?: {
    academic_year_id?: string;
    department_id?: string;
    dept?: string;
    section?: string;
    batch?: string;
    range?: number;
  }): Promise<OutcomesReport> {
    const { data } = await apiClient.get<OutcomesReport>('/institution/analytics/outcomes', { params });
    return data;
  },

  async getAnalyticsBehavior(params?: { days?: number; session_id?: string; student_id?: string }): Promise<ProctoringReport> {
    const { data } = await apiClient.get<ProctoringReport>('/institution/analytics/behavior', { params });
    return data;
  },

  async getStudent360(studentId: string): Promise<Student360Data> {
    const { data } = await apiClient.get<Student360Data>(`/institution/analytics/student-360/${studentId}`);
    return data;
  },

  async getAnalyticsConfig(): Promise<{ config: AnalyticsConfig }> {
    const { data } = await apiClient.get<{ config: AnalyticsConfig }>('/institution/analytics/config');
    return data;
  },

  async updateAnalyticsConfig(payload: Partial<AnalyticsConfig>): Promise<{ message: string; config: AnalyticsConfig }> {
    const { data } = await apiClient.put<{ message: string; config: AnalyticsConfig }>('/institution/analytics/config', payload);
    return data;
  },

  async runAnalyticsSnapshots(backfill = false, days = 14): Promise<{ message: string; result?: any }> {
    const { data } = await apiClient.post('/institution/analytics/snapshots/run', null, {
      params: { backfill, days },
    });
    return data;
  },

  async getAcademicYearsCompare(): Promise<AcademicYearsCompareReport> {
    const { data } = await apiClient.get<AcademicYearsCompareReport>('/institution/analytics/academic-years-compare');
    return data;
  },

  async getSectionDetail(sectionId: string, params?: { days?: number; academic_year_id?: string; from?: string; to?: string }): Promise<SectionDetailReport> {
    const { data } = await apiClient.get<SectionDetailReport>(`/institution/analytics/section-detail/${sectionId}`, { params });
    return data;
  },

  // ── AI Governance (policy + usage) ──────────────────────────────────────────

  async getAiPolicy(): Promise<AIPolicy> {
    const { data } = await apiClient.get<{ policy: AIPolicy }>('/institution/ai-policy');
    return data.policy;
  },

  async updateAiPolicy(patch: Partial<{
    ai_enabled_global: boolean;
    ai_enabled_students: boolean;
    ai_enabled_instructors: boolean;
    features_enabled: Record<string, boolean>;
    daily_token_quota: number | null;
    monthly_token_quota: number | null;
    per_student_daily_quota: number | null;
    hard_stop: boolean;
  }>): Promise<AIPolicy> {
    const { data } = await apiClient.patch<{ policy: AIPolicy }>('/institution/ai-policy', patch);
    return data.policy;
  },

  async getAiUsageSummary(params?: { days?: number; feature?: string; limit?: number }): Promise<AIUsageSummary> {
    const { data } = await apiClient.get<AIUsageSummary>('/institution/ai-usage', { params });
    return data;
  },

  // ── Announcements ─────────────────────────────────────────────────────────────

  async getAnnouncementStats(): Promise<{
    total_announcements: number;
    new_this_month: number;
    students_reached: number;
    delivery_rate_pct: number | null;
    total_views: number;
    open_rate_pct: number;
    scheduled_count: number;
    drafts_count: number;
    total_likes: number;
  }> {
    const { data } = await apiClient.get('/institution/announcements/stats');
    return data;
  },

  async listAnnouncements(params?: {
    status?: string;
    search?: string;
    category?: string;
    priority?: string;
    target?: string;
  }): Promise<{ announcements: any[]; total: number }> {
    const { data } = await apiClient.get('/institution/announcements', { params });
    return data;
  },

  async createAnnouncement(dto: {
    title: string;
    message: string;
    priority?: 'normal' | 'important' | 'urgent';
    category?: 'general' | 'cancellation' | 'schedule' | 'exam' | 'event';
    target?: 'all' | 'students' | 'instructors' | 'custom';
    department_id?: string;
    academic_year?: number;
    batch_id?: string;
    section_id?: string;
    attachment_name?: string;
    attachment_url?: string;
    attachment_size?: string;
    status?: 'sent' | 'scheduled' | 'draft';
    send_at?: string;
    is_pinned?: boolean;
  }): Promise<{ announcement: any; sent_to: number }> {
    const { data } = await apiClient.post('/institution/announcements', dto);
    return data;
  },

  async getAnnouncementDetails(id: string): Promise<{ announcement: any }> {
    const { data } = await apiClient.get(`/institution/announcements/${id}`);
    return data;
  },

  async updateAnnouncement(id: string, patch: any): Promise<{ announcement: any }> {
    const { data } = await apiClient.patch(`/institution/announcements/${id}`, patch);
    return data;
  },

  async deleteAnnouncement(id: string): Promise<{ message: string }> {
    const { data } = await apiClient.delete(`/institution/announcements/${id}`);
    return data;
  },

  async resendAnnouncement(id: string): Promise<{ message: string; reach_count: number }> {
    const { data } = await apiClient.post(`/institution/announcements/${id}/resend`);
    return data;
  },

  async uploadAnnouncementFile(file: File): Promise<{ filename: string; url: string; size: string }> {
    const formData = new FormData();
    formData.append('file', file);
    const { data } = await apiClient.post('/institution/announcements/upload', formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
    });
    return data;
  },

  async sendAnnouncement(dto: {
    title: string;
    message: string;
    target: 'all' | 'students' | 'instructors';
    section_id?: string;
  }): Promise<{ sent_to: number; target: string }> {
    const { data } = await apiClient.post('/institution/announcements', dto);
    return data;
  },

  async sendTargetedAnnouncement(dto: {
    title: string;
    message: string;
    target: 'all' | 'students' | 'instructors';
    department_id?: string;
    batch_id?: string;
    section_id?: string;
    academic_year?: number;
  }): Promise<{ sent_to: number; target: string }> {
    const { data } = await apiClient.post('/institution/announcements/targeted', dto);
    return data;
  },

  async getRecentAnnouncements() {
    const { data } = await apiClient.get('/institution/announcements/recent');
    return data.announcements;
  },

  async scheduleAnnouncement(dto: ScheduledAnnouncementDto): Promise<{ scheduled: { id: string; send_at: string; status: string } }> {
    const { data } = await apiClient.post('/institution/announcements/schedule', dto);
    return data;
  },

  async getScheduledAnnouncements(): Promise<Array<{
    id: string; title: string; message: string; target: string;
    send_at: string; status: string; sent_at: string | null; recipients_sent: number | null;
  }>> {
    const { data } = await apiClient.get('/institution/announcements/scheduled');
    return data.scheduled;
  },

  async cancelScheduledAnnouncement(id: string): Promise<{ message: string }> {
    const { data } = await apiClient.delete(`/institution/announcements/scheduled/${id}`);
    return data;
  },

  // ── Audit Log ─────────────────────────────────────────────────────────────────

  async getAuditLog(params?: AuditLogFilterParams): Promise<AuditLogPage> {
    const { data } = await apiClient.get<AuditLogPage>('/institution/audit-log', { params });
    return data;
  },

  async getAuditLogStats(params?: { days?: number; from?: string; to?: string }): Promise<AuditLogStats> {
    const { data } = await apiClient.get<AuditLogStats>('/institution/audit-log/stats', { params });
    return data;
  },

  // Download the audit log as CSV (same filters as getAuditLog).
  async exportAuditLog(params?: AuditLogFilterParams): Promise<void> {
    const resp = await apiClient.get('/institution/audit-log/export', { params, responseType: 'blob' });
    const url = window.URL.createObjectURL(resp.data);
    const a = document.createElement('a');
    a.href = url;
    // Filename comes from Content-Disposition; fall back if not parseable.
    const cd = resp.headers['content-disposition'] as string | undefined;
    const match = cd?.match(/filename="?([^";]+)"?/);
    a.download = match?.[1] ?? `audit_log_${new Date().toISOString().slice(0, 10)}.csv`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    window.URL.revokeObjectURL(url);
  },

  // ── Agentic AI (WS-D) ────────────────────────────────────────────────────────

  async agentQuery(prompt: string): Promise<AgentRun> {
    const { data } = await apiClient.post<AgentRun>('/ai/agent/query', { prompt });
    return data;
  },

  async agentRuns(params?: { page?: number; per_page?: number }): Promise<{ runs: AgentRun[]; total: number }> {
    const { data } = await apiClient.get('/ai/agent/runs', { params });
    return data;
  },

  async agentRun(runId: string): Promise<AgentRun> {
    const { data } = await apiClient.get<AgentRun>(`/ai/agent/runs/${runId}`);
    return data;
  },

  async agentApply(runId: string): Promise<{ success: boolean; sent_to: number; target: string; run_id: string }> {
    const { data } = await apiClient.post(`/ai/agent/runs/${runId}/apply`);
    return data;
  },

  // ── Enterprise AI Copilot (Dual Mode, RAG, Web Search, Threaded History) ──────

  async listCopilotSessions(): Promise<CopilotChatSession[]> {
    const { data } = await apiClient.get<{ sessions: CopilotChatSession[] }>('/ai/chat/sessions');
    return data.sessions ?? [];
  },

  async createCopilotSession(payload?: { title?: string; mode?: 'chat' | 'agent' }): Promise<CopilotChatSession> {
    const { data } = await apiClient.post<{ session: CopilotChatSession }>('/ai/chat/sessions', payload ?? {});
    return data.session;
  },

  async getCopilotSession(sessionId: string): Promise<{ session: CopilotChatSession; messages: CopilotChatMessage[] }> {
    const { data } = await apiClient.get<{ session: CopilotChatSession; messages: CopilotChatMessage[] }>(
      `/ai/chat/sessions/${sessionId}`
    );
    return data;
  },

  async deleteCopilotSession(sessionId: string): Promise<void> {
    await apiClient.delete(`/ai/chat/sessions/${sessionId}`);
  },

  async updateCopilotSession(sessionId: string, payload: { title?: string; is_pinned?: boolean }): Promise<CopilotChatSession> {
    const { data } = await apiClient.patch<{ session: CopilotChatSession }>(`/ai/chat/sessions/${sessionId}`, payload);
    return data.session;
  },

  async sendCopilotMessage(payload: {
    prompt: string;
    mode?: 'chat' | 'agent';
    session_id?: string;
    doc_id?: string;
    web_search?: boolean;
  }): Promise<CopilotMessageResponse> {
    const { data } = await apiClient.post<CopilotMessageResponse>('/ai/chat/message', payload, {
      timeout: 120_000,
    });
    return data;
  },

  async executeCopilotAction(payload: {
    action_payload: Record<string, any>;
    message_id?: string;
  }): Promise<{ success: boolean; result: any }> {
    const { data } = await apiClient.post<{ success: boolean; result: any }>('/ai/chat/actions/execute', payload, {
      timeout: 60_000,
    });
    return data;
  },

  async listCopilotDocuments(): Promise<CopilotDocument[]> {
    const { data } = await apiClient.get<{ documents: CopilotDocument[] }>('/ai/documents');
    return data.documents ?? [];
  },

  async uploadCopilotDocument(file: File): Promise<{ document: CopilotDocument; message: string }> {
    const formData = new FormData();
    formData.append('file', file);
    const { data } = await apiClient.post<{ success: boolean; document: CopilotDocument; message: string }>(
      '/ai/documents/upload',
      formData,
      {
        headers: { 'Content-Type': 'multipart/form-data' },
      }
    );
    return data;
  },

  async deleteCopilotDocument(docId: string): Promise<void> {
    await apiClient.delete(`/ai/documents/${docId}`);
  },


  // ── Section Detail ────────────────────────────────────────────────────────────

  async getSectionStudents(sectionId: string): Promise<InstitutionUser[]> {
    const { data } = await apiClient.get<{ students: InstitutionUser[] }>(
      `/institution/sections/${sectionId}/students`,
    );
    return data.students ?? [];
  },

  async unenrollStudent(sectionId: string, studentId: string): Promise<{ message: string }> {
    const { data } = await apiClient.delete(`/institution/sections/${sectionId}/students/${studentId}`);
    return data;
  },

  async transferStudents(fromSectionId: string, dto: { to_section_id: string; student_ids: string[] }): Promise<{ moved: number; to_section_id: string }> {
    const { data } = await apiClient.post(`/institution/sections/${fromSectionId}/transfer`, dto);
    return data;
  },

  async getSectionSubjects(sectionId: string): Promise<SectionSubjectDetail[]> {
    const resp = await apiClient.get(`/institution/sections/${sectionId}/subjects`).catch(() => ({ data: { section_subjects: [] } }));
    return (resp.data as any).section_subjects ?? [];
  },

  // Returns ALL section-subject assignments for the institution in one call.
  // Used to build the sectionSubjectsMap in the Academic structure tree.
  async listAllSectionSubjects(): Promise<SectionSubjectDetail[]> {
    const resp = await apiClient.get('/institution/section-subjects').catch(() => ({ data: { section_subjects: [] } }));
    return (resp.data as any).section_subjects ?? [];
  },

  async cancelEnvironment(envId: string): Promise<{ message: string }> {
    const { data } = await apiClient.delete(`/institution/environments/${envId}`);
    return data;
  },

  async getSettings(): Promise<{
    name: string;
    code: string;
    institution_type: string;
    email_domain: string | null;
    logo_url: string | null;
    address: string | null;
    contact_email: string | null;
    billing_email: string | null;
    phone: string;
    website: string;
    plan: string;
    onboarding_status?: string;
    operational_settings?: {
      enforce_email_domain: boolean;
      require_password_reset_first_login: boolean;
      default_timezone: string;
      default_language: string;
      default_session_duration_mins: number;
      allow_late_submissions: boolean;
      late_grace_minutes: number;
      default_passing_score: number;
      auto_close_session_mins: number;
      default_strict_exam_mode: boolean;
      plagiarism_threshold_pct: number;
      allow_student_certificates: boolean;
      require_resubmission_approval: boolean;
    };
  }> {
    const { data } = await apiClient.get('/institution/settings');
    return data;
  },

  async updateSettings(dto: Partial<{
    institution_type: string;
    email_domain: string;
    logo_url: string;
    address: string;
    contact_email: string;
    billing_email: string;
    phone: string;
    website: string;
    operational_settings: Partial<{
      enforce_email_domain: boolean;
      require_password_reset_first_login: boolean;
      default_timezone: string;
      default_language: string;
      default_session_duration_mins: number;
      allow_late_submissions: boolean;
      late_grace_minutes: number;
      default_passing_score: number;
      auto_close_session_mins: number;
      default_strict_exam_mode: boolean;
      plagiarism_threshold_pct: number;
      allow_student_certificates: boolean;
      require_resubmission_approval: boolean;
    }>;
  }>): Promise<{ message: string; changed: string[]; institution: any; operational_settings?: any }> {
    const { data } = await apiClient.patch('/institution/settings', dto);
    return data;
  },

  async uploadInstitutionLogo(file: File): Promise<{ message: string; logo_url: string; institution: any }> {
    const fd = new FormData();
    fd.append('file', file);
    const { data } = await apiClient.post('/institution/settings/logo', fd, {
      headers: { 'Content-Type': 'multipart/form-data' },
    });
    return data;
  },

  async resetOperationalSettings(): Promise<{ message: string; operational_settings: any; institution: any }> {
    const { data } = await apiClient.post('/institution/settings/reset-defaults');
    return data;
  },

  async updateSectionSubject(ssId: string, dto: { instructor_id?: string; co_instructor_id?: string | null }): Promise<SectionSubjectDetail> {
    const { data } = await apiClient.patch<{ section_subject: SectionSubjectDetail }>(`/institution/section-subjects/${ssId}`, dto);
    return data.section_subject;
  },

  async deleteSectionSubject(ssId: string): Promise<{ message: string }> {
    const { data } = await apiClient.delete(`/institution/section-subjects/${ssId}`);
    return data;
  },

  /** Grid assignment: one instructor → every (section, subject) combo missing yet. */
  async bulkAssignSubjects(dto: { section_ids: string[]; subject_ids: string[]; instructor_id: string }): Promise<{ created: number; skipped: number; instructor: string }> {
    const { data } = await apiClient.post('/institution/section-subjects/bulk', dto);
    return data;
  },

  /** Clone a source section's subject assignments onto target sections. */
  async copySectionAssignments(dto: { source_section_id: string; target_section_ids: string[] }): Promise<{ created: number; skipped: number; copied_subjects: number; targets: number }> {
    const { data } = await apiClient.post('/institution/section-subjects/copy', dto);
    return data;
  },

  async getInstructorSessions(instructorId: string): Promise<{ sessions: any[]; total: number }> {
    const resp = await apiClient.get('/institution/sessions', {
      params: { instructor_id: instructorId, per_page: 50 },
    }).catch(() => ({ data: { sessions: [], total: 0 } }));
    const payload = resp.data as any;
    const sessions = payload?.sessions ?? [];
    return { sessions, total: typeof payload?.total === 'number' ? payload.total : sessions.length };
  },

  // ── Sessions ──────────────────────────────────────────────────────────────────

  async getLiveSessions(): Promise<LiveSessionsResponse> {
    const { data } = await apiClient.get<LiveSessionsResponse>('/institution/sessions/live');
    return data;
  },

  async getSessionStudents(sessionId: string): Promise<LiveRosterResponse> {
    const { data } = await apiClient.get<LiveRosterResponse>(`/institution/sessions/${sessionId}/students`);
    return data;
  },

  async terminateSession(sessionId: string): Promise<{ message: string; session_id: string; ended_at: string }> {
    const { data } = await apiClient.post(`/institution/sessions/${sessionId}/terminate`);
    return data;
  },

  async createLiveSession(dto: CreateLiveSessionDto): Promise<any> {
    const { data } = await apiClient.post('/institution/sessions', dto);
    return data.session ?? data;
  },

  /** Absolute date window — used by the calendar week view. */
  async getSessionsRange(fromISO: string, toISO: string): Promise<SessionEnriched[]> {
    const resp = await apiClient.get('/institution/sessions', {
      params: { from: fromISO, to: toISO, per_page: 200 },
    }).catch(() => ({ data: { sessions: [] } }));
    return ((resp.data as any).sessions ?? []) as SessionEnriched[];
  },

  async scheduleSession(dto: ScheduleSessionDto): Promise<any> {
    const { data } = await apiClient.post('/institution/sessions', dto);
    return data.session ?? data;
  },

  async updateSession(sessionId: string, dto: { status?: string; title?: string; scheduled_at?: string; duration_minutes?: number }): Promise<any> {
    const { data } = await apiClient.patch(`/institution/sessions/${sessionId}`, dto);
    return data.session ?? data;
  },

  async cancelSession(sessionId: string): Promise<any> {
    return this.updateSession(sessionId, { status: 'cancelled' });
  },

  async bulkScheduleSessions(dto: BulkScheduleDto): Promise<BulkScheduleResult> {
    const { data } = await apiClient.post<BulkScheduleResult>(
      '/institution/sessions/bulk-schedule', dto
    );
    return data;
  },



  async updateAcademicYear(yearId: string, dto: { year_label?: string; is_active?: boolean }): Promise<AcademicYear> {
    const { data } = await apiClient.patch<{ year: AcademicYear }>(`/institution/academic-years/${yearId}`, dto);
    return data.year;
  },

  async deleteAcademicYear(yearId: string): Promise<{ message: string }> {
    const { data } = await apiClient.delete(`/institution/academic-years/${yearId}`);
    return data;
  },

  async updateBatch(batchId: string, dto: { name?: string; program?: string; year_id?: string; department_id?: string | null }): Promise<Batch> {
    const { data } = await apiClient.patch<{ batch: Batch }>(`/institution/batches/${batchId}`, dto);
    return data.batch;
  },

  async deleteBatch(batchId: string): Promise<{ message: string }> {
    const { data } = await apiClient.delete(`/institution/batches/${batchId}`);
    return data;
  },

  async uploadSubjectIcon(file: File): Promise<{ url: string }> {
    const formData = new FormData();
    formData.append('icon_file', file);
    const { data } = await apiClient.post<{ url: string }>('/institution/subjects/upload-icon', formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
    });
    return data;
  },

  async updateSubject(subjectId: string, dto: { name?: string; code?: string; description?: string; total_marks?: number; icon?: string; color?: string; department_id?: string; subject_type?: string; is_active?: boolean }): Promise<Subject> {
    const { data } = await apiClient.patch<{ subject: Subject }>(`/institution/subjects/${subjectId}`, dto);
    return data.subject;
  },

  async deleteSubject(subjectId: string): Promise<{ message: string }> {
    const { data } = await apiClient.delete(`/institution/subjects/${subjectId}`);
    return data;
  },

  // ── Plan usage / settings / health ──────────────────────────────────────────

  async getPlanUsage(): Promise<PlanUsage> {    const { data } = await apiClient.get<PlanUsage>('/institution/plan-usage');
    return data;
  },

  async getNotificationPrefs(): Promise<NotificationPrefs> {
    const { data } = await apiClient.get<{ notifications: NotificationPrefs }>('/institution/settings/notifications');
    return data.notifications;
  },

  async updateNotificationPrefs(prefs: Partial<NotificationPrefs>): Promise<NotificationPrefs> {
    const { data } = await apiClient.patch<{ notifications: NotificationPrefs }>('/institution/settings/notifications', prefs);
    return data.notifications;
  },

  async getDashboardActivity(): Promise<DashboardActivity> {
    const { data } = await apiClient.get<DashboardActivity>('/institution/dashboard/activity');
    return data;
  },

  async getSystemHealth(): Promise<SystemHealth> {
    const { data } = await apiClient.get<SystemHealth>('/institution/system-health');
    return data;
  },

  // ── Global search (shell search bar) ───────────────────────────────────────

  async globalSearch(q: string, types = 'users,sections,sessions', limit = 8, signal?: AbortSignal): Promise<GlobalSearchHit[]> {
    const { data } = await apiClient.get<{ results: GlobalSearchHit[] }>(
      '/institution/search',
      { params: { q, types, limit }, signal },
    );
    return data.results ?? [];
  },

  // ── AI budget (dashboard widget) ───────────────────────────────────────────

  async getGroqBudget(): Promise<GroqBudget> {
    const { data } = await apiClient.get<GroqBudget>('/institution/groq-budget');
    return data;
  },

  // ── Backend CSV exports (real attendance/grade columns) ────────────────────

  async exportUsersCsv(role?: string): Promise<void> {
    const resp = await apiClient.get('/institution/export/users', {
      params: role ? { role } : undefined,
      responseType: 'blob',
    });
    downloadBlob(resp.data as Blob, 'users.csv');
  },

  async exportStudentProgressCsv(): Promise<void> {
    const resp = await apiClient.get('/institution/export/student-progress', { responseType: 'blob' });
    downloadBlob(resp.data as Blob, 'student_progress.csv');
  },

  // ── Bulk user actions (users page checkbox mode) ───────────────────────────

  async bulkUserAction(dto: {
    user_ids: string[];
    action: 'activate' | 'deactivate' | 'force_logout' | 'change_role' | 'section_assign' | 'delete';
    role?: 'student' | 'instructor';
    section_id?: string;
  }): Promise<{
    processed: number;
    skipped: number;
    not_found: string[];
    errors: Array<{ user_id: string; reason: string }>;
    self_skipped: boolean;
  }> {
    const { data } = await apiClient.post('/institution/users/bulk-action', dto);
    return data;
  },

  // ── Recurring Timetable Planner ───────────────────────────────────────────

  async getRecurringPlans(params?: Record<string, string | number | boolean>): Promise<{ plans: RecurringPlan[]; total: number; stats: PlannerStats }> {
    const { data } = await apiClient.get('/institution/recurring-plans', { params });
    return data;
  },

  async createRecurringPlan(payload: Partial<RecurringPlan>): Promise<{ plan: RecurringPlan; message: string }> {
    const { data } = await apiClient.post('/institution/recurring-plans', payload);
    return data;
  },

  async updateRecurringPlan(id: string, payload: Partial<RecurringPlan>): Promise<{ plan: RecurringPlan; message: string }> {
    const { data } = await apiClient.put(`/institution/recurring-plans/${id}`, payload);
    return data;
  },

  async deleteRecurringPlan(id: string): Promise<{ message: string }> {
    const { data } = await apiClient.delete(`/institution/recurring-plans/${id}`);
    return data;
  },

  async duplicateRecurringPlan(id: string): Promise<{ plan: RecurringPlan; message: string }> {
    const { data } = await apiClient.post(`/institution/recurring-plans/${id}/duplicate`);
    return data;
  },

  async generatePlanSessions(id: string): Promise<{ plan: RecurringPlan; sessions_generated: number; message: string }> {
    const { data } = await apiClient.post(`/institution/recurring-plans/${id}/generate`);
    return data;
  },

  async getPlanTemplates(): Promise<{ templates: PlanTemplate[] }> {
    try {
      const { data } = await apiClient.get('/institution/recurring-plans/templates');
      return data;
    } catch {
      return { templates: [] };
    }
  },

  async getPlanConflicts(): Promise<PlanConflict> {
    const { data } = await apiClient.get('/institution/recurring-plans/conflicts');
    return data;
  },

  // ── Session History & Analytics ──────────────────────────────────────────

  async getSessionHistory(params?: Record<string, any>): Promise<{
    sessions: any[];
    total: number;
    page: number;
    pages: number;
    per_page: number;
    stats: {
      total_sessions: number;
      completed: number;
      cancelled: number;
      rescheduled: number;
      success_rate: number;
      cancelled_percent: number;
      rescheduled_percent: number;
      avg_attendance: number;
      by_subject: { name: string; count: number; color: string }[];
      by_status: { status: string; count: number; color: string }[];
      attendance_trend: { label: string; rate: number }[];
    };
  }> {
    const { data } = await apiClient.get('/institution/sessions/history', { params });
    return data;
  },

  async deleteSession(sessionId: string): Promise<{ message: string }> {
    const { data } = await apiClient.delete(`/institution/sessions/${sessionId}`);
    return data;
  },

  // ── Institution Profile & Settings ──────────────────────────────────────────

  async getProfile(): Promise<InstitutionProfileResponse> {
    const { data } = await apiClient.get<InstitutionProfileResponse>('/institution/profile');
    return data;
  },

  async updateProfile(payload: UpdateProfilePayload): Promise<{ message: string; user: UserProfileData }> {
    const { data } = await apiClient.patch<{ message: string; user: UserProfileData }>('/institution/profile', payload);
    return data;
  },

  async toggle2FA(payload?: { enabled?: boolean; code?: string; password?: string }): Promise<{ message: string; two_factor_enabled: boolean }> {
    const { data } = await apiClient.post<{ message: string; two_factor_enabled: boolean }>('/institution/profile/2fa/toggle', payload ?? {});
    return data;
  },

  async exportUserData(): Promise<void> {
    const resp = await apiClient.get('/institution/profile/export-data', { responseType: 'blob' });
    const url = window.URL.createObjectURL(resp.data);
    const a = document.createElement('a');
    a.href = url;
    const cd = resp.headers['content-disposition'] as string | undefined;
    const match = cd?.match(/filename="?([^";]+)"?/);
    a.download = match?.[1] ?? `nexlab_user_data_${new Date().toISOString().slice(0, 10)}.json`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    window.URL.revokeObjectURL(url);
  },

  // ── Notification Preferences & Delivery ──────────────────────────────────────

  async getNotificationSettings(): Promise<NotificationSettingsResponse> {
    const { data } = await apiClient.get<NotificationSettingsResponse>('/institution/notifications/settings');
    return data;
  },

  async updateNotificationSettings(payload: {
    channels: NotificationChannelConfig;
    categories: Record<string, NotificationCategoryConfig>;
  }): Promise<{ message: string; channels: NotificationChannelConfig; categories: Record<string, NotificationCategoryConfig> }> {
    const { data } = await apiClient.patch('/institution/notifications/settings', payload);
    return data;
  },

  async sendTestNotification(channel: string, recipient: string): Promise<{ message: string }> {
    const { data } = await apiClient.post('/institution/notifications/test', { channel, recipient });
    return data;
  },

  async resetNotificationSettings(): Promise<{ message: string; channels: NotificationChannelConfig; categories: Record<string, NotificationCategoryConfig> }> {
    const { data } = await apiClient.post('/institution/notifications/reset');
    return data;
  },

  // ── Billing & Plan Management ───────────────────────────────────────────────

  async getBillingOverview(): Promise<BillingOverviewResponse> {
    const { data } = await apiClient.get<BillingOverviewResponse>('/institution/billing/overview');
    return data;
  },

  async updateBillingPlan(payload: { plan?: string; billing_cycle?: 'monthly' | 'yearly'; notes?: string }): Promise<{
    status?: string;
    message: string;
    plan: string;
    requested_plan?: string;
    billing_cycle: string;
    request?: PlanChangeRequestItem;
  }> {
    const { data } = await apiClient.patch('/institution/billing/plan', payload);
    return data;
  },

  async cancelPlanChangeRequest(reqId: string): Promise<{ message: string }> {
    const { data } = await apiClient.delete(`/institution/billing/requests/${reqId}`);
    return data;
  },

  async getBillingInvoices(status?: string): Promise<{ invoices: InvoiceItem[]; total: number }> {
    const { data } = await apiClient.get('/institution/billing/invoices', { params: status ? { status } : undefined });
    return data;
  },

  async updateBillingInfo(payload: Partial<BillingContactInfo>): Promise<{ message: string; billing_info: BillingContactInfo }> {
    const { data } = await apiClient.patch('/institution/billing/info', payload);
    return data;
  },

  async toggleAutoRenewal(autoRenewal?: boolean): Promise<{ message: string; auto_renewal: boolean }> {
    const { data } = await apiClient.patch('/institution/billing/auto-renewal', autoRenewal !== undefined ? { auto_renewal: autoRenewal } : {});
    return data;
  },

  async addPaymentMethod(payload: { cardholder_name: string; last4: string; exp_month: number; exp_year: number; card_brand?: string; is_default?: boolean }): Promise<{ message: string; payment_method: PaymentMethodItem }> {
    const { data } = await apiClient.post('/institution/billing/payment-methods', payload);
    return data;
  },

  async deletePaymentMethod(pmId: string): Promise<{ message: string }> {
    const { data } = await apiClient.delete(`/institution/billing/payment-methods/${pmId}`);
    return data;
  },

  async downloadInvoice(invoiceId: string, invoiceNumber: string, format: 'html' | 'json' = 'html'): Promise<void> {
    if (format === 'html' && typeof window !== 'undefined') {
      const resp = await apiClient.get(`/institution/billing/invoices/${invoiceId}/download`, {
        params: { format: 'html' },
        responseType: 'text',
      });
      const blob = new Blob([resp.data], { type: 'text/html;charset=utf-8' });
      const url = URL.createObjectURL(blob);
      const win = window.open(url, '_blank', 'noopener,noreferrer');
      if (!win) {
        downloadBlob(blob, `${invoiceNumber}.html`);
      }
      setTimeout(() => URL.revokeObjectURL(url), 60_000);
      return;
    }
    const resp = await apiClient.get(`/institution/billing/invoices/${invoiceId}/download`, {
      params: { format: 'json' },
      responseType: 'blob',
    });
    const blob = new Blob([resp.data], { type: 'application/json' });
    downloadBlob(blob, `${invoiceNumber}.json`);
  },

  // ── Help & FAQ Management ───────────────────────────────────────────────────

  async getHelpOverview(params?: { category?: string; q?: string }): Promise<HelpOverviewResponse> {
    const { data } = await apiClient.get<HelpOverviewResponse>('/institution/help/overview', { params });
    return data;
  },

  async rateFAQ(faqId: string, helpful: boolean): Promise<{ message: string; helpful_count: number; unhelpful_count: number }> {
    const { data } = await apiClient.post(`/institution/help/faqs/${faqId}/rate`, { helpful });
    return data;
  },

  async createSupportTicket(payload: CreateTicketPayload): Promise<{ message: string; ticket: SupportTicketItem }> {
    const { data } = await apiClient.post('/institution/help/tickets', payload);
    return data;
  },

  async getInAppAlertPreferences(): Promise<{ preferences: InAppAlertPreferences }> {
    const { data } = await apiClient.get<{ preferences: InAppAlertPreferences }>('/institution/notifications/preferences');
    return data;
  },

  async updateInAppAlertPreferences(payload: Partial<InAppAlertPreferences>): Promise<{ preferences: InAppAlertPreferences; message: string }> {
    const { data } = await apiClient.patch<{ preferences: InAppAlertPreferences; message: string }>('/institution/notifications/preferences', payload);
    return data;
  },

  async resetInAppAlertPreferences(): Promise<{ preferences: InAppAlertPreferences; message: string }> {
    const { data } = await apiClient.post<{ preferences: InAppAlertPreferences; message: string }>('/institution/notifications/preferences/reset');
    return data;
  },

  async getSupportTickets(params?: { status?: string; q?: string }): Promise<{ tickets: SupportTicketItem[]; counts?: SupportTicketCounts }> {
    const { data } = await apiClient.get<{ tickets: SupportTicketItem[]; counts?: SupportTicketCounts }>('/institution/help/tickets', { params });
    return data;
  },

  async getSupportTicketDetail(ticketId: string): Promise<{ ticket: SupportTicketItem }> {
    const { data } = await apiClient.get<{ ticket: SupportTicketItem }>(`/institution/help/tickets/${ticketId}`);
    return data;
  },

  async replySupportTicket(ticketId: string, body: string): Promise<{ message: string; reply: SupportTicketReplyItem; ticket: SupportTicketItem }> {
    const { data } = await apiClient.post(`/institution/help/tickets/${ticketId}/replies`, { body });
    return data;
  },

  async updateSupportTicketStatus(ticketId: string, status: 'open' | 'closed'): Promise<{ message: string; ticket: SupportTicketItem }> {
    const { data } = await apiClient.patch(`/institution/help/tickets/${ticketId}/status`, { status });
    return data;
  },

  // ── AI Usage & Governance Management ───────────────────────────────────────

  async getAIOverview(days = 30): Promise<AIOverviewResponse> {
    const { data } = await apiClient.get<AIOverviewResponse>('/institution/ai/overview', { params: { days } });
    return data;
  },

  async updateAIGovernance(payload: Partial<AIGovernanceConfig>): Promise<{ message: string; governance: AIGovernanceConfig }> {
    const { data } = await apiClient.patch('/institution/ai/governance', payload);
    return data;
  },

  async getAIUsers(params?: { role?: string; q?: string; page?: number; per_page?: number }): Promise<AIUserUsageResponse> {
    const { data } = await apiClient.get<AIUserUsageResponse>('/institution/ai/users', { params });
    return data;
  },

  async updateUserQuota(userId: string, monthly_token_quota: number): Promise<{ message: string; quota: AIQuotaItem }> {
    const { data } = await apiClient.patch(`/institution/ai/users/${userId}/quota`, { monthly_token_quota });
    return data;
  },

  async resetUserQuota(userId: string): Promise<{ message: string }> {
    const { data } = await apiClient.post(`/institution/ai/users/${userId}/reset-quota`);
    return data;
  },

  async bulkUpdateQuotas(payload: { role?: string; monthly_token_quota: number }): Promise<{ message: string }> {
    const { data } = await apiClient.post('/institution/ai/users/bulk-quota', payload);
    return data;
  },

  async getAIQuotas(): Promise<AIQuotasResponse> {
    const { data } = await apiClient.get<AIQuotasResponse>('/institution/ai/quotas');
    return data;
  },

  async getAIFeatures(): Promise<AIFeaturesResponse> {
    const { data } = await apiClient.get<AIFeaturesResponse>('/institution/ai/features');
    return data;
  },

  async updateAIFeature(featureId: string, payload: Partial<AIFeatureItem>): Promise<{ message: string; feature: AIFeatureItem }> {
    const { data } = await apiClient.patch(`/institution/ai/features/${featureId}`, payload);
    return data;
  },

  async getAISecurity(): Promise<AISecurityOverviewResponse> {
    const { data } = await apiClient.get<AISecurityOverviewResponse>('/institution/ai/security');
    return data;
  },

  async updateSecurityRetention(payload: Record<string, string>): Promise<{ message: string; retention_rules: Record<string, string> }> {
    const { data } = await apiClient.patch('/institution/ai/security/retention', payload);
    return data;
  },

  async getAILogs(params?: { feature?: string; status?: string; user_id?: string; q?: string; page?: number; per_page?: number }): Promise<AILogsResponse> {
    const { data } = await apiClient.get<AILogsResponse>('/institution/ai/logs', { params });
    return data;
  },

  async downloadAIExport(): Promise<void> {
    const resp = await apiClient.get('/institution/ai/export', { responseType: 'blob' });
    const blob = new Blob([resp.data], { type: 'text/csv' });
    downloadBlob(blob, `nexlab_ai_report_${new Date().toISOString().slice(0, 10)}.csv`);
  },
};

/** Trigger a browser download for an already-fetched blob. */
function downloadBlob(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}
