import type {
  AttemptRecord,
  AuthStatus,
  MistakeRecord,
  Paper,
  PaperSummary,
  PracticeMode,
  ReasonTagType,
  StatsResponse,
  VocabRecord,
} from './types'

export class ApiAuthError extends Error {
  status = 401
  constructor(message = '需要局域网访问密码（PIN）解锁') {
    super(message)
    this.name = 'ApiAuthError'
  }
}

let authFailureListener: (() => void) | null = null

export function setAuthFailureListener(fn: (() => void) | null) {
  authFailureListener = fn
}

async function req<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, {
    credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json', ...(init?.headers ?? {}) },
    ...init,
  })
  if (res.status === 401) {
    let msg = '需要局域网访问密码（PIN）解锁'
    try {
      const body = (await res.json()) as { detail?: string }
      if (body.detail) msg = body.detail
    } catch {
      // ignore parse failure
    }
    if (url !== '/api/auth/unlock' && authFailureListener) {
      authFailureListener()
    }
    throw new ApiAuthError(msg)
  }
  if (!res.ok) {
    const text = await res.text().catch(() => res.statusText)
    throw new Error(`HTTP ${res.status}: ${text}`)
  }
  return res.json() as Promise<T>
}

export const api = {
  getAuthStatus() {
    return req<AuthStatus>('/api/auth/status')
  },

  unlock(pin: string) {
    return req<AuthStatus>('/api/auth/unlock', {
      method: 'POST',
      body: JSON.stringify({ pin }),
    })
  },

  logout() {
    return req<{ authenticated: boolean }>('/api/auth/logout', { method: 'POST' })
  },

  getPapers(params?: {
    level?: string
    year?: number
    has_audio?: boolean
    coverage?: string
    q?: string
  }) {
    const usp = new URLSearchParams()
    if (params?.level) usp.set('level', params.level)
    if (params?.year) usp.set('year', String(params.year))
    if (params?.has_audio !== undefined) usp.set('has_audio', String(params.has_audio))
    if (params?.coverage) usp.set('coverage', params.coverage)
    if (params?.q) usp.set('q', params.q)
    const qs = usp.toString()
    return req<PaperSummary[]>(`/api/papers${qs ? `?${qs}` : ''}`)
  },

  getPaper(paperId: string) {
    return req<Paper>(`/api/papers/${encodeURIComponent(paperId)}`)
  },

  audioUrl(paperId: string) {
    return `/api/audio/${encodeURIComponent(paperId)}`
  },

  submitAttempt(payload: {
    paper_id: string
    mode: PracticeMode
    duration_sec: number
    answers: Record<string, string>
    writing_text?: string
    translation_text?: string
    question_numbers?: number[]
  }) {
    return req<AttemptRecord>('/api/attempts', {
      method: 'POST',
      body: JSON.stringify(payload),
    })
  },

  getAttempts(paperId?: string) {
    const qs = paperId ? `?paper_id=${encodeURIComponent(paperId)}` : ''
    return req<AttemptRecord[]>(`/api/attempts${qs}`)
  },

  getMistakes(params?: {
    level?: string
    section?: string
    reason_tag?: string
    mastered?: boolean
    paper_id?: string
    q?: string
  }) {
    const usp = new URLSearchParams()
    if (params?.level) usp.set('level', params.level)
    if (params?.section) usp.set('section', params.section)
    if (params?.reason_tag) usp.set('reason_tag', params.reason_tag)
    if (params?.mastered !== undefined) usp.set('mastered', String(params.mastered))
    if (params?.paper_id) usp.set('paper_id', params.paper_id)
    if (params?.q) usp.set('q', params.q)
    const qs = usp.toString()
    return req<MistakeRecord[]>(`/api/mistakes${qs ? `?${qs}` : ''}`)
  },

  patchMistake(
    id: number,
    payload: { reason_tag?: ReasonTagType; note?: string; mastered?: boolean }
  ) {
    return req<MistakeRecord>(`/api/mistakes/${id}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    })
  },

  deleteMistake(id: number) {
    return req<{ deleted: boolean; id: number }>(`/api/mistakes/${id}`, {
      method: 'DELETE',
    })
  },

  getVocab(q?: string) {
    const qs = q ? `?q=${encodeURIComponent(q)}` : ''
    return req<VocabRecord[]>(`/api/vocab${qs}`)
  },

  addVocab(payload: {
    word: string
    context_sentence?: string
    paper_id?: string
    paper_title?: string
    question_number?: number | null
    meaning_note?: string
  }) {
    return req<VocabRecord>('/api/vocab', {
      method: 'POST',
      body: JSON.stringify(payload),
    })
  },

  deleteVocab(id: number) {
    return req<{ deleted: boolean; id: number }>(`/api/vocab/${id}`, {
      method: 'DELETE',
    })
  },

  getStats() {
    return req<StatsResponse>('/api/stats')
  },

  getSources() {
    return req<{ report: StatsResponse['import_report']; markdown: string }>('/api/sources')
  },
}
