import { forwardRef, useEffect, useImperativeHandle, useRef, useState } from 'react'
import {
  Play,
  Pause,
  RotateCcw,
  RotateCw,
  Repeat,
  Keyboard,
  Volume2,
  X,
} from 'lucide-react'

export interface AudioPlayerHandle {
  togglePlay: () => void
  seekDelta: (deltaSec: number) => void
  replayRecentOrAB: () => void
  seekTo: (sec: number) => void
}

interface Props {
  src: string
  title?: string
}

const SPEEDS = [0.75, 1.0, 1.15, 1.25, 1.5]

function fmtTime(sec: number): string {
  if (!Number.isFinite(sec) || sec < 0) return '00:00'
  const m = Math.floor(sec / 60)
  const s = Math.floor(sec % 60)
  return `${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`
}

export const AudioPlayerBar = forwardRef<AudioPlayerHandle, Props>(function AudioPlayerBar(
  { src, title },
  ref
) {
  const audioRef = useRef<HTMLAudioElement | null>(null)
  const [playing, setPlaying] = useState(false)
  const [currentTime, setCurrentTime] = useState(0)
  const [duration, setDuration] = useState(0)
  const [speed, setSpeed] = useState(1.0)
  const [pointA, setPointA] = useState<number | null>(null)
  const [pointB, setPointB] = useState<number | null>(null)
  const [showShortcuts, setShowShortcuts] = useState(false)
  const [audioError, setAudioError] = useState<string | null>(null)

  useEffect(() => {
    setPlaying(false)
    setCurrentTime(0)
    setDuration(0)
    setPointA(null)
    setPointB(null)
    setAudioError(null)
  }, [src])

  useEffect(() => {
    if (audioRef.current) {
      audioRef.current.playbackRate = speed
    }
  }, [speed])

  const togglePlay = () => {
    const el = audioRef.current
    if (!el) return
    if (el.paused) {
      el.play().catch((err) => {
        setAudioError(`音频播放受阻：${err?.message || '请点击播放按钮授权'}`)
      })
    } else {
      el.pause()
    }
  }

  const seekTo = (sec: number) => {
    const el = audioRef.current
    if (!el) return
    const clamped = Math.max(0, Math.min(el.duration || duration || sec, sec))
    el.currentTime = clamped
    setCurrentTime(clamped)
  }

  const seekDelta = (delta: number) => {
    const el = audioRef.current
    if (!el) return
    seekTo(el.currentTime + delta)
  }

  const replayRecentOrAB = () => {
    const el = audioRef.current
    if (!el) return
    if (pointA !== null && pointB !== null && pointB > pointA) {
      el.currentTime = pointA
      setCurrentTime(pointA)
    } else {
      seekTo(Math.max(0, el.currentTime - 5))
    }
    if (el.paused) {
      el.play().catch(() => {})
    }
  }

  useImperativeHandle(ref, () => ({
    togglePlay,
    seekDelta,
    replayRecentOrAB,
    seekTo,
  }))

  const handleABClick = () => {
    const t = audioRef.current?.currentTime ?? currentTime
    if (pointA === null) {
      setPointA(t)
      setPointB(null)
    } else if (pointB === null) {
      if (t <= pointA + 0.3) {
        setPointA(t)
      } else {
        setPointB(t)
        if (audioRef.current) {
          audioRef.current.currentTime = pointA
        }
      }
    } else {
      setPointA(null)
      setPointB(null)
    }
  }

  const handleTimeUpdate = () => {
    const el = audioRef.current
    if (!el) return
    const t = el.currentTime
    if (pointA !== null && pointB !== null && pointB > pointA && t >= pointB) {
      el.currentTime = pointA
      setCurrentTime(pointA)
      return
    }
    setCurrentTime(t)
  }

  const abLabel =
    pointA === null
      ? '设 A 点'
      : pointB === null
        ? `A ${fmtTime(pointA)} · 设 B`
        : `A-B ${fmtTime(pointA)}–${fmtTime(pointB)}`

  const abActive = pointA !== null && pointB !== null

  return (
    <div
      data-testid="audio-player-bar"
      className="sticky top-0 z-30 w-full border-b border-[#E5DFD3] bg-[#FDFCF9]/95 px-2.5 py-2 backdrop-blur-md dark:border-[#2E3542] dark:bg-[#171B22]/95 sm:px-5 sm:py-2.5"
    >
      <audio
        ref={audioRef}
        src={src}
        preload="metadata"
        onPlay={() => setPlaying(true)}
        onPause={() => setPlaying(false)}
        onEnded={() => setPlaying(false)}
        onLoadedMetadata={(e) => setDuration(e.currentTarget.duration || 0)}
        onTimeUpdate={handleTimeUpdate}
        onError={() => setAudioError('音频加载失败，请确认音频文件可读')}
      />

      <div className="mx-auto flex w-full max-w-[1440px] min-w-0 flex-col gap-2">
        {/* Desktop single row / Mobile 2 compact rows with strict min-w-0 containment */}
        <div className="flex w-full min-w-0 flex-col gap-2 md:flex-row md:items-center md:gap-3">
          {/* Controls cluster */}
          <div className="flex min-w-0 flex-wrap items-center gap-1.5 sm:gap-2">
            <button
              type="button"
              onClick={togglePlay}
              data-testid="audio-play-btn"
              className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-[#254E7A] text-white shadow-xs transition hover:bg-[#1D3E63] dark:bg-[#72A7E5] dark:text-[#0E1319] dark:hover:bg-[#8AB8EE] sm:h-9 sm:w-9"
              aria-label={playing ? '暂停' : '播放'}
            >
              {playing ? <Pause className="h-4 w-4" /> : <Play className="ml-0.5 h-4 w-4" />}
            </button>

            <button
              type="button"
              onClick={() => seekDelta(-3)}
              className="flex shrink-0 items-center gap-0.5 rounded-lg border border-[#E5DFD3] bg-white px-2 py-1 text-xs font-medium text-[#1E242B] hover:bg-[#F3EFE7] dark:border-[#2E3542] dark:bg-[#222833] dark:text-[#ECE9E2]"
              title="快退 3 秒 (←)"
            >
              <RotateCcw className="h-3 w-3" />
              <span>-3s</span>
            </button>

            <button
              type="button"
              onClick={() => seekDelta(5)}
              className="flex shrink-0 items-center gap-0.5 rounded-lg border border-[#E5DFD3] bg-white px-2 py-1 text-xs font-medium text-[#1E242B] hover:bg-[#F3EFE7] dark:border-[#2E3542] dark:bg-[#222833] dark:text-[#ECE9E2]"
              title="快进 5 秒 (→)"
            >
              <span>+5s</span>
              <RotateCw className="h-3 w-3" />
            </button>

            {/* Speed selector */}
            <div className="flex shrink-0 items-center gap-1">
              <Volume2 className="hidden h-3.5 w-3.5 text-[#5A626E] sm:block dark:text-[#9BA3B0]" />
              <select
                aria-label="播放倍速"
                value={speed}
                onChange={(e) => setSpeed(Number(e.target.value))}
                className="rounded-lg border border-[#E5DFD3] bg-white px-1.5 py-1 text-xs font-semibold text-[#1E242B] dark:border-[#2E3542] dark:bg-[#222833] dark:text-[#ECE9E2]"
              >
                {SPEEDS.map((s) => (
                  <option key={s} value={s}>
                    {s.toFixed(2).replace(/\.00$/, '.0')}x
                  </option>
                ))}
              </select>
            </div>

            {/* A-B loop */}
            <div className="flex shrink-0 items-center gap-1">
              <button
                type="button"
                onClick={handleABClick}
                data-testid="ab-loop-btn"
                className={`flex items-center gap-1 rounded-lg border px-2 py-1 text-xs font-medium transition ${
                  abActive
                    ? 'border-amber-500 bg-amber-50 text-amber-900 dark:border-amber-500/70 dark:bg-amber-950/50 dark:text-amber-200'
                    : pointA !== null
                      ? 'border-[#254E7A] bg-[#254E7A]/10 text-[#254E7A] dark:border-[#72A7E5] dark:text-[#72A7E5]'
                      : 'border-[#E5DFD3] bg-white text-[#1E242B] hover:bg-[#F3EFE7] dark:border-[#2E3542] dark:bg-[#222833] dark:text-[#ECE9E2]'
                }`}
                title="点击依次设置 A 点、B 点开启单句循环，再次点击清除"
              >
                <Repeat className="h-3 w-3" />
                <span>{abLabel}</span>
              </button>
              {pointA !== null && (
                <button
                  type="button"
                  onClick={() => {
                    setPointA(null)
                    setPointB(null)
                  }}
                  className="rounded-lg p-1 text-[#5A626E] hover:bg-black/5 dark:text-[#9BA3B0] dark:hover:bg-white/10"
                  title="清除 A-B 循环"
                  aria-label="清除 A-B 循环"
                >
                  <X className="h-3.5 w-3.5" />
                </button>
              )}
            </div>

            {/* Keyboard shortcuts helper */}
            <div className="relative ml-auto md:ml-0">
              <button
                type="button"
                onClick={() => setShowShortcuts((v) => !v)}
                data-testid="shortcuts-btn"
                className="flex items-center gap-1 rounded-lg border border-[#E5DFD3] bg-white px-2 py-1 text-xs font-medium text-[#5A626E] hover:bg-[#F3EFE7] dark:border-[#2E3542] dark:bg-[#222833] dark:text-[#9BA3B0]"
                title="键盘快捷键说明"
                aria-label="键盘快捷键说明"
              >
                <Keyboard className="h-3.5 w-3.5" />
                <span className="hidden sm:inline">快捷键</span>
              </button>

              {showShortcuts && (
                <div
                  data-testid="shortcuts-popover"
                  className="absolute right-0 top-10 z-50 w-64 max-w-[calc(100vw-24px)] rounded-xl border border-[#E5DFD3] bg-white p-3.5 text-xs shadow-xl dark:border-[#2E3542] dark:bg-[#1A1F27]"
                >
                  <div className="mb-2 flex items-center justify-between font-semibold">
                    <span>精听与刷题快捷键</span>
                    <button
                      type="button"
                      onClick={() => setShowShortcuts(false)}
                      className="text-[#5A626E] hover:text-[#1E242B] dark:text-[#9BA3B0]"
                      aria-label="关闭快捷键说明"
                    >
                      <X className="h-3.5 w-3.5" />
                    </button>
                  </div>
                  <div className="space-y-1.5 text-[#5A626E] dark:text-[#9BA3B0]">
                    <div className="flex justify-between gap-2">
                      <span>播放 / 暂停（非按钮焦点）</span>
                      <kbd className="shrink-0 rounded bg-[#F3EFE7] px-1.5 py-0.5 font-mono text-[11px] dark:bg-[#222833]">Space</kbd>
                    </div>
                    <div className="flex justify-between gap-2">
                      <span>快退 3s / 快进 5s</span>
                      <kbd className="shrink-0 rounded bg-[#F3EFE7] px-1.5 py-0.5 font-mono text-[11px] dark:bg-[#222833]">← / →</kbd>
                    </div>
                    <div className="flex justify-between gap-2">
                      <span>重听近 5s 或 A-B 段</span>
                      <kbd className="shrink-0 rounded bg-[#F3EFE7] px-1.5 py-0.5 font-mono text-[11px] dark:bg-[#222833]">R</kbd>
                    </div>
                    <div className="flex justify-between gap-2">
                      <span>切换听力原文 3 态</span>
                      <kbd className="shrink-0 rounded bg-[#F3EFE7] px-1.5 py-0.5 font-mono text-[11px] dark:bg-[#222833]">T</kbd>
                    </div>
                    <div className="flex justify-between gap-2">
                      <span>当前题选 A-D</span>
                      <kbd className="shrink-0 rounded bg-[#F3EFE7] px-1.5 py-0.5 font-mono text-[11px] dark:bg-[#222833]">A-D / 1-4</kbd>
                    </div>
                    <div className="flex justify-between gap-2">
                      <span>下一题 / 上一题（移动焦点）</span>
                      <kbd className="shrink-0 rounded bg-[#F3EFE7] px-1.5 py-0.5 font-mono text-[11px] dark:bg-[#222833]">J / K</kbd>
                    </div>
                  </div>
                </div>
              )}
            </div>
          </div>

          {/* Dedicated full-width timeline on mobile; flexible middle track on md+ */}
          <div className="flex w-full min-w-0 flex-1 items-center gap-2">
            <span
              data-testid="audio-current-label"
              className="shrink-0 font-mono text-[11px] tabular-nums text-[#5A626E] dark:text-[#9BA3B0]"
            >
              {fmtTime(currentTime)}
            </span>
            <input
              type="range"
              min={0}
              max={duration > 0 ? duration : 100}
              step={0.1}
              value={Math.min(currentTime, duration || 100)}
              onChange={(e) => seekTo(Number(e.target.value))}
              aria-label="听力进度条"
              className="h-1.5 min-w-0 flex-1 cursor-pointer accent-[#254E7A] dark:accent-[#72A7E5]"
            />
            <span
              data-testid="audio-duration-label"
              className="shrink-0 text-right font-mono text-[11px] tabular-nums text-[#5A626E] dark:text-[#9BA3B0]"
            >
              {fmtTime(duration)}
            </span>
          </div>
        </div>

        {(audioError || title) && (
          <div className="flex min-w-0 items-center justify-between gap-2 text-[11px]">
            {title && (
              <span className="min-w-0 truncate text-[#5A626E] dark:text-[#9BA3B0]">精听音轨 · {title}</span>
            )}
            {audioError && <span className="shrink-0 text-[#B83B3B] dark:text-rose-400">{audioError}</span>}
          </div>
        )}
      </div>
    </div>
  )
})
