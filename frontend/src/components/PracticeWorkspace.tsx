import { useEffect, useMemo, useRef, useState } from 'react'
import {
  ArrowLeft,
  BookmarkPlus,
  Check,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Clock,
  Eye,
  EyeOff,
  FileText,
  Highlighter,
  ListChecks,
  RotateCcw,
  Send,
  XCircle,
} from 'lucide-react'
import { api } from '../api'
import type {
  AttemptRecord,
  MistakeRecord,
  Paper,
  PracticeMode,
  QuestionItem,
  ReasonTagType,
  SectionType,
  TranscriptViewMode,
} from '../types'
import { AudioPlayerBar, type AudioPlayerHandle } from './AudioPlayerBar'

interface Props {
  paperId: string
  initialMode: PracticeMode
  onlyQuestionNumbers?: number[]
  onBack: () => void
  onStatsChanged: () => void
}

type SectionTab = SectionType | 'subjective'

const SECTION_LABELS: Record<SectionTab, string> = {
  listening: '听力',
  reading_banked: '选词填空',
  reading_matching: '长篇匹配',
  reading_careful: '仔细阅读',
  subjective: '写作与翻译',
}

const REASON_TAGS: ReasonTagType[] = ['没听清', '生词', '定位偏', '干扰项']

const INTERACTIVE_SELECTOR =
  'button, a[href], input, textarea, select, summary, [role="button"], [role="tab"], [contenteditable="true"]'

const TEXT_INPUT_SELECTOR = 'input, textarea, select, [contenteditable="true"]'

function isInteractiveNode(el: Element | null): boolean {
  if (!el) return false
  if ((el as HTMLElement).isContentEditable) return true
  return Boolean(el.closest(INTERACTIVE_SELECTOR))
}

function isTextInputNode(el: Element | null): boolean {
  if (!el) return false
  if ((el as HTMLElement).isContentEditable) return true
  return Boolean(el.closest(TEXT_INPUT_SELECTOR))
}

function highlightEvidence(text: string, quote?: string | null) {
  if (!quote || quote.trim().length < 8) return text
  const q = quote.trim()
  const idx = text.toLowerCase().indexOf(q.toLowerCase())
  if (idx === -1) return text
  const before = text.slice(0, idx)
  const hit = text.slice(idx, idx + q.length)
  const after = text.slice(idx + q.length)
  return (
    <>
      {before}
      <mark className="rounded bg-amber-200/80 px-1 py-0.5 text-[#1E242B] dark:bg-amber-500/35 dark:text-amber-100">
        {hit}
      </mark>
      {after}
    </>
  )
}

function fmtClock(sec: number): string {
  const h = Math.floor(sec / 3600)
  const m = Math.floor((sec % 3600) / 60)
  const s = sec % 60
  if (h > 0) {
    return `${String(h).padStart(2, '0')}:${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`
  }
  return `${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`
}

export function PracticeWorkspace({
  paperId,
  initialMode,
  onlyQuestionNumbers,
  onBack,
  onStatsChanged,
}: Props) {
  const [paper, setPaper] = useState<Paper | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const [mode, setMode] = useState<PracticeMode>(initialMode)
  const [activeSection, setActiveSection] = useState<SectionTab>('listening')
  const [mobileTab, setMobileTab] = useState<'questions' | 'material' | 'sheet'>('questions')
  const [transcriptMode, setTranscriptMode] = useState<TranscriptViewMode>('english')
  const [sheetOpen, setSheetOpen] = useState(false)

  const [answers, setAnswers] = useState<Record<string, string>>({})
  const [writingText, setWritingText] = useState('')
  const [translationText, setTranslationText] = useState('')
  const [focusedQ, setFocusedQ] = useState<number>(1)

  const [elapsedSec, setElapsedSec] = useState(0)
  const [submitting, setSubmitting] = useState(false)
  const [attempt, setAttempt] = useState<AttemptRecord | null>(null)
  const [paperMistakes, setPaperMistakes] = useState<Record<number, MistakeRecord>>({})

  // Selection -> Vocab popover
  const [selectionDraft, setSelectionDraft] = useState<{
    word: string
    context: string
  } | null>(null)
  const [vocabToast, setVocabToast] = useState<string | null>(null)

  const playerRef = useRef<AudioPlayerHandle | null>(null)
  const workspaceHeadingRef = useRef<HTMLHeadingElement | null>(null)
  const segmentRefs = useRef<Record<string, HTMLDivElement | null>>({})
  const questionRefs = useRef<Record<number, HTMLDivElement | null>>({})

  // Load paper
  useEffect(() => {
    let cancelled = false
    setLoading(true)
    setError(null)
    setAttempt(null)
    setAnswers({})
    setElapsedSec(0)

    api
      .getPaper(paperId)
      .then((p) => {
        if (cancelled) return
        setPaper(p)
        const firstTab: SectionTab = p.listening?.questions.length
          ? 'listening'
          : p.reading_banked?.questions.length
            ? 'reading_banked'
            : p.reading_matching?.questions.length
              ? 'reading_matching'
              : p.reading_careful?.questions.length
                ? 'reading_careful'
                : 'subjective'
        setActiveSection(firstTab)
        if (onlyQuestionNumbers && onlyQuestionNumbers.length > 0) {
          setFocusedQ(onlyQuestionNumbers[0])
        } else if (p.listening?.questions.length) {
          setFocusedQ(p.listening.questions[0].number)
        } else if (p.reading_careful?.questions.length) {
          setFocusedQ(p.reading_careful.questions[0].number)
        }
        setTranscriptMode(initialMode === 'exam' ? 'blind' : 'english')
      })
      .catch((e: Error) => {
        if (!cancelled) setError(e.message)
      })
      .finally(() => {
        if (!cancelled) setLoading(false)
      })

    return () => {
      cancelled = true
    }
  }, [paperId, initialMode, onlyQuestionNumbers])

  // Move focus explicitly into workspace heading once loaded (avoid leaving focus on BODY)
  useEffect(() => {
    if (!loading && paper) {
      window.requestAnimationFrame(() => {
        workspaceHeadingRef.current?.focus({ preventScroll: true })
      })
    }
  }, [loading, paper])

  // Timer
  const examTotalSec = useMemo(() => {
    if (!paper) return 25 * 60
    return paper.coverage === 'listening_only' ? 25 * 60 : 125 * 60
  }, [paper])

  useEffect(() => {
    if (attempt || loading) return
    const timer = window.setInterval(() => {
      setElapsedSec((prev) => prev + 1)
    }, 1000)
    return () => window.clearInterval(timer)
  }, [attempt, loading])

  // Flatten objective questions
  const allQuestions = useMemo(() => {
    if (!paper) return [] as QuestionItem[]
    const list: QuestionItem[] = [
      ...(paper.listening?.questions ?? []),
      ...(paper.reading_banked?.questions ?? []),
      ...(paper.reading_matching?.questions ?? []),
      ...(paper.reading_careful?.questions ?? []),
    ].sort((a, b) => a.number - b.number)

    if (onlyQuestionNumbers && onlyQuestionNumbers.length > 0) {
      const set = new Set(onlyQuestionNumbers)
      return list.filter((q) => set.has(q.number))
    }
    return list
  }, [paper, onlyQuestionNumbers])

  const availableTabs = useMemo(() => {
    if (!paper) return [] as SectionTab[]
    const tabs: SectionTab[] = []
    if (allQuestions.some((q) => q.section === 'listening')) tabs.push('listening')
    if (allQuestions.some((q) => q.section === 'reading_banked')) tabs.push('reading_banked')
    if (allQuestions.some((q) => q.section === 'reading_matching')) tabs.push('reading_matching')
    if (allQuestions.some((q) => q.section === 'reading_careful')) tabs.push('reading_careful')
    if (!onlyQuestionNumbers?.length && (paper.writing || paper.translation)) tabs.push('subjective')
    return tabs
  }, [paper, allQuestions, onlyQuestionNumbers])

  useEffect(() => {
    if (availableTabs.length > 0 && !availableTabs.includes(activeSection)) {
      setActiveSection(availableTabs[0])
    }
  }, [availableTabs, activeSection])

  const sectionQuestions = useMemo(() => {
    if (activeSection === 'subjective') return []
    return allQuestions.filter((q) => q.section === activeSection)
  }, [allQuestions, activeSection])

  const currentQuestionObj = useMemo(
    () => allQuestions.find((q) => q.number === focusedQ) ?? sectionQuestions[0] ?? null,
    [allQuestions, sectionQuestions, focusedQ]
  )

  useEffect(() => {
    if (!currentQuestionObj || currentQuestionObj.section !== 'listening') return
    if (transcriptMode === 'blind') return
    const segId = currentQuestionObj.transcript_segment_id
    if (segId && segmentRefs.current[segId]) {
      segmentRefs.current[segId]?.scrollIntoView({ behavior: 'smooth', block: 'nearest' })
    }
  }, [currentQuestionObj, transcriptMode])

  const selectAnswer = (qNum: number, opt: string) => {
    if (attempt) return
    setAnswers((prev) => ({ ...prev, [String(qNum)]: opt }))
    setFocusedQ(qNum)
  }

  const jumpToQuestion = (q: QuestionItem, moveFocus = true) => {
    setActiveSection(q.section)
    setFocusedQ(q.number)
    setMobileTab('questions')
    window.setTimeout(() => {
      const node = questionRefs.current[q.number]
      if (node) {
        node.scrollIntoView({ behavior: 'smooth', block: 'center' })
        if (moveFocus) {
          node.focus({ preventScroll: true })
        }
      }
    }, 40)
  }

  // Accessible global keyboard shortcuts: never hijack Space/Enter on native interactive controls
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      const targetEl = e.target instanceof Element ? e.target : null
      const activeEl = document.activeElement instanceof Element ? document.activeElement : null

      if (isTextInputNode(targetEl) || isTextInputNode(activeEl)) {
        return
      }
      if (e.metaKey || e.ctrlKey || e.altKey) return

      const isSpace = e.code === 'Space' || e.key === ' '
      const isEnter = e.key === 'Enter'
      if (isSpace || isEnter) {
        if (isInteractiveNode(targetEl) || isInteractiveNode(activeEl)) {
          return
        }
        if (isSpace && paper?.has_audio) {
          e.preventDefault()
          playerRef.current?.togglePlay()
        }
        return
      }

      if (e.key === 'ArrowLeft') {
        if (paper?.has_audio) {
          e.preventDefault()
          playerRef.current?.seekDelta(-3)
        }
        return
      }
      if (e.key === 'ArrowRight') {
        if (paper?.has_audio) {
          e.preventDefault()
          playerRef.current?.seekDelta(5)
        }
        return
      }
      const lower = e.key.toLowerCase()
      if (lower === 'r') {
        if (paper?.has_audio) {
          e.preventDefault()
          playerRef.current?.replayRecentOrAB()
        }
        return
      }
      if (lower === 't') {
        e.preventDefault()
        setTranscriptMode((prev) =>
          prev === 'blind' ? 'english' : prev === 'english' ? 'analysis' : 'blind'
        )
        return
      }
      if (lower === 'j' || lower === 'k') {
        e.preventDefault()
        if (allQuestions.length === 0) return
        const idx = allQuestions.findIndex((q) => q.number === focusedQ)
        const baseIdx = idx === -1 ? 0 : idx
        const nextIdx =
          lower === 'j'
            ? Math.min(allQuestions.length - 1, baseIdx + 1)
            : Math.max(0, baseIdx - 1)
        const nextQ = allQuestions[nextIdx]
        if (nextQ) jumpToQuestion(nextQ, true)
        return
      }

      const mapKey: Record<string, string> = {
        a: 'A',
        b: 'B',
        c: 'C',
        d: 'D',
        '1': 'A',
        '2': 'B',
        '3': 'C',
        '4': 'D',
      }
      const chosen = mapKey[lower]
      if (chosen && currentQuestionObj && !attempt) {
        if (currentQuestionObj.options[chosen]) {
          e.preventDefault()
          selectAnswer(currentQuestionObj.number, chosen)
        }
      }
    }

    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [paper, allQuestions, focusedQ, currentQuestionObj, attempt])

  const handleTextMouseUp = () => {
    const sel = window.getSelection()
    const raw = sel?.toString().trim() ?? ''
    if (!raw || raw.length < 2 || raw.length > 60) {
      setSelectionDraft(null)
      return
    }
    const anchorText = sel?.anchorNode?.textContent?.trim() ?? ''
    const sentence =
      anchorText.length > 220 ? anchorText.slice(0, 220) + '...' : anchorText
    setSelectionDraft({ word: raw, context: sentence })
  }

  const saveSelectionToVocab = async () => {
    if (!selectionDraft || !paper) return
    try {
      await api.addVocab({
        word: selectionDraft.word,
        context_sentence: selectionDraft.context,
        paper_id: paper.id,
        paper_title: paper.title,
        question_number: focusedQ,
        meaning_note: '',
      })
      setVocabToast(`已加入生词本：${selectionDraft.word}`)
      setSelectionDraft(null)
      onStatsChanged()
      window.setTimeout(() => setVocabToast(null), 2600)
    } catch (e) {
      setVocabToast(`收藏失败：${(e as Error).message}`)
    }
  }

  const handleSubmit = async () => {
    if (!paper) return
    setSubmitting(true)
    try {
      const rec = await api.submitAttempt({
        paper_id: paper.id,
        mode,
        duration_sec: elapsedSec,
        answers,
        writing_text: writingText,
        translation_text: translationText,
        question_numbers: onlyQuestionNumbers?.length ? onlyQuestionNumbers : undefined,
      })
      setAttempt(rec)
      setTranscriptMode('analysis')
      onStatsChanged()
      const mList = await api.getMistakes({ paper_id: paper.id })
      const mMap: Record<number, MistakeRecord> = {}
      mList.forEach((m) => {
        mMap[m.question_number] = m
      })
      setPaperMistakes(mMap)
      window.requestAnimationFrame(() => {
        workspaceHeadingRef.current?.focus({ preventScroll: false })
      })
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setSubmitting(false)
    }
  }

  const handleTagMistake = async (qNum: number, tag: ReasonTagType) => {
    const m = paperMistakes[qNum]
    if (!m) return
    const updated = await api.patchMistake(m.id, { reason_tag: tag })
    setPaperMistakes((prev) => ({ ...prev, [qNum]: updated }))
  }

  const handleNoteMistake = async (qNum: number, note: string) => {
    const m = paperMistakes[qNum]
    if (!m) return
    const updated = await api.patchMistake(m.id, { note })
    setPaperMistakes((prev) => ({ ...prev, [qNum]: updated }))
  }

  if (loading) {
    return (
      <div className="py-16 text-center text-sm text-[#5A626E] dark:text-[#9BA3B0]">
        正在加载试卷与精听原文...
      </div>
    )
  }

  if (error || !paper) {
    return (
      <div className="mx-auto max-w-2xl p-6 text-center">
        <p className="text-sm text-[#B83B3B] dark:text-rose-400">加载失败：{error || '试卷不存在'}</p>
        <button
          type="button"
          onClick={onBack}
          className="mt-4 rounded-xl bg-[#254E7A] px-4 py-2 text-xs font-semibold text-white"
        >
          返回题库
        </button>
      </div>
    )
  }

  const answeredCount = allQuestions.filter((q) => Boolean(answers[String(q.number)])).length
  const remainingSec = Math.max(0, examTotalSec - elapsedSec)
  const resultMap = new Map((attempt?.results ?? []).map((r) => [r.number, r]))

  const renderMaterialPane = () => {
    if (activeSection === 'listening') {
      const segs = paper.listening?.transcript_segments ?? []
      return (
        <div className="space-y-4" onMouseUp={handleTextMouseUp}>
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#E5DFD3] pb-3 dark:border-[#2E3542]">
            <div className="flex items-center gap-2 text-sm font-semibold">
              <FileText className="h-4 w-4 text-[#254E7A] dark:text-[#72A7E5]" />
              <span>听力精听原文</span>
            </div>
            <div className="inline-flex flex-wrap rounded-xl border border-[#E5DFD3] bg-[#FAF8F4] p-0.5 text-xs dark:border-[#2E3542] dark:bg-[#12151A]">
              {(
                [
                  ['blind', '盲听隐藏', EyeOff],
                  ['english', '英文原文', Eye],
                  ['analysis', '解析+依据高亮', Highlighter],
                ] as const
              ).map(([val, label, Icon]) => (
                <button
                  key={val}
                  type="button"
                  data-testid={`transcript-mode-${val}`}
                  onClick={() => setTranscriptMode(val)}
                  className={`inline-flex items-center gap-1 rounded-lg px-2 py-1 font-medium transition ${
                    transcriptMode === val
                      ? 'bg-[#254E7A] text-white dark:bg-[#72A7E5] dark:text-[#0E1319]'
                      : 'text-[#5A626E] hover:text-[#1E242B] dark:text-[#9BA3B0]'
                  }`}
                >
                  <Icon className="h-3.5 w-3.5" />
                  <span>{label}</span>
                </button>
              ))}
            </div>
          </div>

          {transcriptMode === 'blind' ? (
            <div className="rounded-2xl border border-dashed border-[#E5DFD3] bg-[#FAF8F4] p-6 text-center dark:border-[#2E3542] dark:bg-[#12151A]">
              <EyeOff className="mx-auto h-7 w-7 text-[#5A626E] dark:text-[#9BA3B0]" />
              <div className="mt-2 font-medium">当前为盲听模式（按 T 键随时切换显示原文）</div>
              <p className="mt-1 text-xs text-[#5A626E] dark:text-[#9BA3B0]">
                专注使用顶部精听播放器（Space 播放/暂停，←/→ 微调，A-B 循环复读）完成听力作答。
              </p>
            </div>
          ) : segs.length === 0 ? (
            <div className="rounded-2xl border border-dashed border-[#E5DFD3] bg-[#FAF8F4] p-6 text-sm text-[#5A626E] dark:border-[#2E3542] dark:bg-[#12151A] dark:text-[#9BA3B0]">
              本套试卷暂未提取到文字版听力原文，您仍可使用上方播放器进行盲听复读与对答案。
            </div>
          ) : (
            <div className="space-y-4">
              {segs.map((seg) => {
                const isLinked =
                  currentQuestionObj?.transcript_segment_id === seg.id ||
                  seg.question_numbers.includes(focusedQ)
                const activeQuote =
                  transcriptMode === 'analysis'
                    ? (isLinked && currentQuestionObj?.evidence_quote) || seg.evidence_quote
                    : null
                return (
                  <div
                    key={seg.id}
                    ref={(el) => {
                      segmentRefs.current[seg.id] = el
                    }}
                    className={`rounded-2xl border p-4 transition ${
                      isLinked
                        ? 'border-[#254E7A] bg-[#254E7A]/[0.04] ring-1 ring-[#254E7A]/20 dark:border-[#72A7E5] dark:bg-[#72A7E5]/[0.06]'
                        : 'border-[#E5DFD3] bg-white dark:border-[#2E3542] dark:bg-[#1A1F27]'
                    }`}
                  >
                    <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
                      <span className="text-xs font-bold uppercase tracking-wide text-[#254E7A] dark:text-[#72A7E5]">
                        {seg.label}
                      </span>
                      <div className="flex items-center gap-1.5 text-[11px] text-[#5A626E] dark:text-[#9BA3B0]">
                        {seg.speaker && <span>{seg.speaker}</span>}
                        {seg.question_numbers.length > 0 && (
                          <span className="rounded bg-[#F3EFE7] px-1.5 py-0.5 font-mono dark:bg-[#222833]">
                            Q{seg.question_numbers[0]}–Q{seg.question_numbers[seg.question_numbers.length - 1]}
                          </span>
                        )}
                      </div>
                    </div>
                    <p className="font-serif-academic whitespace-pre-line break-words text-[15px] leading-relaxed text-[#1E242B] dark:text-[#ECE9E2]">
                      {highlightEvidence(seg.text, activeQuote)}
                    </p>
                    {transcriptMode === 'analysis' && seg.translation && (
                      <div className="mt-3 border-t border-[#EFEAE0] pt-2.5 text-xs leading-relaxed text-[#5A626E] dark:border-[#252B36] dark:text-[#9BA3B0]">
                        <div className="mb-1 font-semibold text-[#1E242B] dark:text-[#ECE9E2]">中文参考译文</div>
                        <p className="whitespace-pre-line break-words">{seg.translation}</p>
                      </div>
                    )}
                  </div>
                )
              })}
            </div>
          )}
        </div>
      )
    }

    if (activeSection === 'reading_banked' && paper.reading_banked) {
      return (
        <div className="space-y-4" onMouseUp={handleTextMouseUp}>
          <div className="border-b border-[#E5DFD3] pb-2.5 text-sm font-semibold dark:border-[#2E3542]">
            Section A · 选词填空原文与词库（划词可加入生词本）
          </div>
          <div className="rounded-2xl border border-[#E5DFD3] bg-white p-4 dark:border-[#2E3542] dark:bg-[#1A1F27]">
            <p className="font-serif-academic whitespace-pre-line break-words text-[15px] leading-relaxed">
              {paper.reading_banked.passage}
            </p>
          </div>
          {Object.keys(paper.reading_banked.word_bank).length > 0 && (
            <div className="rounded-2xl border border-[#E5DFD3] bg-[#FAF8F4] p-4 dark:border-[#2E3542] dark:bg-[#12151A]">
              <div className="mb-2 text-xs font-semibold text-[#5A626E] dark:text-[#9BA3B0]">候选词库 (A–O)</div>
              <div className="grid grid-cols-2 gap-1.5 text-xs sm:grid-cols-3">
                {Object.entries(paper.reading_banked.word_bank).map(([k, w]) => (
                  <div key={k} className="truncate rounded-lg bg-white px-2.5 py-1.5 font-mono dark:bg-[#1A1F27]">
                    <span className="font-bold text-[#254E7A] dark:text-[#72A7E5]">{k})</span> {w}
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )
    }

    if (activeSection === 'reading_matching' && paper.reading_matching) {
      return (
        <div className="space-y-3" onMouseUp={handleTextMouseUp}>
          <div className="border-b border-[#E5DFD3] pb-2.5 dark:border-[#2E3542]">
            <div className="text-xs font-semibold text-[#254E7A] dark:text-[#72A7E5]">Section B · 长篇匹配文章</div>
            {paper.reading_matching.title && (
              <h3 className="font-serif-academic mt-1 break-words text-lg font-semibold">
                {paper.reading_matching.title}
              </h3>
            )}
          </div>
          {paper.reading_matching.paragraphs.map((para) => (
            <div
              key={para.label}
              className="rounded-2xl border border-[#E5DFD3] bg-white p-4 dark:border-[#2E3542] dark:bg-[#1A1F27]"
            >
              <span className="mr-2 inline-flex h-6 w-6 items-center justify-center rounded-md bg-[#254E7A] text-xs font-bold text-white dark:bg-[#72A7E5] dark:text-[#0E1319]">
                {para.label}
              </span>
              <span className="font-serif-academic break-words text-[15px] leading-relaxed">
                {highlightEvidence(para.text, currentQuestionObj?.evidence_quote)}
              </span>
            </div>
          ))}
        </div>
      )
    }

    if (activeSection === 'reading_careful' && paper.reading_careful) {
      return (
        <div className="space-y-4" onMouseUp={handleTextMouseUp}>
          <div className="border-b border-[#E5DFD3] pb-2.5 text-sm font-semibold dark:border-[#2E3542]">
            Section C · 仔细阅读文章（划词可加入生词本）
          </div>
          {paper.reading_careful.passages.map((pas) => {
            const active = currentQuestionObj?.passage_id === pas.id
            return (
              <div
                key={pas.id}
                className={`rounded-2xl border p-4 ${
                  active
                    ? 'border-[#254E7A] bg-white ring-1 ring-[#254E7A]/20 dark:border-[#72A7E5] dark:bg-[#1A1F27]'
                    : 'border-[#E5DFD3] bg-white dark:border-[#2E3542] dark:bg-[#1A1F27]'
                }`}
              >
                <div className="mb-2 text-xs font-bold uppercase tracking-wide text-[#254E7A] dark:text-[#72A7E5]">
                  {pas.label}
                </div>
                <p className="font-serif-academic whitespace-pre-line break-words text-[15px] leading-relaxed">
                  {highlightEvidence(pas.text, active ? currentQuestionObj?.evidence_quote : null)}
                </p>
              </div>
            )
          })}
        </div>
      )
    }

    return (
      <div className="space-y-4">
        <div className="border-b border-[#E5DFD3] pb-2.5 text-sm font-semibold dark:border-[#2E3542]">
          Part I 写作 & Part IV 翻译原题要求
        </div>
        {paper.writing && (
          <div className="rounded-2xl border border-[#E5DFD3] bg-white p-4 dark:border-[#2E3542] dark:bg-[#1A1F27]">
            <div className="text-xs font-bold uppercase text-[#254E7A] dark:text-[#72A7E5]">Part I · Writing</div>
            <p className="font-serif-academic mt-2 whitespace-pre-line break-words text-sm leading-relaxed">
              {paper.writing.prompt}
            </p>
            {(mode === 'practice' || attempt) && paper.writing.sample_essay && (
              <details className="mt-3 rounded-xl bg-[#FAF8F4] p-3 text-xs dark:bg-[#12151A]">
                <summary className="cursor-pointer font-semibold text-[#254E7A] dark:text-[#72A7E5]">
                  查看参考范文
                </summary>
                <p className="font-serif-academic mt-2 whitespace-pre-line break-words text-sm leading-relaxed">
                  {paper.writing.sample_essay}
                </p>
              </details>
            )}
          </div>
        )}
        {paper.translation && (
          <div className="rounded-2xl border border-[#E5DFD3] bg-white p-4 dark:border-[#2E3542] dark:bg-[#1A1F27]">
            <div className="text-xs font-bold uppercase text-[#254E7A] dark:text-[#72A7E5]">Part IV · Translation</div>
            <p className="mt-2 whitespace-pre-line break-words text-sm leading-relaxed">
              {paper.translation.source_text}
            </p>
            {(mode === 'practice' || attempt) && paper.translation.reference_translation && (
              <details className="mt-3 rounded-xl bg-[#FAF8F4] p-3 text-xs dark:bg-[#12151A]">
                <summary className="cursor-pointer font-semibold text-[#254E7A] dark:text-[#72A7E5]">
                  查看参考译文
                </summary>
                <p className="font-serif-academic mt-2 whitespace-pre-line break-words text-sm leading-relaxed">
                  {paper.translation.reference_translation}
                </p>
              </details>
            )}
          </div>
        )}
      </div>
    )
  }

  const renderAnswerSheet = () => (
    <div className="rounded-2xl border border-[#E5DFD3] bg-white p-3.5 dark:border-[#2E3542] dark:bg-[#1A1F27]">
      <div className="mb-2.5 flex flex-wrap items-center justify-between gap-2 text-xs font-semibold">
        <span>
          答题卡（已答 {answeredCount} / {allQuestions.length}）
        </span>
        <span className="text-[#5A626E] dark:text-[#9BA3B0]">点击题号快速定位</span>
      </div>
      <div className="grid grid-cols-6 gap-1.5 sm:grid-cols-10">
        {allQuestions.map((q) => {
          const userAns = answers[String(q.number)]
          const res = resultMap.get(q.number)
          const showInstant = mode === 'practice' && Boolean(userAns) && Boolean(q.answer)
          const isCorrect = res
            ? res.gradable
              ? res.is_correct
              : null
            : showInstant
              ? userAns === q.answer
              : null
          const isFocused = focusedQ === q.number
          return (
            <button
              key={q.number}
              type="button"
              onClick={() => jumpToQuestion(q, true)}
              className={`h-8 rounded-lg border text-xs font-semibold transition ${
                isFocused ? 'ring-2 ring-[#254E7A] dark:ring-[#72A7E5]' : ''
              } ${
                isCorrect === true
                  ? 'border-emerald-500 bg-emerald-50 text-emerald-800 dark:bg-emerald-950/50 dark:text-emerald-300'
                  : isCorrect === false
                    ? 'border-rose-500 bg-rose-50 text-rose-800 dark:bg-rose-950/50 dark:text-rose-300'
                    : userAns
                      ? 'border-[#254E7A] bg-[#254E7A] text-white dark:border-[#72A7E5] dark:bg-[#72A7E5] dark:text-[#0E1319]'
                      : 'border-[#E5DFD3] bg-[#FAF8F4] text-[#5A626E] dark:border-[#2E3542] dark:bg-[#12151A] dark:text-[#9BA3B0]'
              }`}
            >
              {q.number}
            </button>
          )
        })}
      </div>
    </div>
  )

  return (
    <div className="min-h-[calc(100vh-56px)] pb-12">
      {/* Top workspace header */}
      <div className="border-b border-[#E5DFD3] bg-white px-3 py-3 dark:border-[#2E3542] dark:bg-[#1A1F27] sm:px-5">
        <div className="mx-auto flex max-w-[1440px] flex-wrap items-center justify-between gap-2.5">
          <div className="flex min-w-0 items-center gap-2">
            <button
              type="button"
              onClick={onBack}
              className="inline-flex shrink-0 items-center gap-1 rounded-xl border border-[#E5DFD3] px-2.5 py-1.5 text-xs font-medium hover:bg-[#F3EFE7] dark:border-[#2E3542] dark:hover:bg-[#222833]"
            >
              <ArrowLeft className="h-3.5 w-3.5" />
              <span>返回</span>
            </button>
            <div className="min-w-0">
              <h2
                ref={workspaceHeadingRef}
                tabIndex={-1}
                data-testid="workspace-heading"
                className="font-serif-academic truncate rounded-md text-sm font-semibold focus:outline-none focus-visible:ring-2 focus-visible:ring-[#254E7A] sm:text-base dark:focus-visible:ring-[#72A7E5]"
              >
                {paper.title}
                {onlyQuestionNumbers?.length ? `（错题重刷 ${onlyQuestionNumbers.length} 题）` : ''}
              </h2>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {!attempt && !onlyQuestionNumbers?.length && (
              <div className="inline-flex rounded-xl border border-[#E5DFD3] bg-[#FAF8F4] p-0.5 text-xs dark:border-[#2E3542] dark:bg-[#12151A]">
                <button
                  type="button"
                  onClick={() => setMode('practice')}
                  className={`rounded-lg px-2.5 py-1 font-medium ${
                    mode === 'practice'
                      ? 'bg-[#254E7A] text-white dark:bg-[#72A7E5] dark:text-[#0E1319]'
                      : 'text-[#5A626E] dark:text-[#9BA3B0]'
                  }`}
                >
                  自由刷题
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setMode('exam')
                    setTranscriptMode('blind')
                  }}
                  className={`rounded-lg px-2.5 py-1 font-medium ${
                    mode === 'exam'
                      ? 'bg-[#254E7A] text-white dark:bg-[#72A7E5] dark:text-[#0E1319]'
                      : 'text-[#5A626E] dark:text-[#9BA3B0]'
                  }`}
                >
                  全真模考
                </button>
              </div>
            )}

            <div className="inline-flex items-center gap-1 rounded-xl border border-[#E5DFD3] bg-[#FAF8F4] px-2.5 py-1.5 font-mono text-xs font-semibold tabular-nums dark:border-[#2E3542] dark:bg-[#12151A]">
              <Clock className="h-3.5 w-3.5 text-[#254E7A] dark:text-[#72A7E5]" />
              <span>{mode === 'exam' ? fmtClock(remainingSec) : fmtClock(elapsedSec)}</span>
            </div>

            {!attempt ? (
              <button
                type="button"
                disabled={submitting}
                onClick={handleSubmit}
                data-testid="submit-attempt-btn"
                className="inline-flex items-center gap-1.5 rounded-xl bg-[#1F7A5A] px-3.5 py-1.5 text-xs font-semibold text-white shadow-xs transition hover:bg-[#186248] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#254E7A] disabled:opacity-50"
              >
                <Send className="h-3.5 w-3.5" />
                <span>{submitting ? '判分中...' : `交卷判分 (${answeredCount}/${allQuestions.length})`}</span>
              </button>
            ) : (
              <button
                type="button"
                onClick={() => {
                  setAttempt(null)
                  setAnswers({})
                  setElapsedSec(0)
                }}
                className="inline-flex items-center gap-1.5 rounded-xl border border-[#E5DFD3] bg-white px-3 py-1.5 text-xs font-semibold dark:border-[#2E3542] dark:bg-[#222833]"
              >
                <RotateCcw className="h-3.5 w-3.5" />
                <span>再刷一次</span>
              </button>
            )}
          </div>
        </div>
      </div>

      {/* Sticky Audio Player */}
      {paper.has_audio && (
        <AudioPlayerBar ref={playerRef} src={api.audioUrl(paper.id)} title={paper.title} />
      )}

      {/* Selection Vocab Capture Bar & Toast */}
      {(selectionDraft || vocabToast) && (
        <div className="fixed bottom-4 right-4 z-50 flex max-w-[calc(100vw-32px)] items-center gap-2 rounded-2xl border border-[#254E7A] bg-white px-4 py-2.5 text-xs shadow-2xl dark:border-[#72A7E5] dark:bg-[#1A1F27]">
          {vocabToast ? (
            <span className="font-semibold text-[#1F7A5A] dark:text-emerald-400">{vocabToast}</span>
          ) : (
            selectionDraft && (
              <>
                <span className="max-w-[160px] truncate font-serif-academic font-semibold">
                  “{selectionDraft.word}”
                </span>
                <button
                  type="button"
                  onClick={saveSelectionToVocab}
                  className="inline-flex shrink-0 items-center gap-1 rounded-lg bg-[#254E7A] px-2.5 py-1 font-semibold text-white dark:bg-[#72A7E5] dark:text-[#0E1319]"
                >
                  <BookmarkPlus className="h-3.5 w-3.5" />
                  <span>加入生词本</span>
                </button>
              </>
            )
          )}
        </div>
      )}

      <div className="mx-auto max-w-[1440px] px-3 pt-4 sm:px-5">
        {/* Post-Submit Review Banner */}
        {attempt && (
          <div
            data-testid="review-summary-card"
            className="mb-5 rounded-2xl border border-[#1F7A5A]/30 bg-white p-4 shadow-sm dark:border-emerald-700/40 dark:bg-[#1A1F27] sm:p-5"
          >
            <div className="flex flex-col justify-between gap-4 md:flex-row md:items-center">
              <div className="min-w-0 space-y-1.5">
                <div className="text-xs font-semibold uppercase tracking-wide text-[#1F7A5A] dark:text-emerald-400">
                  交卷复盘报告 · {attempt.gradable_total > 0 ? '已自动收录答错的有答案题至错题本' : '本卷客观题暂缺标准答案'}
                </div>

                {attempt.estimated_710 === null ? (
                  <div className="space-y-1">
                    <div
                      data-testid="score-status-label"
                      className="font-serif-academic text-lg font-bold text-amber-800 dark:text-amber-300 sm:text-xl"
                    >
                      暂不估分（缺少可判标准答案或未作答有答案题）
                    </div>
                    <div className="flex flex-wrap gap-x-3 gap-y-1 text-xs text-[#5A626E] dark:text-[#9BA3B0]">
                      <span>已答有答案题 {attempt.answered_gradable_count} / {attempt.gradable_total}</span>
                      {attempt.unanswered_gradable_count > 0 && (
                        <span>未答有答案题 {attempt.unanswered_gradable_count} 道</span>
                      )}
                      {attempt.ungradable_total > 0 && (
                        <span>无标准答案题 {attempt.ungradable_total} 道（未计入判分分母）</span>
                      )}
                      <span>写作与翻译：未评分（不计入估分）</span>
                    </div>
                  </div>
                ) : (
                  <div className="space-y-1">
                    <div className="flex flex-wrap items-baseline gap-2.5">
                      <span
                        data-testid="score-status-label"
                        className="font-serif-academic text-2xl font-bold text-[#254E7A] dark:text-[#72A7E5] sm:text-3xl"
                      >
                        {attempt.estimated_710}
                        <span className="ml-1 text-xs font-normal text-[#5A626E] dark:text-[#9BA3B0] sm:text-sm">
                          / {Math.round(attempt.objective_max_score || 497)} · 客观题参考估分（不含未评分写译）
                        </span>
                      </span>
                    </div>
                    <div className="flex flex-wrap gap-x-3 gap-y-1 text-xs text-[#5A626E] dark:text-[#9BA3B0]">
                      <span className="font-semibold text-[#1E242B] dark:text-[#ECE9E2]">
                        有答案客观题 {attempt.correct_count}/{attempt.gradable_total}（正确率{' '}
                        {attempt.accuracy !== null ? `${Math.round(attempt.accuracy * 100)}%` : '—'}）
                      </span>
                      <span>已答有答案题 {attempt.answered_gradable_count} 道</span>
                      {attempt.ungradable_total > 0 && (
                        <span>无标准答案题 {attempt.ungradable_total} 道（未计入分母）</span>
                      )}
                      <span>用时 {fmtClock(attempt.duration_sec)}</span>
                    </div>
                    <div className="flex flex-wrap gap-x-3 gap-y-1 text-xs text-[#5A626E] dark:text-[#9BA3B0]">
                      <span>听力客观分 {attempt.estimated_listening} / 248.5</span>
                      <span>阅读客观分 {attempt.estimated_reading} / 248.5</span>
                      <span>写作与翻译：未评分（不计入客观估分）</span>
                    </div>
                  </div>
                )}
              </div>

              {Object.values(attempt.section_breakdown).some((b) => b.total > 0) && (
                <div className="grid min-w-0 grid-cols-1 gap-2 sm:min-w-[240px] sm:grid-cols-2">
                  {Object.entries(attempt.section_breakdown)
                    .filter(([, bd]) => bd.total > 0)
                    .map(([sec, bd]) => (
                      <div
                        key={sec}
                        className="rounded-xl border border-[#E5DFD3] bg-[#FAF8F4] px-3 py-2 text-xs dark:border-[#2E3542] dark:bg-[#12151A]"
                      >
                        <div className="flex justify-between gap-2 font-semibold">
                          <span>{SECTION_LABELS[sec as SectionTab] ?? sec}</span>
                          <span>
                            {bd.correct}/{bd.total} ({Math.round(bd.accuracy * 100)}%)
                          </span>
                        </div>
                        <div className="mt-1.5 h-1.5 w-full overflow-hidden rounded-full bg-black/10 dark:bg-white/10">
                          <div
                            className="h-full rounded-full bg-[#1F7A5A] dark:bg-emerald-400"
                            style={{ width: `${Math.round(bd.accuracy * 100)}%` }}
                          />
                        </div>
                      </div>
                    ))}
                </div>
              )}
            </div>
          </div>
        )}

        {/* Section Tabs */}
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap gap-1.5" role="tablist" aria-label="试卷题型切换">
            {availableTabs.map((tab) => (
              <button
                key={tab}
                type="button"
                role="tab"
                aria-selected={activeSection === tab}
                onClick={() => {
                  setActiveSection(tab)
                  workspaceHeadingRef.current?.focus({ preventScroll: true })
                }}
                className={`rounded-xl px-3 py-1.5 text-xs font-semibold transition ${
                  activeSection === tab
                    ? 'bg-[#254E7A] text-white dark:bg-[#72A7E5] dark:text-[#0E1319]'
                    : 'border border-[#E5DFD3] bg-white text-[#5A626E] hover:bg-[#F3EFE7] dark:border-[#2E3542] dark:bg-[#1A1F27] dark:text-[#9BA3B0]'
                }`}
              >
                {SECTION_LABELS[tab]}
              </button>
            ))}
          </div>

          <button
            type="button"
            onClick={() => setSheetOpen((v) => !v)}
            className="hidden items-center gap-1 rounded-xl border border-[#E5DFD3] bg-white px-3 py-1.5 text-xs font-medium text-[#5A626E] hover:bg-[#F3EFE7] dark:border-[#2E3542] dark:bg-[#1A1F27] dark:text-[#9BA3B0] md:inline-flex"
          >
            <ListChecks className="h-3.5 w-3.5" />
            <span>答题卡</span>
            {sheetOpen ? <ChevronUp className="h-3.5 w-3.5" /> : <ChevronDown className="h-3.5 w-3.5" />}
          </button>
        </div>

        {/* Mobile <768px Tabs: 题目 / 原文 / 答题卡 */}
        <div
          className="mb-3 grid grid-cols-3 gap-1.5 rounded-xl border border-[#E5DFD3] bg-white p-1 dark:border-[#2E3542] dark:bg-[#1A1F27] md:hidden"
          role="tablist"
          aria-label="移动端视图切换"
        >
          {(
            [
              ['questions', '题目'],
              ['material', '原文 / 材料'],
              ['sheet', `答题卡 (${answeredCount}/${allQuestions.length})`],
            ] as const
          ).map(([key, label]) => (
            <button
              key={key}
              type="button"
              role="tab"
              aria-selected={mobileTab === key}
              data-testid={`mobile-tab-${key}`}
              onClick={() => {
                setMobileTab(key)
                workspaceHeadingRef.current?.focus({ preventScroll: true })
              }}
              className={`rounded-lg px-1 py-1.5 text-xs font-semibold ${
                mobileTab === key
                  ? 'bg-[#254E7A] text-white dark:bg-[#72A7E5] dark:text-[#0E1319]'
                  : 'text-[#5A626E] dark:text-[#9BA3B0]'
              }`}
            >
              {label}
            </button>
          ))}
        </div>

        {sheetOpen && <div className="mb-4 hidden md:block">{renderAnswerSheet()}</div>}
        {mobileTab === 'sheet' && <div className="md:hidden">{renderAnswerSheet()}</div>}

        {/* Dual-pane Workspace */}
        <div className="grid grid-cols-1 gap-5 md:grid-cols-12">
          <div
            className={`min-w-0 md:col-span-6 md:block md:max-h-[calc(100vh-210px)] md:overflow-y-auto md:pr-2 ${
              mobileTab === 'material' ? 'block' : 'hidden'
            }`}
          >
            {renderMaterialPane()}
          </div>

          <div
            className={`min-w-0 md:col-span-6 md:block md:max-h-[calc(100vh-210px)] md:overflow-y-auto md:pl-1 ${
              mobileTab === 'questions' ? 'block' : 'hidden'
            }`}
          >
            {activeSection === 'subjective' ? (
              <div className="space-y-4">
                {paper.writing && (
                  <div className="rounded-2xl border border-[#E5DFD3] bg-white p-4 dark:border-[#2E3542] dark:bg-[#1A1F27]">
                    <div className="mb-2 flex items-center justify-between text-xs font-semibold">
                      <span>Part I · Writing 作文草稿（M1 仅本地记录，暂不自动评分）</span>
                      <span className="font-mono text-[#5A626E] dark:text-[#9BA3B0]">
                        {writingText.trim() ? writingText.trim().split(/\s+/).length : 0} words
                      </span>
                    </div>
                    <textarea
                      rows={8}
                      value={writingText}
                      onChange={(e) => setWritingText(e.target.value)}
                      placeholder="在此撰写英文作文（建议 120–200 词）..."
                      className="w-full rounded-xl border border-[#E5DFD3] bg-[#FAF8F4] p-3 font-serif-academic text-sm leading-relaxed outline-none focus:border-[#254E7A] dark:border-[#2E3542] dark:bg-[#12151A]"
                    />
                  </div>
                )}
                {paper.translation && (
                  <div className="rounded-2xl border border-[#E5DFD3] bg-white p-4 dark:border-[#2E3542] dark:bg-[#1A1F27]">
                    <div className="mb-2 flex items-center justify-between text-xs font-semibold">
                      <span>Part IV · Translation 翻译草稿（M1 仅本地记录，暂不自动评分）</span>
                      <span className="font-mono text-[#5A626E] dark:text-[#9BA3B0]">
                        {translationText.trim() ? translationText.trim().split(/\s+/).length : 0} words
                      </span>
                    </div>
                    <textarea
                      rows={7}
                      value={translationText}
                      onChange={(e) => setTranslationText(e.target.value)}
                      placeholder="在此输入英文翻译..."
                      className="w-full rounded-xl border border-[#E5DFD3] bg-[#FAF8F4] p-3 font-serif-academic text-sm leading-relaxed outline-none focus:border-[#254E7A] dark:border-[#2E3542] dark:bg-[#12151A]"
                    />
                  </div>
                )}
              </div>
            ) : (
              <div className="space-y-3.5" onMouseUp={handleTextMouseUp}>
                {sectionQuestions.map((q) => {
                  const userAns = answers[String(q.number)] ?? ''
                  const gradeRes = resultMap.get(q.number)
                  const reveal = Boolean(attempt) || (mode === 'practice' && Boolean(userAns))
                  const isFocused = focusedQ === q.number
                  const mistakeRec = paperMistakes[q.number]

                  return (
                    <div
                      key={q.number}
                      ref={(el) => {
                        questionRefs.current[q.number] = el
                      }}
                      tabIndex={-1}
                      onClick={() => setFocusedQ(q.number)}
                      onFocus={() => setFocusedQ(q.number)}
                      data-testid={`question-card-${q.number}`}
                      className={`rounded-2xl border p-4 transition focus:outline-none focus:ring-2 focus:ring-[#254E7A] focus-visible:ring-2 focus-visible:ring-[#254E7A] dark:focus:ring-[#72A7E5] dark:focus-visible:ring-[#72A7E5] ${
                        isFocused
                          ? 'border-[#254E7A] bg-white shadow-sm ring-1 ring-[#254E7A]/20 dark:border-[#72A7E5] dark:bg-[#1A1F27]'
                          : 'border-[#E5DFD3] bg-white dark:border-[#2E3542] dark:bg-[#1A1F27]'
                      }`}
                    >
                      <div className="mb-2.5 flex items-start justify-between gap-2">
                        <div className="min-w-0 break-words text-sm font-semibold leading-snug">
                          <span className="mr-2 inline-flex h-6 min-w-6 items-center justify-center rounded-md bg-[#F3EFE7] px-1.5 font-mono text-xs text-[#254E7A] dark:bg-[#222833] dark:text-[#72A7E5]">
                            {q.number}
                          </span>
                          <span className="font-serif-academic">{q.prompt}</span>
                        </div>
                        {reveal && q.answer && (
                          <span className="shrink-0">
                            {(gradeRes ? gradeRes.is_correct : userAns === q.answer) ? (
                              <CheckCircle2 className="h-5 w-5 text-[#1F7A5A] dark:text-emerald-400" />
                            ) : (
                              <XCircle className="h-5 w-5 text-[#B83B3B] dark:text-rose-400" />
                            )}
                          </span>
                        )}
                      </div>

                      <div className="grid grid-cols-1 gap-1.5">
                        {Object.entries(q.options).map(([optKey, optText]) => {
                          const selected = userAns === optKey
                          const isAnswer = reveal && q.answer === optKey
                          const isWrongSelected = reveal && selected && q.answer && q.answer !== optKey

                          return (
                            <button
                              key={optKey}
                              type="button"
                              disabled={Boolean(attempt)}
                              onClick={(e) => {
                                e.stopPropagation()
                                selectAnswer(q.number, optKey)
                              }}
                              data-testid={`q-${q.number}-opt-${optKey}`}
                              className={`flex min-w-0 items-start gap-2.5 rounded-xl border px-3 py-2 text-left text-xs leading-relaxed transition sm:text-sm ${
                                isAnswer
                                  ? 'border-emerald-500 bg-emerald-50 text-emerald-950 dark:border-emerald-500/70 dark:bg-emerald-950/40 dark:text-emerald-200'
                                  : isWrongSelected
                                    ? 'border-rose-500 bg-rose-50 text-rose-950 dark:border-rose-500/70 dark:bg-rose-950/40 dark:text-rose-200'
                                    : selected
                                      ? 'border-[#254E7A] bg-[#254E7A]/10 text-[#1E242B] dark:border-[#72A7E5] dark:bg-[#72A7E5]/15 dark:text-white'
                                      : 'border-[#E5DFD3] bg-[#FAF8F4]/70 hover:border-[#254E7A]/40 dark:border-[#2E3542] dark:bg-[#12151A]/70'
                              }`}
                            >
                              <span className="mt-0.5 shrink-0 font-mono text-xs font-bold">{optKey})</span>
                              <span className="min-w-0 flex-1 break-words">{optText}</span>
                              {isAnswer && <Check className="mt-0.5 h-4 w-4 shrink-0 text-emerald-600" />}
                            </button>
                          )
                        })}
                      </div>

                      {reveal && (
                        <div className="mt-3 rounded-xl bg-[#FAF8F4] p-3 text-xs leading-relaxed dark:bg-[#12151A]">
                          <div className="flex flex-wrap items-center gap-2 font-semibold">
                            {q.answer ? (
                              <span>
                                标准答案：
                                <span className="text-[#1F7A5A] dark:text-emerald-400">{q.answer}</span>
                              </span>
                            ) : (
                              <span className="text-amber-800 dark:text-amber-300">
                                该题暂缺标准答案（未计入判分分母）
                              </span>
                            )}
                            {userAns && <span>· 你的选择：{userAns}</span>}
                          </div>
                          {q.evidence_quote && (
                            <div className="mt-1.5 break-words rounded-lg bg-amber-100/70 px-2.5 py-1.5 font-serif-academic text-amber-950 dark:bg-amber-950/40 dark:text-amber-200">
                              依据句：{q.evidence_quote}
                            </div>
                          )}
                          {q.explanation && (
                            <p className="mt-1.5 break-words text-[#5A626E] dark:text-[#9BA3B0]">
                              {q.explanation}
                            </p>
                          )}

                          {attempt && mistakeRec && (
                            <div className="mt-2.5 border-t border-[#E5DFD3] pt-2.5 dark:border-[#2E3542]">
                              <div className="flex flex-wrap items-center gap-1.5">
                                <span className="font-semibold text-[#B83B3B] dark:text-rose-400">错因打标：</span>
                                {REASON_TAGS.map((tag) => (
                                  <button
                                    key={tag}
                                    type="button"
                                    onClick={(e) => {
                                      e.stopPropagation()
                                      handleTagMistake(q.number, tag)
                                    }}
                                    className={`rounded-full border px-2.5 py-0.5 text-[11px] font-medium transition ${
                                      mistakeRec.reason_tag === tag
                                        ? 'border-[#B83B3B] bg-[#B83B3B] text-white'
                                        : 'border-[#E5DFD3] bg-white text-[#5A626E] dark:border-[#2E3542] dark:bg-[#1A1F27] dark:text-[#9BA3B0]'
                                    }`}
                                  >
                                    {tag}
                                  </button>
                                ))}
                              </div>
                              <input
                                type="text"
                                defaultValue={mistakeRec.note}
                                onClick={(e) => e.stopPropagation()}
                                onBlur={(e) => handleNoteMistake(q.number, e.target.value)}
                                placeholder="写一条错题笔记（失焦自动保存）..."
                                className="mt-2 w-full rounded-lg border border-[#E5DFD3] bg-white px-2.5 py-1.5 text-xs outline-none focus:border-[#254E7A] dark:border-[#2E3542] dark:bg-[#1A1F27]"
                              />
                            </div>
                          )}
                        </div>
                      )}
                    </div>
                  )
                })}
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  )
}
