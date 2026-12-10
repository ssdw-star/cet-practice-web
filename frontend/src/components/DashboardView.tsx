import { useMemo, useState } from 'react'
import {
  Search,
  Headphones,
  FileText,
  BookOpen,
  PlayCircle,
  Clock,
  CheckCircle2,
  Database,
  AlertTriangle,
  Bookmark,
  Sparkles,
} from 'lucide-react'
import type { PaperSummary, PracticeMode, StatsResponse } from '../types'

interface Props {
  papers: PaperSummary[]
  stats: StatsResponse | null
  loading: boolean
  onStartPaper: (paperId: string, mode: PracticeMode) => void
  onOpenSources: () => void
  onGoMistakes: () => void
  onGoVocab: () => void
}

export function DashboardView({
  papers,
  stats,
  loading,
  onStartPaper,
  onOpenSources,
  onGoMistakes,
  onGoVocab,
}: Props) {
  const [level, setLevel] = useState<'ALL' | 'CET4' | 'CET6'>('ALL')
  const [year, setYear] = useState<string>('ALL')
  const [coverage, setCoverage] = useState<string>('ALL')
  const [audioOnly, setAudioOnly] = useState(false)
  const [query, setQuery] = useState('')

  const years = useMemo(() => {
    const s = new Set<number>()
    papers.forEach((p) => {
      if (level === 'ALL' || p.level === level) s.add(p.year)
    })
    return Array.from(s).sort((a, b) => b - a)
  }, [papers, level])

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase()
    return papers.filter((p) => {
      if (level !== 'ALL' && p.level !== level) return false
      if (year !== 'ALL' && p.year !== Number(year)) return false
      if (coverage !== 'ALL' && p.coverage !== coverage) return false
      if (audioOnly && !p.has_audio) return false
      if (q) {
        const hay = `${p.title} ${p.id} ${p.year} ${p.source_meta.source_ref}`.toLowerCase()
        if (!hay.includes(q)) return false
      }
      return true
    })
  }, [papers, level, year, coverage, audioOnly, query])

  const lastAttempt = stats?.last_attempt

  return (
    <div className="mx-auto max-w-7xl space-y-6 px-4 py-6 sm:px-6 lg:px-8">
      {/* Hero / Level switch + Sources trigger */}
      <div className="flex flex-col justify-between gap-4 rounded-2xl border border-[#E5DFD3] bg-white p-5 shadow-xs dark:border-[#2E3542] dark:bg-[#1A1F27] sm:flex-row sm:items-center">
        <div>
          <div className="inline-flex items-center gap-1.5 rounded-full bg-[#F3EFE7] px-2.5 py-0.5 text-xs font-medium text-[#254E7A] dark:bg-[#222833] dark:text-[#72A7E5]">
            <Sparkles className="h-3.5 w-3.5" />
            <span>本机及家庭局域网自用 · 纸感学术精听工作台</span>
          </div>
          <h1 className="font-serif-academic mt-2 text-2xl font-semibold tracking-tight sm:text-3xl">
            英语四六级历年真题库
          </h1>
          <p className="mt-1 text-sm text-[#5A626E] dark:text-[#9BA3B0]">
            收录 {stats?.library.total_papers ?? papers.length} 套真实真题（CET-4 {stats?.library.cet4_papers ?? 0} 套 · CET-6{' '}
            {stats?.library.cet6_papers ?? 0} 套），支持 206 精听复读、双栏对照、710 估分与错题沉淀。
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="inline-flex rounded-xl border border-[#E5DFD3] bg-[#FAF8F4] p-1 dark:border-[#2E3542] dark:bg-[#12151A]">
            {(['ALL', 'CET4', 'CET6'] as const).map((lv) => (
              <button
                key={lv}
                type="button"
                onClick={() => {
                  setLevel(lv)
                  setYear('ALL')
                }}
                data-testid={`level-tab-${lv}`}
                className={`rounded-lg px-3.5 py-1.5 text-xs font-semibold transition ${
                  level === lv
                    ? 'bg-[#254E7A] text-white shadow-xs dark:bg-[#72A7E5] dark:text-[#0E1319]'
                    : 'text-[#5A626E] hover:text-[#1E242B] dark:text-[#9BA3B0] dark:hover:text-white'
                }`}
              >
                {lv === 'ALL' ? '全部' : lv === 'CET4' ? 'CET-4 四级' : 'CET-6 六级'}
              </button>
            ))}
          </div>

          <button
            type="button"
            onClick={onOpenSources}
            data-testid="open-sources-btn"
            className="inline-flex items-center gap-1.5 rounded-xl border border-[#E5DFD3] bg-white px-3 py-2 text-xs font-medium text-[#1E242B] transition hover:bg-[#F3EFE7] dark:border-[#2E3542] dark:bg-[#222833] dark:text-[#ECE9E2]"
          >
            <Database className="h-3.5 w-3.5 text-[#254E7A] dark:text-[#72A7E5]" />
            <span>数据覆盖与来源说明</span>
          </button>
        </div>
      </div>

      {/* Stat Cards */}
      <div className="grid grid-cols-2 gap-3 sm:gap-4 lg:grid-cols-4">
        <div className="rounded-2xl border border-[#E5DFD3] bg-white p-4 shadow-xs dark:border-[#2E3542] dark:bg-[#1A1F27]">
          <div className="flex items-center justify-between text-xs text-[#5A626E] dark:text-[#9BA3B0]">
            <span>已完成套卷</span>
            <CheckCircle2 className="h-4 w-4 text-[#1F7A5A] dark:text-emerald-400" />
          </div>
          <div className="mt-2 text-2xl font-bold">{stats?.completed_papers ?? 0}</div>
          <div className="mt-0.5 text-xs text-[#5A626E] dark:text-[#9BA3B0]">
            累计交卷 {stats?.total_attempts ?? 0} 次
          </div>
        </div>

        <div className="rounded-2xl border border-[#E5DFD3] bg-white p-4 shadow-xs dark:border-[#2E3542] dark:bg-[#1A1F27]">
          <div className="flex items-center justify-between text-xs text-[#5A626E] dark:text-[#9BA3B0]">
            <span>平均正确率</span>
            <BookOpen className="h-4 w-4 text-[#254E7A] dark:text-[#72A7E5]" />
          </div>
          <div className="mt-2 text-2xl font-bold">
            {stats && stats.total_attempts > 0 ? `${Math.round(stats.avg_accuracy * 100)}%` : '—'}
          </div>
          <div className="mt-0.5 text-xs text-[#5A626E] dark:text-[#9BA3B0]">
            平均客观估分 {stats?.avg_estimated_710 ? `${stats.avg_estimated_710} / 497` : '暂无'}
          </div>
        </div>

        <button
          type="button"
          onClick={onGoMistakes}
          className="rounded-2xl border border-[#E5DFD3] bg-white p-4 text-left shadow-xs transition hover:border-[#254E7A]/40 dark:border-[#2E3542] dark:bg-[#1A1F27]"
        >
          <div className="flex items-center justify-between text-xs text-[#5A626E] dark:text-[#9BA3B0]">
            <span>待复盘错题</span>
            <AlertTriangle className="h-4 w-4 text-amber-600 dark:text-amber-400" />
          </div>
          <div className="mt-2 text-2xl font-bold text-[#B83B3B] dark:text-rose-400">
            {stats?.unmastered_mistakes ?? 0}
          </div>
          <div className="mt-0.5 text-xs text-[#5A626E] dark:text-[#9BA3B0]">
            共收录 {stats?.total_mistakes ?? 0} 题 · 点击进入复盘
          </div>
        </button>

        <button
          type="button"
          onClick={onGoVocab}
          className="rounded-2xl border border-[#E5DFD3] bg-white p-4 text-left shadow-xs transition hover:border-[#254E7A]/40 dark:border-[#2E3542] dark:bg-[#1A1F27]"
        >
          <div className="flex items-center justify-between text-xs text-[#5A626E] dark:text-[#9BA3B0]">
            <span>生词本</span>
            <Bookmark className="h-4 w-4 text-[#254E7A] dark:text-[#72A7E5]" />
          </div>
          <div className="mt-2 text-2xl font-bold">{stats?.vocab_count ?? 0}</div>
          <div className="mt-0.5 text-xs text-[#5A626E] dark:text-[#9BA3B0]">
            原文划词一键收藏
          </div>
        </button>
      </div>

      {/* Continue Last Attempt */}
      {lastAttempt && (
        <div className="flex flex-col justify-between gap-3 rounded-2xl border border-[#254E7A]/25 bg-gradient-to-r from-[#254E7A]/8 to-transparent p-4 dark:border-[#72A7E5]/25 dark:from-[#72A7E5]/10 sm:flex-row sm:items-center">
          <div className="space-y-0.5">
            <div className="text-xs font-semibold uppercase tracking-wide text-[#254E7A] dark:text-[#72A7E5]">
              继续上次刷题
            </div>
            <div className="font-serif-academic text-base font-semibold">
              {lastAttempt.paper_title}
            </div>
            <div className="text-xs text-[#5A626E] dark:text-[#9BA3B0]">
              上次正确率{' '}
              {lastAttempt.accuracy !== null ? `${Math.round(lastAttempt.accuracy * 100)}%` : '暂不估分'} ·{' '}
              {lastAttempt.estimated_710 !== null ? `客观估分 ${lastAttempt.estimated_710}` : '暂不估分'} ·{' '}
              {lastAttempt.submitted_at.slice(0, 16).replace('T', ' ')}
            </div>
          </div>
          <button
            type="button"
            onClick={() => onStartPaper(lastAttempt.paper_id, 'practice')}
            className="inline-flex shrink-0 items-center justify-center gap-1.5 rounded-xl bg-[#254E7A] px-4 py-2 text-xs font-semibold text-white transition hover:bg-[#1D3E63] dark:bg-[#72A7E5] dark:text-[#0E1319]"
          >
            <PlayCircle className="h-4 w-4" />
            <span>继续精听刷题</span>
          </button>
        </div>
      )}

      {/* Filters Toolbar */}
      <div className="flex flex-col gap-3 rounded-2xl border border-[#E5DFD3] bg-white p-3.5 dark:border-[#2E3542] dark:bg-[#1A1F27] md:flex-row md:items-center">
        <div className="relative flex-1">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#5A626E] dark:text-[#9BA3B0]" />
          <input
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="搜索年份、试卷名称或来源（如 2025、2023年12月、六级）..."
            className="w-full rounded-xl border border-[#E5DFD3] bg-[#FAF8F4] py-2 pl-9 pr-3 text-sm outline-none transition focus:border-[#254E7A] dark:border-[#2E3542] dark:bg-[#12151A] dark:focus:border-[#72A7E5]"
          />
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            aria-label="按年份筛选"
            value={year}
            onChange={(e) => setYear(e.target.value)}
            className="rounded-xl border border-[#E5DFD3] bg-[#FAF8F4] px-3 py-2 text-xs font-medium dark:border-[#2E3542] dark:bg-[#12151A]"
          >
            <option value="ALL">全部年份</option>
            {years.map((y) => (
              <option key={y} value={String(y)}>
                {y} 年
              </option>
            ))}
          </select>

          <select
            aria-label="按覆盖度筛选"
            value={coverage}
            onChange={(e) => setCoverage(e.target.value)}
            className="rounded-xl border border-[#E5DFD3] bg-[#FAF8F4] px-3 py-2 text-xs font-medium dark:border-[#2E3542] dark:bg-[#12151A]"
          >
            <option value="ALL">全部覆盖度</option>
            <option value="full_paper">完整真题</option>
            <option value="listening_only">听力专项</option>
            <option value="partial">部分真题</option>
          </select>

          <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-xl border border-[#E5DFD3] bg-[#FAF8F4] px-3 py-2 text-xs font-medium dark:border-[#2E3542] dark:bg-[#12151A]">
            <input
              type="checkbox"
              checked={audioOnly}
              onChange={(e) => setAudioOnly(e.target.checked)}
              className="accent-[#254E7A]"
            />
            <span>仅看含音频</span>
          </label>
        </div>
      </div>

      {/* Papers Grid */}
      {loading ? (
        <div className="py-12 text-center text-sm text-[#5A626E] dark:text-[#9BA3B0]">
          正在加载真题库...
        </div>
      ) : filtered.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-[#E5DFD3] bg-white p-10 text-center text-sm text-[#5A626E] dark:border-[#2E3542] dark:bg-[#1A1F27] dark:text-[#9BA3B0]">
          当前筛选条件下暂无匹配的试卷，请尝试切换级别或清空搜索词。
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
          {filtered.map((paper) => (
            <div
              key={paper.id}
              data-testid={`paper-card-${paper.id}`}
              className="flex flex-col justify-between rounded-2xl border border-[#E5DFD3] bg-white p-4 shadow-xs transition hover:border-[#254E7A]/50 hover:shadow-md dark:border-[#2E3542] dark:bg-[#1A1F27] dark:hover:border-[#72A7E5]/50"
            >
              <div>
                <div className="flex flex-wrap items-center gap-1.5 text-[11px] font-semibold">
                  <span
                    className={`rounded-md px-2 py-0.5 ${
                      paper.level === 'CET6'
                        ? 'bg-indigo-100 text-indigo-800 dark:bg-indigo-950/60 dark:text-indigo-300'
                        : 'bg-sky-100 text-sky-800 dark:bg-sky-950/60 dark:text-sky-300'
                    }`}
                  >
                    {paper.level}
                  </span>

                  {paper.coverage === 'full_paper' && (
                    <span className="rounded-md bg-emerald-100 px-2 py-0.5 text-emerald-800 dark:bg-emerald-950/60 dark:text-emerald-300">
                      完整真题
                    </span>
                  )}
                  {paper.coverage === 'listening_only' && (
                    <span className="rounded-md bg-amber-100 px-2 py-0.5 text-amber-800 dark:bg-amber-950/60 dark:text-amber-300">
                      听力专项
                    </span>
                  )}
                  {paper.coverage === 'partial' && (
                    <span className="rounded-md bg-stone-100 px-2 py-0.5 text-stone-700 dark:bg-stone-800 dark:text-stone-300">
                      部分真题
                    </span>
                  )}

                  {paper.has_audio && (
                    <span className="inline-flex items-center gap-0.5 rounded-md bg-[#254E7A]/10 px-2 py-0.5 text-[#254E7A] dark:bg-[#72A7E5]/15 dark:text-[#72A7E5]">
                      <Headphones className="h-3 w-3" />
                      含音频
                    </span>
                  )}

                  {paper.has_transcript && (
                    <span className="inline-flex items-center gap-0.5 rounded-md bg-teal-100 px-2 py-0.5 text-teal-800 dark:bg-teal-950/60 dark:text-teal-300">
                      <FileText className="h-3 w-3" />
                      含原文
                    </span>
                  )}
                </div>

                <h3 className="font-serif-academic mt-2.5 text-base font-semibold leading-snug">
                  {paper.title}
                </h3>

                <div className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-[#5A626E] dark:text-[#9BA3B0]">
                  <span>客观题 {paper.objective_question_count} 道</span>
                  <span>可判分 {paper.answer_count} 道</span>
                  <span>
                    {paper.source_meta.source_type === 'local' ? '本地导入' : '开源补充'}
                  </span>
                </div>

                {paper.attempts_count > 0 && (
                  <div className="mt-2.5 rounded-xl bg-[#FAF8F4] px-3 py-1.5 text-xs text-[#5A626E] dark:bg-[#12151A] dark:text-[#9BA3B0]">
                    已刷 {paper.attempts_count} 次 · 最高{' '}
                    <span className="font-semibold text-[#1F7A5A] dark:text-emerald-400">
                      {Math.round((paper.best_accuracy ?? 0) * 100)}%
                    </span>
                    {paper.best_estimated_710 ? ` · 估分 ${paper.best_estimated_710}` : ''}
                  </div>
                )}
              </div>

              <div className="mt-4 flex items-center gap-2 border-t border-[#EFEAE0] pt-3 dark:border-[#252B36]">
                <button
                  type="button"
                  onClick={() => onStartPaper(paper.id, 'practice')}
                  className="flex flex-1 items-center justify-center gap-1.5 rounded-xl bg-[#254E7A] px-3 py-2 text-xs font-semibold text-white transition hover:bg-[#1D3E63] dark:bg-[#72A7E5] dark:text-[#0E1319]"
                >
                  <BookOpen className="h-3.5 w-3.5" />
                  <span>自由刷题</span>
                </button>
                <button
                  type="button"
                  onClick={() => onStartPaper(paper.id, 'exam')}
                  className="flex flex-1 items-center justify-center gap-1.5 rounded-xl border border-[#E5DFD3] bg-[#FAF8F4] px-3 py-2 text-xs font-semibold text-[#1E242B] transition hover:bg-[#F3EFE7] dark:border-[#2E3542] dark:bg-[#222833] dark:text-[#ECE9E2]"
                >
                  <Clock className="h-3.5 w-3.5" />
                  <span>全真模考</span>
                </button>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
