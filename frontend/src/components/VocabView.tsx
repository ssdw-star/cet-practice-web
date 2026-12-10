import { useEffect, useState } from 'react'
import { BookmarkPlus, Search, Trash2 } from 'lucide-react'
import { api } from '../api'
import type { VocabRecord } from '../types'

interface Props {
  onStatsChanged: () => void
}

export function VocabView({ onStatsChanged }: Props) {
  const [items, setItems] = useState<VocabRecord[]>([])
  const [loading, setLoading] = useState(true)
  const [query, setQuery] = useState('')
  const [word, setWord] = useState('')
  const [meaning, setMeaning] = useState('')
  const [context, setContext] = useState('')

  const load = () => {
    setLoading(true)
    api
      .getVocab(query.trim() || undefined)
      .then(setItems)
      .finally(() => setLoading(false))
  }

  useEffect(() => {
    load()
  }, [query])

  const handleAdd = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!word.trim()) return
    const created = await api.addVocab({
      word: word.trim(),
      meaning_note: meaning.trim(),
      context_sentence: context.trim(),
    })
    setItems((prev) => [created, ...prev])
    setWord('')
    setMeaning('')
    setContext('')
    onStatsChanged()
  }

  const handleDelete = async (id: number) => {
    await api.deleteVocab(id)
    setItems((prev) => prev.filter((v) => v.id !== id))
    onStatsChanged()
  }

  return (
    <div className="mx-auto max-w-5xl space-y-5 px-4 py-6 sm:px-6">
      <div>
        <h1 className="font-serif-academic text-2xl font-semibold">生词本</h1>
        <p className="text-sm text-[#5A626E] dark:text-[#9BA3B0]">
          刷题时在阅读文章或听力原文中划选词汇即可一键收录，也可在此手动添加语境生词。
        </p>
      </div>

      <form
        onSubmit={handleAdd}
        className="grid grid-cols-1 gap-2.5 rounded-2xl border border-[#E5DFD3] bg-white p-4 dark:border-[#2E3542] dark:bg-[#1A1F27] sm:grid-cols-12"
      >
        <input
          type="text"
          value={word}
          onChange={(e) => setWord(e.target.value)}
          placeholder="英文单词 / 短语 *"
          className="rounded-xl border border-[#E5DFD3] bg-[#FAF8F4] px-3 py-2 text-xs outline-none sm:col-span-3 dark:border-[#2E3542] dark:bg-[#12151A]"
        />
        <input
          type="text"
          value={meaning}
          onChange={(e) => setMeaning(e.target.value)}
          placeholder="释义笔记"
          className="rounded-xl border border-[#E5DFD3] bg-[#FAF8F4] px-3 py-2 text-xs outline-none sm:col-span-3 dark:border-[#2E3542] dark:bg-[#12151A]"
        />
        <input
          type="text"
          value={context}
          onChange={(e) => setContext(e.target.value)}
          placeholder="语境原句（选填）"
          className="rounded-xl border border-[#E5DFD3] bg-[#FAF8F4] px-3 py-2 text-xs outline-none sm:col-span-4 dark:border-[#2E3542] dark:bg-[#12151A]"
        />
        <button
          type="submit"
          className="inline-flex items-center justify-center gap-1 rounded-xl bg-[#254E7A] px-3 py-2 text-xs font-semibold text-white hover:bg-[#1D3E63] sm:col-span-2 dark:bg-[#72A7E5] dark:text-[#0E1319]"
        >
          <BookmarkPlus className="h-3.5 w-3.5" />
          <span>添加</span>
        </button>
      </form>

      <div className="relative">
        <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#5A626E]" />
        <input
          type="text"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="搜索已收藏单词或例句..."
          className="w-full rounded-xl border border-[#E5DFD3] bg-white py-2 pl-9 pr-3 text-xs outline-none dark:border-[#2E3542] dark:bg-[#1A1F27]"
        />
      </div>

      {loading ? (
        <div className="py-10 text-center text-sm text-[#5A626E]">正在加载生词本...</div>
      ) : items.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-[#E5DFD3] bg-white p-10 text-center text-sm text-[#5A626E] dark:border-[#2E3542] dark:bg-[#1A1F27] dark:text-[#9BA3B0]">
          生词本还是空的，快在精听原文或阅读材料中划选生词试试吧。
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
          {items.map((v) => (
            <div
              key={v.id}
              className="flex flex-col justify-between rounded-2xl border border-[#E5DFD3] bg-white p-4 shadow-xs dark:border-[#2E3542] dark:bg-[#1A1F27]"
            >
              <div>
                <div className="flex items-start justify-between gap-2">
                  <div className="font-serif-academic text-lg font-bold text-[#254E7A] dark:text-[#72A7E5]">
                    {v.word}
                  </div>
                  <button
                    type="button"
                    onClick={() => handleDelete(v.id)}
                    className="rounded-lg p-1 text-[#5A626E] hover:text-[#B83B3B]"
                    aria-label="删除生词"
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                </div>
                {v.meaning_note && (
                  <div className="mt-1 text-xs font-medium text-[#1E242B] dark:text-[#ECE9E2]">
                    {v.meaning_note}
                  </div>
                )}
                {v.context_sentence && (
                  <p className="font-serif-academic mt-2 rounded-xl bg-[#FAF8F4] p-2.5 text-xs leading-relaxed text-[#5A626E] dark:bg-[#12151A] dark:text-[#9BA3B0]">
                    “{v.context_sentence}”
                  </p>
                )}
              </div>
              <div className="mt-3 flex flex-wrap items-center justify-between gap-1 text-[11px] text-[#5A626E] dark:text-[#9BA3B0]">
                <span>
                  {v.paper_title || '手动添加'}
                  {v.question_number ? ` · 第 ${v.question_number} 题` : ''}
                </span>
                <span>{v.created_at.slice(0, 10)}</span>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
