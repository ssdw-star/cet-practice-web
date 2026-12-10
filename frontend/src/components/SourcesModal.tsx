import { X, ShieldCheck, Database, AlertCircle, Globe, HardDrive, Info } from 'lucide-react'
import type { StatsResponse } from '../types'

interface Props {
  open: boolean
  onClose: () => void
  stats: StatsResponse | null
}

export function SourcesModal({ open, onClose, stats }: Props) {
  if (!open) return null
  const report = stats?.import_report
  const lib = stats?.library
  const sources = report?.sources ?? []
  const skipped = report?.skipped ?? []

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-3 backdrop-blur-xs sm:p-6"
      role="dialog"
      aria-modal="true"
      aria-label="数据覆盖与来源说明"
      onClick={onClose}
    >
      <div
        className="flex max-h-[88vh] w-full max-w-3xl flex-col overflow-hidden rounded-2xl border border-[#E5DFD3] bg-[#FAF8F4] shadow-2xl dark:border-[#2E3542] dark:bg-[#1A1F27]"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center justify-between border-b border-[#E5DFD3] px-5 py-4 dark:border-[#2E3542]">
          <div className="flex items-center gap-2.5">
            <Database className="h-5 w-5 text-[#254E7A] dark:text-[#72A7E5]" />
            <h2 className="font-serif-academic text-lg font-semibold">数据覆盖与来源说明</h2>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-1.5 text-[#5A626E] hover:bg-black/5 dark:text-[#9BA3B0] dark:hover:bg-white/10"
            aria-label="关闭"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="space-y-4 overflow-y-auto p-5 text-sm">
          <div className="flex items-start gap-3 rounded-xl border border-amber-300/70 bg-amber-50/80 p-3.5 text-amber-950 dark:border-amber-700/50 dark:bg-amber-950/30 dark:text-amber-200">
            <ShieldCheck className="mt-0.5 h-5 w-5 shrink-0" />
            <div>
              <div className="font-semibold">仅限本机个人学习自用与授权边界声明</div>
              <p className="mt-1 leading-relaxed opacity-90">
                {report?.usage_notice ||
                  '所有本地与公开导入资料仅限本机及家庭可信局域网个人学习自用，未核实公开分发授权，严禁提交至 Git 或对外公开分发。完整本地磁盘路径仅记录在本机 data/DATA_SOURCES.md 中。'}
              </p>
            </div>
          </div>

          <div className="flex items-start gap-3 rounded-xl border border-sky-300/70 bg-sky-50/80 p-3.5 text-sky-950 dark:border-sky-700/50 dark:bg-sky-950/30 dark:text-sky-200">
            <Info className="mt-0.5 h-5 w-5 shrink-0" />
            <div>
              <div className="font-semibold">音频与原文逐句时间轴一致性说明</div>
              <p className="mt-1 leading-relaxed opacity-90">
                {report?.alignment_notice ||
                  '当前音频与听力原文按套卷与分段匹配，逐句时间轴一致性尚未人工逐条核验（已列入 M2 本地 Whisper 对齐计划）。'}
              </p>
            </div>
          </div>

          {lib && (
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
              <div className="rounded-xl border border-[#E5DFD3] bg-white p-3 dark:border-[#2E3542] dark:bg-[#13171E]">
                <div className="text-xs text-[#5A626E] dark:text-[#9BA3B0]">总导入套卷</div>
                <div className="mt-1 text-xl font-bold">{lib.total_papers}</div>
                <div className="text-xs text-[#5A626E] dark:text-[#9BA3B0]">
                  CET-4 {lib.cet4_papers} · CET-6 {lib.cet6_papers}
                </div>
              </div>
              <div className="rounded-xl border border-[#E5DFD3] bg-white p-3 dark:border-[#2E3542] dark:bg-[#13171E]">
                <div className="text-xs text-[#5A626E] dark:text-[#9BA3B0]">音频+原文双齐套卷</div>
                <div className="mt-1 text-xl font-bold text-[#1F7A5A] dark:text-emerald-400">
                  {lib.with_audio_and_transcript}
                </div>
                <div className="text-xs text-[#5A626E] dark:text-[#9BA3B0]">
                  含音频 {lib.with_audio} · 含原文 {lib.with_transcript}
                </div>
              </div>
              <div className="col-span-2 rounded-xl border border-[#E5DFD3] bg-white p-3 dark:border-[#2E3542] dark:bg-[#13171E] sm:col-span-1">
                <div className="text-xs text-[#5A626E] dark:text-[#9BA3B0]">标准答案覆盖</div>
                <div className="mt-1 text-xl font-bold text-[#254E7A] dark:text-[#72A7E5]">
                  {lib.questions_with_answers} / {lib.total_objective_questions}
                </div>
                <div className="text-xs text-[#5A626E] dark:text-[#9BA3B0]">
                  完整真题 {lib.full_papers} · 跳过 {skipped.length} 项
                </div>
              </div>
            </div>
          )}

          <div>
            <h3 className="mb-2.5 font-semibold">数据来源明细（本地盘符路径已脱敏）</h3>
            <div className="space-y-2.5">
              {sources.map((src, idx) => (
                <div
                  key={idx}
                  className="rounded-xl border border-[#E5DFD3] bg-white p-3.5 dark:border-[#2E3542] dark:bg-[#13171E]"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2 font-medium">
                      {src.source_type === 'local' ? (
                        <HardDrive className="h-4 w-4 text-[#254E7A] dark:text-[#72A7E5]" />
                      ) : (
                        <Globe className="h-4 w-4 text-emerald-600 dark:text-emerald-400" />
                      )}
                      <span>{src.name}</span>
                    </div>
                    <span className="rounded-full bg-[#F3EFE7] px-2.5 py-0.5 text-xs font-semibold dark:bg-[#222833]">
                      已导入 {src.imported_papers} 套
                    </span>
                  </div>
                  <div className="mt-1 break-all font-mono text-xs text-[#5A626E] dark:text-[#9BA3B0]">
                    {src.location}
                  </div>
                  <p className="mt-1.5 text-xs leading-relaxed text-[#5A626E] dark:text-[#9BA3B0]">
                    {src.notes}
                  </p>
                </div>
              ))}
            </div>
          </div>

          {skipped.length > 0 && (
            <div>
              <h3 className="mb-2 flex items-center gap-1.5 font-semibold">
                <AlertCircle className="h-4 w-4 text-amber-600 dark:text-amber-400" />
                跳过文件记录（共 {skipped.length} 项，透明留痕）
              </h3>
              <div className="max-h-48 space-y-1.5 overflow-y-auto rounded-xl border border-[#E5DFD3] bg-white p-3 text-xs dark:border-[#2E3542] dark:bg-[#13171E]">
                {skipped.map((sk, idx) => (
                  <div key={idx} className="border-b border-[#EFEAE0] pb-1.5 last:border-b-0 dark:border-[#252B36]">
                    <div className="break-all font-mono text-[#1E242B] dark:text-[#EDEBE6]">{sk.path}</div>
                    <div className="text-[#5A626E] dark:text-[#9BA3B0]">{sk.reason}</div>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
