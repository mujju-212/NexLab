/**
 * Client-side exam offline draft buffer (`frontend/lib/exam-offline-queue.ts`).
 *
 * Persists student exam answers locally on every edit so brief campus Wi-Fi
 * drops never lose work, compares timestamps to avoid overwriting newer server
 * state on device switches, and clears cleanly once synced/submitted.
 */

export interface ExamLocalDraft<TAnswers = Record<string, unknown>> {
  examId: string;
  attemptId: string;
  answers: TAnswers;
  updatedAt: number; // epoch ms
  pendingSync: boolean;
}

function draftKey(examId: string, attemptId: string): string {
  return `nexlab_exam_draft_${examId}_${attemptId}`;
}

export function saveLocalExamDraft<TAnswers>(
  examId: string,
  attemptId: string,
  answers: TAnswers,
  pendingSync = true
): void {
  if (typeof window === 'undefined' || !examId || !attemptId) return;
  const payload: ExamLocalDraft<TAnswers> = {
    examId,
    attemptId,
    answers,
    updatedAt: Date.now(),
    pendingSync,
  };
  try {
    window.localStorage.setItem(draftKey(examId, attemptId), JSON.stringify(payload));
  } catch {
    // Ignore QuotaExceededError or private-mode restrictions
  }
}

export function loadLocalExamDraft<TAnswers = Record<string, unknown>>(
  examId: string,
  attemptId: string
): ExamLocalDraft<TAnswers> | null {
  if (typeof window === 'undefined' || !examId || !attemptId) return null;
  try {
    const raw = window.localStorage.getItem(draftKey(examId, attemptId));
    if (!raw) return null;
    const parsed = JSON.parse(raw) as ExamLocalDraft<TAnswers>;
    if (!parsed || typeof parsed !== 'object' || !parsed.answers) return null;
    return parsed;
  } catch {
    return null;
  }
}

export function markLocalExamDraftSynced<TAnswers>(
  examId: string,
  attemptId: string,
  answers: TAnswers
): void {
  saveLocalExamDraft(examId, attemptId, answers, false);
}

export function clearLocalExamDraft(examId: string, attemptId: string): void {
  if (typeof window === 'undefined' || !examId || !attemptId) return;
  try {
    window.localStorage.removeItem(draftKey(examId, attemptId));
  } catch {
    // Ignore storage errors
  }
}

export function shouldRestoreLocalDraft(
  draft: ExamLocalDraft | null,
  serverUpdatedAtIso?: string | null
): boolean {
  if (!draft || !draft.pendingSync) return false;
  if (!serverUpdatedAtIso) return true;
  const serverMs = Date.parse(serverUpdatedAtIso);
  if (Number.isNaN(serverMs)) return true;
  return draft.updatedAt > serverMs;
}
