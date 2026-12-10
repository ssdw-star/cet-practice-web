import { useEffect, useMemo, useState } from 'react'
import { CheckCircle2, RotateCcw, Search, Trash2 } from 'lucide-react'
import { api } from '../api'
import type { MistakeRecord, ReasonTagType } from '../types'

interface Props {
  onRedoMistakes: (paperId: string, questionNumbers: number[]) => void
  onStatsChanged: () => void
}

const REASON_TAGS: ReasonTagType[] = ['没听清', '生词', '定位偏', '干扰项']

const SECTION_NAMES: Record<string, string> = {
  listening: '听力',
  reading_banked: '选词填空',
  reading_matching: '长篇匹配',
  reading_careful: '仔细阅读',
}

export function MistakesView({ onRedoMistakes, onStatsChanged }: Props) {
  const [items, setItems] = useState<MistakeRecord[]>([])
  const [loading, setLoading] = useState(true)
  const [level, setLevel] = useState<string>('')
  const [section, setSection] = useState<string>('')
  const [reasonTag, setReasonTag] = useState<string>('')
  const [masteredFilter, setMasteredFilter] = useState<'unmastered' | 'all' | 'mastered'>('unmastered')
  const [query, setQuery] = useState('')

  const load = () => {
    setLoading(true)
    api
      .getMistakes({
        level: level || undefined,
        section: section || undefined,
        reason_tag: reasonTag || undefined,
        mastered:
          masteredFilter === 'all' ? undefined : masteredFilter === 'mastered',
        q: query.trim() || undefined,
      })
      .then(setItems)
      .finally(() => setLoading(false))
  }

  useEffect(() => {
    load()
  }, [level, section, reasonTag, masteredFilter, query])

  const groupedByPaper = useMemo(() => {
    const map = new Map<string, { title: string; qNums: number[] }>()
    items.forEach((m) => {
      const entry = map.get(m.paper_id) ?? { title: m.paper_title, qNums: [] }
      entry.qNums.push(m.question_number)
      map.set(m.paper_id, entry)
    })
    return Array.from(map.entries())
  }, [items])

  const handlePatch = async (
    id: number,
    patch: { reason_tag?: ReasonTagType; note?: string; mastered?: boolean }
  ) => {
    const updated = await api.patchMistake(id, patch)
    setItems((prev) => prev.map((m) => (m.id === id ? updated : m)))
    onStatsChanged()
  }

  const handleDelete = async (id: number) => {
    await api.deleteMistake(id)
    setItems((prev) => prev.filter((m) => m.id !== id))
    onStatsChanged()
  }

  return (
    <div className="mx-auto max-w-6xl space-y-5 px-4 py-6 sm:px-6">
      <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-center">
        <div>
          <h1 className="font-serif-academic text-2xl font-semibold">错题复盘本</h1>
          <p className="text-sm text-[#5A626E] dark:text-[#9BA3B0]">
            按级别、题型与错因筛选，支持记录个人反思并一键开启「只重刷错题」模式。
          </p>
        </div>
        {groupedByPaper.length > 0 && (
          <button
            type="button"
            onClick={() => {
              const [pid, info] = groupedByPaper[0]
              onRedoMistakes(pid, info.qNums)
            }}
            className="inline-flex items-center gap-1.5 rounded-xl bg-[#254E7A] px-4 py-2 text-xs font-semibold text-white hover:bg-[#1D3E63] dark:bg-[#72A7E5] dark:text-[#0E1319]"
          >
            <RotateCcw className="h-4 w-4" />
            <span>只重刷当前试卷错题 ({groupedByPaper[0][1].qNums.length} 题)</span>
          </button>
        )}
      </div>

      {/* Filters */}
      <div className="flex flex-wrap items-center gap-2 rounded-2xl border border-[#E5DFD3] bg-white p-3.5 dark:border-[#2E3542] dark:bg-[#1A1F27]">
        <div className="relative min-w-[200px] flex-1">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#5A626E]" />
          <input
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="搜索题干、试卷或笔记..."
            className="w-full rounded-xl border border-[#E5DFD3] bg-[#FAF8F4] py-1.5 pl-9 pr-3 text-xs outline-none dark:border-[#2E3542] dark:bg-[#12151A]"
          />
        </div>

        <select
          value={level}
          onChange={(e) => setLevel(e.target.value)}
          className="rounded-xl border border-[#E5DFD3] bg-[#FAF8F4] px-2.5 py-1.5 text-xs dark:border-[#2E3542] dark:bg-[#12151A]"
        >
          <option value="">全部级别</option>
          <option value="CET4">CET-4</option>
          <option value="CET6">CET-6</option>
        </select>

        <select
          value={section}
          onChange={(e) => setSection(e.target.value)}
          className="rounded-xl border border-[#E5DFD3] bg-[#FAF8F4] px-2.5 py-1.5 text-xs dark:border-[#2E3542] dark:bg-[#12151A]"
        >
          <option value="">全部题型</option>
          <option value="listening">听力</option>
          <option value="reading_banked">选词填空</option>
          <option value="reading_matching">长篇匹配</option>
          <option value="reading_careful">仔细阅读</option>
        </select>

        <select
          value={reasonTag}
          onChange={(e) => setReasonTag(e.target.value)}
          className="rounded-xl border border-[#E5DFD3] bg-[#FAF8F4] px-2.5 py-1.5 text-xs dark:border-[#2E3542] dark:bg-[#12151A]"
        >
          <option value="">全部错因</option>
          {REASON_TAGS.map((t) => (
            <option key={t} value={t}>
              {t}
            </option>
          ))}
        </select>

        <select
          value={masteredFilter}
          onChange={(e) => setMasteredFilter(e.target.value as 'unmastered' | 'all' | 'mastered')}
          className="rounded-xl border border-[#E5DFD3] bg-[#FAF8F4] px-2.5 py-1.5 text-xs dark:border-[#2E3542] dark:bg-[#12151A]"
        >
          <option value="unmastered">待复盘</option>
          <option value="all">全部状态</option>
          <option value="mastered">已掌握</option>
        </select>
      </div>

      {loading ? (
        <div className="py-12 text-center text-sm text-[#5A626E]">正在加载错题...</div>
      ) : items.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-[#E5DFD3] bg-white p-10 text-center text-sm text-[#5A626E] dark:border-[#2E3542] dark:bg-[#1A1F27] dark:text-[#9BA3B0]">
          当前筛选下没有错题记录。交卷后答错的客观题会自动汇总到这里。
        </div>
      ) : (
        <div className="space-y-3.5">
          {items.map((m) => (
            <div
              key={m.id}
              className="rounded-2xl border border-[#E5DFD3] bg-white p-4 shadow-xs dark:border-[#2E3542] dark:bg-[#1A1F27]"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex flex-wrap items-center gap-2 text-xs">
                  <span className="rounded-md bg-[#254E7A]/10 px-2 py-0.5 font-semibold text-[#254E7A] dark:bg-[#72A7E5]/15 dark:text-[#72A7E5]">
                    {m.level}
                  </span>
                  <span className="rounded-md bg-[#F3EFE7] px-2 py-0.5 font-medium dark:bg-[#222833]">
                    {SECTION_NAMES[m.section] ?? m.section} · 第 {m.question_number} 题
                  </span>
                  <span className="text-[#5A626E] dark:text-[#9BA3B0]">{m.paper_title}</span>
                  <span className="text-rose-600 dark:text-rose-400">错 {m.wrong_count} 次</span>
                </div>

                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => onRedoMistakes(m.paper_id, [m.question_number])}
                    className="rounded-lg border border-[#E5DFD3] px-2.5 py-1 text-xs font-medium hover:bg-[#F3EFE7] dark:border-[#2E3542] dark:hover:bg-[#222833]"
                  >
                    重刷此题
                  </button>
                  <button
                    type="button"
                    onClick={() => handlePatch(m.id, { mastered: !m.mastered })}
                    className={`inline-flex items-center gap-1 rounded-lg px-2.5 py-1 text-xs font-semibold ${
                      m.mastered
                        ? 'bg-emerald-100 text-emerald-800 dark:bg-emerald-950/60 dark:text-emerald-300'
                        : 'border border-[#E5DFD3] text-[#5A626E] dark:border-[#2E3542] dark:text-[#9BA3B0]'
                    }`}
                  >
                    <CheckCircle2 className="h-3.5 w-3.5" />
                    <span>{m.mastered ? '已掌握' : '标记掌握'}</span>
                  </button>
                  <button
                    type="button"
                    onClick={() => handleDelete(m.id)}
                    className="rounded-lg p-1 text-[#5A626E] hover:text-[#B83B3B]"
                    aria-label="删除错题"
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                </div>
              </div>

              <div className="font-serif-academic mt-2.5 text-sm font-semibold">{m.prompt}</div>

              <div className="mt-2 flex flex-wrap gap-3 text-xs">
                <span>
                  你的答案：<strong className="text-[#B83B3B] dark:text-rose-400">{m.user_answer || '未作答'}</strong>
                </span>
                <span>
                  标准答案：<strong className="text-[#1F7A5A] dark:text-emerald-400">{m.correct_answer}</strong>
                </span>
              </div>

              {m.evidence_quote && (
                <div className="mt-2 rounded-lg bg-amber-50 px-3 py-1.5 font-serif-academic text-xs text-amber-950 dark:bg-amber-950/40 dark:text-amber-200">
                  依据句：{m.evidence_quote}
                </div>
              )}

              {m.explanation && (
                <p className="mt-2 text-xs leading-relaxed text-[#5A626E] dark:text-[#9BA3B0]">
                  {m.explanation}
                </p>
              )}

              <div className="mt-3 flex flex-wrap items-center gap-1.5 border-t border-[#EFEAE0] pt-3 dark:border-[#252B36]">
                <span className="text-xs font-medium text-[#5A626E] dark:text-[#9BA3B0]">错因标签：</span>
                {REASON_TAGS.map((tag) => (
                  <button
                    key={tag}
                    type="button"
                    onClick={() =>
                      handlePatch(m.id, { reason_tag: m.reason_tag === tag ? '' : tag })
                    }
                    className={`rounded-full border px-2.5 py-0.5 text-xs transition ${
                      m.reason_tag === tag
                        ? 'border-[#254E7A] bg-[#254E7A] text-white dark:border-[#72A7E5] dark:bg-[#72A7E5] dark:text-[#0E1319]'
                        : 'border-[#E5DFD3] bg-[#FAF8F4] text-[#5A626E] dark:border-[#2E3542] dark:bg-[#12151A] dark:text-[#9BA3B0]'
                    }`}
                  >
                    {tag}
                  </button>
                ))}
              </div>

              <input
                type="text"
                defaultValue={m.note}
                onBlur={(e) => {
                  if (e.target.value !== m.note) {
                    handlePatch(m.id, { note: e.target.value })
                  }
                }}
                placeholder="记录个人复盘笔记（失焦自动保存）..."
                className="mt-2.5 w-full rounded-xl border border-[#E5DFD3] bg-[#FAF8F4] px-3 py-2 text-xs outline-none focus:border-[#254E7A] dark:border-[#2E3542] dark:bg-[#12151A]"
              />
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
