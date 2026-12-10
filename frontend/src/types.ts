export type LevelType = 'CET4' | 'CET6'
export type CoverageType = 'full_paper' | 'listening_only' | 'partial'
export type SectionType = 'listening' | 'reading_banked' | 'reading_matching' | 'reading_careful'
export type ReasonTagType = '' | '没听清' | '生词' | '定位偏' | '干扰项'
export type PracticeMode = 'practice' | 'exam' | 'mistakes_review'
export type TranscriptViewMode = 'blind' | 'english' | 'analysis'

export interface SourceMeta {
  source_type: 'local' | 'public_web' | 'fixture'
  source_ref: string
  usage_scope: string
}

export interface PaperSummary {
  id: string
  level: LevelType
  year: number
  month: number
  set_no: number
  title: string
  coverage: CoverageType
  has_audio: boolean
  has_transcript: boolean
  audio_filename?: string | null
  source_meta: SourceMeta
  objective_question_count: number
  answer_count: number
  section_counts: Record<string, number>
  attempts_count: number
  best_accuracy?: number | null
  best_estimated_710?: number | null
  last_attempt_at?: string | null
  last_accuracy?: number | null
}

export interface QuestionItem {
  number: number
  section: SectionType
  prompt: string
  options: Record<string, string>
  answer: string
  explanation: string
  transcript_segment_id?: string | null
  evidence_quote?: string | null
  passage_id?: string | null
}

export interface TranscriptSegment {
  id: string
  label: string
  speaker: string
  text: string
  translation: string
  question_numbers: number[]
  start_sec?: number | null
  end_sec?: number | null
  evidence_quote?: string | null
}

export interface Paper {
  id: string
  level: LevelType
  year: number
  month: number
  set_no: number
  title: string
  coverage: CoverageType
  has_audio: boolean
  has_transcript: boolean
  audio_filename?: string | null
  source_meta: SourceMeta
  writing?: {
    directions: string
    prompt: string
    sample_essay: string
    explanation: string
  } | null
  listening?: {
    directions: string
    questions: QuestionItem[]
    transcript_segments: TranscriptSegment[]
  } | null
  reading_banked?: {
    directions: string
    passage: string
    word_bank: Record<string, string>
    questions: QuestionItem[]
  } | null
  reading_matching?: {
    directions: string
    title: string
    paragraphs: { label: string; text: string }[]
    questions: QuestionItem[]
  } | null
  reading_careful?: {
    directions: string
    passages: { id: string; label: string; text: string; translation: string }[]
    questions: QuestionItem[]
  } | null
  translation?: {
    directions: string
    source_text: string
    reference_translation: string
    explanation: string
  } | null
}

export interface QuestionGradeResult {
  number: number
  section: SectionType
  user_answer: string
  correct_answer: string
  is_correct: boolean
  gradable: boolean
  explanation: string
  evidence_quote?: string | null
  transcript_segment_id?: string | null
}

export interface SectionBreakdown {
  correct: number
  total: number
  accuracy: number
  raw_score: number
  max_score: number
}

export interface AttemptRecord {
  id: number
  paper_id: string
  paper_title: string
  level: LevelType
  mode: string
  submitted_at: string
  duration_sec: number
  correct_count: number
  total_count: number
  gradable_total: number
  ungradable_total: number
  answered_gradable_count: number
  unanswered_gradable_count: number
  writing_translation_evaluated: boolean
  accuracy: number | null
  objective_score: number
  objective_max_score: number
  estimated_710: number | null
  estimated_listening: number
  estimated_reading: number
  estimated_subjective: number | null
  score_note: string
  section_breakdown: Record<string, SectionBreakdown>
  answers: Record<string, string>
  results: QuestionGradeResult[]
  writing_text: string
  translation_text: string
}

export interface MistakeRecord {
  id: number
  paper_id: string
  paper_title: string
  level: LevelType
  question_number: number
  section: SectionType
  prompt: string
  options: Record<string, string>
  user_answer: string
  correct_answer: string
  explanation: string
  evidence_quote?: string | null
  reason_tag: ReasonTagType
  note: string
  mastered: boolean
  wrong_count: number
  created_at: string
  updated_at: string
}

export interface VocabRecord {
  id: number
  word: string
  context_sentence: string
  paper_id: string
  paper_title: string
  question_number?: number | null
  meaning_note: string
  created_at: string
}

export interface AuthStatus {
  lan_auth_required: boolean
  authenticated: boolean
}

export interface StatsResponse {
  total_attempts: number
  completed_papers: number
  avg_accuracy: number
  avg_estimated_710: number | null
  unmastered_mistakes: number
  total_mistakes: number
  vocab_count: number
  section_accuracy: Record<string, { correct: number; total: number; accuracy: number }>
  last_attempt?: {
    id: number
    paper_id: string
    paper_title: string
    level: LevelType
    mode: string
    submitted_at: string
    accuracy: number | null
    estimated_710: number | null
  } | null
  library: {
    total_papers: number
    cet4_papers: number
    cet6_papers: number
    full_papers: number
    listening_only: number
    partial_papers: number
    with_audio: number
    with_transcript: number
    with_audio_and_transcript: number
    total_objective_questions: number
    questions_with_answers: number
  }
  import_report: {
    generated_at?: string | null
    usage_notice?: string
    alignment_notice?: string
    summary?: Record<string, unknown>
    sources?: Array<{
      name: string
      source_type: string
      location: string
      access_mode?: string
      imported_papers: number
      notes: string
    }>
    skipped?: Array<{ path: string; reason: string }>
  }
}
