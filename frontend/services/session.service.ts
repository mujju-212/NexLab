import { apiClient } from './api-client';
import Cookies from 'js-cookie';

export interface SessionConflict {
  session_id: string;
  reason: string;
  title: string;
  scheduled_at: string | null;
  duration: number;
}

export const sessionService = {

  // ── Instructor: List sessions ─────────────────────────────────────────────────
  // GET /api/instructor/sessions (enriched with experiment/section labels & real metrics)
  async list(params?: Record<string, string | number>) {
    const { data } = await apiClient.get('/instructor/sessions', { params });
    return data;
  },

  // ── Instructor: My teaching assignments (for the schedule wizard) ───────────
  // GET /api/instructor/section-subjects
  async getSectionSubjects() {
    const { data } = await apiClient.get('/instructor/section-subjects');
    return data;
  },

  // ── Instructor: Dashboard aggregates ──────────────────────────────────────────
  // GET /api/instructor/dashboard
  async getDashboard(subjectId?: string) {
    const { data } = await apiClient.get('/instructor/dashboard', {
      params: subjectId ? { subject_id: subjectId } : undefined,
    });
    return data;
  },

  // ── Instructor: Schedule / Start / End ────────────────────────────────────────
  // POST /api/instructor/sessions
  async schedule(payload: {
    section_subject_id: string;
    experiment_id: string;
    scheduled_at: string;
    duration_minutes?: number;
    gate_score_threshold?: number;
    late_join_window_min?: number;
    focus_ml_enabled?: boolean;
    lockdown_enabled?: boolean;
    catchup_enabled?: boolean;
    catchup_deadline?: string;
    proctor_policy?: {
      lockdown_fullscreen?: boolean;
      block_copy_paste?: boolean;
      block_tab_switch?: boolean;
      plagiarism_scan?: boolean;
      focus_ml?: boolean;
      webcam_required?: boolean;
    };
  }) {
    const { data } = await apiClient.post('/instructor/sessions', payload);
    return data;
  },

  // POST /api/instructor/sessions/check-conflict — pre-flight clash check
  async checkConflict(payload: {
    section_subject_id: string;
    scheduled_at: string;
    duration_minutes: number;
    exclude_session_id?: string;
  }): Promise<{ conflicts: Array<{ session_id: string; reason: string; title: string; scheduled_at: string | null; duration: number }>; clear: boolean }> {
    const { data } = await apiClient.post('/instructor/sessions/check-conflict', payload);
    return data;
  },

  // POST /api/instructor/sessions/<id>/start
  async start(id: string) {
    const { data } = await apiClient.post(`/instructor/sessions/${id}/start`);
    return data;
  },

  // GET /api/instructor/sessions/<id>/video-token — mint a LiveKit token on
  // demand for an already-active session (re-entry / refresh).
  async getVideoToken(id: string): Promise<{ livekit_token: string; jitsi_room: string; livekit_url: string }> {
    const { data } = await apiClient.get(`/instructor/sessions/${id}/video-token`);
    return data;
  },

  // POST /api/instructor/sessions/<id>/video-control — server-side LiveKit
  // participant control: mute mic / disable camera / remove from room.
  async videoControl(id: string, action: 'mute' | 'camera' | 'remove', studentId: string, value = true) {
    const { data } = await apiClient.post(`/instructor/sessions/${id}/video-control`, {
      action, student_id: studentId, value,
    });
    return data;
  },

  // POST /api/instructor/sessions/<id>/end
  async end(id: string) {
    const { data } = await apiClient.post(`/instructor/sessions/${id}/end`);
    return data;
  },

  // POST /api/instructor/sessions/<id>/cancel
  async cancel(id: string, reason?: string) {
    const { data } = await apiClient.post(`/instructor/sessions/${id}/cancel`, { reason });
    return data;
  },

  // DELETE /api/instructor/sessions/<id>
  async delete(id: string) {
    const { data } = await apiClient.delete(`/instructor/sessions/${id}`);
    return data;
  },

  // ── Instructor: Live Dashboard ────────────────────────────────────────────────
  // GET /api/instructor/sessions/<id>/dashboard
  async getLiveDashboard(id: string) {
    const { data } = await apiClient.get(`/instructor/sessions/${id}/dashboard`);
    return data;
  },

  // ── Instructor: Attendance ────────────────────────────────────────────────────
  // GET /api/instructor/attendance/filter-tree
  async getAttendanceFilterTree() {
    const { data } = await apiClient.get('/instructor/attendance/filter-tree');
    return data;
  },

  // GET /api/instructor/attendance/student/<student_id>
  async getStudentAttendanceHistory(studentId: string) {
    const { data } = await apiClient.get(`/instructor/attendance/student/${studentId}`);
    return data;
  },

  // GET /api/instructor/attendance/students/search?q=...
  async searchAttendanceStudents(query: string) {
    const { data } = await apiClient.get(`/instructor/attendance/students/search`, {
      params: { q: query },
    });
    return data;
  },

  // GET /api/instructor/sessions/<id>/attendance
  async getAttendance(id: string) {
    const { data } = await apiClient.get(`/instructor/sessions/${id}/attendance`);
    return data;
  },

  // GET /api/instructor/sessions/<id>/attendance/summary
  async getAttendanceSummary(id: string) {
    const { data } = await apiClient.get(`/instructor/sessions/${id}/attendance/summary`);
    return data;
  },

  // POST /api/instructor/sessions/<id>/attendance/<student_id>/override
  async overrideAttendance(id: string, studentId: string, status: string, reason: string) {
    const { data } = await apiClient.post(
      `/instructor/sessions/${id}/attendance/${studentId}/override`,
      { status, reason }
    );
    return data;
  },

  // GET /api/instructor/attendance/cohort-summary
  async getCohortAttendanceSummary(sectionSubjectId?: string) {
    const { data } = await apiClient.get('/instructor/attendance/cohort-summary', {
      params: sectionSubjectId ? { section_subject_id: sectionSubjectId } : {},
    });
    return data;
  },

  // GET /api/instructor/sessions/<id>/attendance/export (authenticated CSV download)
  async exportAttendanceCsv(id: string) {
    const base = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:5000/api';
    const token = Cookies.get('access_token');
    const res = await fetch(`${base}/instructor/sessions/${id}/attendance/export`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    if (!res.ok) throw new Error('Export failed');
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `attendance_${id.slice(0, 8)}.csv`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  },

  // ── Student: Get My Sessions ──────────────────────────────────────────────────
  // GET /api/student/sessions (handled in studentService)

  // ── Student: Gate Check ───────────────────────────────────────────────────────
  // GET /api/student/sessions/<id>/check-gate (handled in studentService)
};
