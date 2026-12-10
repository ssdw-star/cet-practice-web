import { useCallback, useEffect, useState } from 'react'
import { AlertTriangle, BookOpen, Bookmark, Lock, Moon, Sun } from 'lucide-react'
import { ApiAuthError, api, setAuthFailureListener } from './api'
import { DashboardView } from './components/DashboardView'
import { MistakesView } from './components/MistakesView'
import { PracticeWorkspace } from './components/PracticeWorkspace'
import { SourcesModal } from './components/SourcesModal'
import { VocabView } from './components/VocabView'
import type { PaperSummary, PracticeMode, StatsResponse } from './types'

type PageView =
  | { kind: 'dashboard' }
  | { kind: 'practice'; paperId: string; mode: PracticeMode; onlyQuestionNumbers?: number[] }
  | { kind: 'mistakes' }
  | { kind: 'vocab' }

export function App() {
  const [dark, setDark] = useState<boolean>(() => {
    try {
      return localStorage.getItem('cet-theme') === 'dark'
    } catch {
      return false
    }
  })
  const [view, setView] = useState<PageView>({ kind: 'dashboard' })
  const [papers, setPapers] = useState<PaperSummary[]>([])
  const [stats, setStats] = useState<StatsResponse | null>(null)
  const [loading, setLoading] = useState(true)
  const [sourcesOpen, setSourcesOpen] = useState(false)

  // LAN PIN unlock state
  const [authLocked, setAuthLocked] = useState(false)
  const [pinInput, setPinInput] = useState('')
  const [unlockError, setUnlockError] = useState<string | null>(null)
  const [unlocking, setUnlocking] = useState(false)

  useEffect(() => {
    const root = document.documentElement
    if (dark) {
      root.classList.add('dark')
      localStorage.setItem('cet-theme', 'dark')
    } else {
      root.classList.remove('dark')
      localStorage.setItem('cet-theme', 'light')
    }
  }, [dark])

  useEffect(() => {
    setAuthFailureListener(() => {
      setAuthLocked(true)
    })
    return () => setAuthFailureListener(null)
  }, [])

  const refreshAll = useCallback(async () => {
    try {
      const status = await api.getAuthStatus()
      if (status.lan_auth_required && !status.authenticated) {
        setAuthLocked(true)
        setLoading(false)
        return
      }
      setAuthLocked(false)
      const [pList, st] = await Promise.all([api.getPapers(), api.getStats()])
      setPapers(pList)
      setStats(st)
    } catch (e) {
      if (e instanceof ApiAuthError) {
        setAuthLocked(true)
      } else {
        console.error('Failed to refresh data:', e)
      }
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    refreshAll()
  }, [refreshAll])

  const handleUnlock = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!pinInput.trim()) return
    setUnlocking(true)
    setUnlockError(null)
    try {
      await api.unlock(pinInput.trim())
      setPinInput('')
      setAuthLocked(false)
      setLoading(true)
      await refreshAll()
    } catch (err) {
      setUnlockError((err as Error).message || '密码错误')
    } finally {
      setUnlocking(false)
    }
  }

  return (
    <div className="min-h-screen bg-[#FAF8F4] text-[#1E242B] transition-colors dark:bg-[#12151A] dark:text-[#ECE9E2]">
      {/* Global Top Navbar */}
      <header className="border-b border-[#E5DFD3] bg-[#FDFCF9]/90 backdrop-blur-md dark:border-[#2E3542] dark:bg-[#161A22]/90">
        <div className="mx-auto flex h-14 max-w-[1440px] items-center justify-between px-3 sm:px-6">
          <button
            type="button"
            onClick={() => setView({ kind: 'dashboard' })}
            className="flex min-w-0 items-center gap-2 text-left"
          >
            <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-xl bg-[#254E7A] font-serif-academic text-sm font-bold text-white dark:bg-[#72A7E5] dark:text-[#0E1319]">
              C
            </div>
            <div className="min-w-0 leading-tight">
              <div className="font-serif-academic truncate text-sm font-bold sm:text-base">
                四六级精听刷题
              </div>
              <div className="hidden text-[10px] text-[#5A626E] sm:block dark:text-[#9BA3B0]">
                CET-4 / CET-6 Personal Studio
              </div>
            </div>
          </button>

          <nav className="flex shrink-0 items-center gap-1 sm:gap-2">
            <button
              type="button"
              onClick={() => setView({ kind: 'dashboard' })}
              className={`inline-flex items-center gap-1 rounded-xl px-2 py-1.5 text-xs font-semibold transition sm:px-3 ${
                view.kind === 'dashboard' || view.kind === 'practice'
                  ? 'bg-[#254E7A]/12 text-[#254E7A] dark:bg-[#72A7E5]/15 dark:text-[#72A7E5]'
                  : 'text-[#5A626E] hover:bg-black/5 dark:text-[#9BA3B0] dark:hover:bg-white/5'
              }`}
            >
              <BookOpen className="h-3.5 w-3.5" />
              <span>真题库</span>
            </button>

            <button
              type="button"
              onClick={() => setView({ kind: 'mistakes' })}
              data-testid="nav-mistakes-btn"
              className={`inline-flex items-center gap-1 rounded-xl px-2 py-1.5 text-xs font-semibold transition sm:px-3 ${
                view.kind === 'mistakes'
                  ? 'bg-[#254E7A]/12 text-[#254E7A] dark:bg-[#72A7E5]/15 dark:text-[#72A7E5]'
                  : 'text-[#5A626E] hover:bg-black/5 dark:text-[#9BA3B0] dark:hover:bg-white/5'
              }`}
            >
              <AlertTriangle className="h-3.5 w-3.5" />
              <span>错题本</span>
              {(stats?.unmastered_mistakes ?? 0) > 0 && (
                <span className="rounded-full bg-[#B83B3B] px-1.5 py-0.2 text-[10px] text-white">
                  {stats?.unmastered_mistakes}
                </span>
              )}
            </button>

            <button
              type="button"
              onClick={() => setView({ kind: 'vocab' })}
              data-testid="nav-vocab-btn"
              className={`inline-flex items-center gap-1 rounded-xl px-2 py-1.5 text-xs font-semibold transition sm:px-3 ${
                view.kind === 'vocab'
                  ? 'bg-[#254E7A]/12 text-[#254E7A] dark:bg-[#72A7E5]/15 dark:text-[#72A7E5]'
                  : 'text-[#5A626E] hover:bg-black/5 dark:text-[#9BA3B0] dark:hover:bg-white/5'
              }`}
            >
              <Bookmark className="h-3.5 w-3.5" />
              <span>生词本</span>
            </button>

            <button
              type="button"
              onClick={() => setDark((d) => !d)}
              data-testid="theme-toggle-btn"
              className="ml-0.5 flex h-8 w-8 items-center justify-center rounded-xl border border-[#E5DFD3] bg-white text-[#5A626E] transition hover:text-[#1E242B] dark:border-[#2E3542] dark:bg-[#222833] dark:text-[#9BA3B0] dark:hover:text-white"
              aria-label={dark ? '切换浅色纸感模式' : '切换深色护眼模式'}
              title={dark ? '切换浅色纸感模式' : '切换深色护眼模式'}
            >
              {dark ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
            </button>
          </nav>
        </div>
      </header>

      {/* Main Content or LAN PIN Unlock Gate */}
      <main>
        {authLocked ? (
          <div className="mx-auto max-w-md px-4 py-16">
            <form
              onSubmit={handleUnlock}
              data-testid="lan-unlock-form"
              className="rounded-2xl border border-[#E5DFD3] bg-white p-6 shadow-md dark:border-[#2E3542] dark:bg-[#1A1F27]"
            >
              <div className="flex items-center gap-2.5 text-[#254E7A] dark:text-[#72A7E5]">
                <Lock className="h-5 w-5" />
                <h1 className="font-serif-academic text-lg font-semibold">家庭局域网访问解锁</h1>
              </div>
              <p className="mt-2 text-xs leading-relaxed text-[#5A626E] dark:text-[#9BA3B0]">
                当前服务以受保护局域网模式运行。请输入启动控制台（<code className="font-mono">start-lan.cmd</code>）显示的一次性访问密码（PIN）以解锁题库、音频与个人错题记录。
              </p>

              <label className="mt-4 block text-xs font-semibold">
                局域网访问密码（PIN / Token）
                <input
                  type="password"
                  autoFocus
                  value={pinInput}
                  onChange={(e) => setPinInput(e.target.value)}
                  placeholder="请输入控制台显示的 PIN..."
                  data-testid="lan-pin-input"
                  className="mt-1.5 w-full rounded-xl border border-[#E5DFD3] bg-[#FAF8F4] px-3 py-2.5 font-mono text-sm outline-none focus:border-[#254E7A] dark:border-[#2E3542] dark:bg-[#12151A] dark:focus:border-[#72A7E5]"
                />
              </label>

              {unlockError && (
                <div
                  data-testid="lan-unlock-error"
                  className="mt-2.5 rounded-lg bg-rose-50 px-3 py-2 text-xs text-[#B83B3B] dark:bg-rose-950/40 dark:text-rose-300"
                >
                  {unlockError}
                </div>
              )}

              <button
                type="submit"
                disabled={unlocking || !pinInput.trim()}
                data-testid="lan-unlock-submit"
                className="mt-4 w-full rounded-xl bg-[#254E7A] px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-[#1D3E63] disabled:opacity-50 dark:bg-[#72A7E5] dark:text-[#0E1319]"
              >
                {unlocking ? '正在验证...' : '解锁并进入题库'}
              </button>
            </form>
          </div>
        ) : (
          <>
            {view.kind === 'dashboard' && (
              <DashboardView
                papers={papers}
                stats={stats}
                loading={loading}
                onStartPaper={(paperId, mode) => setView({ kind: 'practice', paperId, mode })}
                onOpenSources={() => setSourcesOpen(true)}
                onGoMistakes={() => setView({ kind: 'mistakes' })}
                onGoVocab={() => setView({ kind: 'vocab' })}
              />
            )}

            {view.kind === 'practice' && (
              <PracticeWorkspace
                paperId={view.paperId}
                initialMode={view.mode}
                onlyQuestionNumbers={view.onlyQuestionNumbers}
                onBack={() => {
                  setView({ kind: 'dashboard' })
                  refreshAll()
                }}
                onStatsChanged={refreshAll}
              />
            )}

            {view.kind === 'mistakes' && (
              <MistakesView
                onRedoMistakes={(paperId, questionNumbers) =>
                  setView({
                    kind: 'practice',
                    paperId,
                    mode: 'mistakes_review',
                    onlyQuestionNumbers: questionNumbers,
                  })
                }
                onStatsChanged={refreshAll}
              />
            )}

            {view.kind === 'vocab' && <VocabView onStatsChanged={refreshAll} />}
          </>
        )}
      </main>

      <SourcesModal open={sourcesOpen} onClose={() => setSourcesOpen(false)} stats={stats} />
    </div>
  )
}

export default App
