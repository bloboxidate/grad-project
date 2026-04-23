import { useEffect, useState } from 'react'
import { apiJson } from '../api'

export interface ModelsStatusResponse {
  local: { available: boolean; name: string }
  grc: { available: boolean; name: string; enabled: boolean }
  policy_gap?: {
    dual_validation_default: boolean
    primary_local_model: string
    validation_local_model: string
  }
}

interface ModelSelectorProps {
  value: string
  onChange: (choice: string) => void
}

// Green/gray indicator dot for LM availability in the selector.
function StatusDot({ ok }: { ok: boolean }) {
  return (
    <span
      className={`inline-block h-2 w-2 rounded-full shrink-0 ${
        ok ? 'bg-emerald-500' : 'bg-slate-300 dark:bg-slate-600'
      }`}
      aria-hidden
    />
  )
}

// Local vs GRC model toggle with live `/models-status` health dots.
const ModelSelector = ({ value, onChange }: ModelSelectorProps) => {
  const [status, setStatus] = useState<ModelsStatusResponse | null>(null)
  const [loaded, setLoaded] = useState(false)

  useEffect(() => {
    let cancelled = false
    apiJson<ModelsStatusResponse>('/models-status', { method: 'GET' })
      .then((data) => {
        if (!cancelled) setStatus(data)
      })
      .catch(() => {
        if (!cancelled) {
          setStatus({
            local: { available: false, name: 'Local' },
            grc: { available: false, name: 'GRC', enabled: false },
          })
        }
      })
      .finally(() => {
        if (!cancelled) setLoaded(true)
      })
    return () => {
      cancelled = true
    }
  }, [])

  useEffect(() => {
    if (!status?.grc.enabled) return
    if (value === 'grc' && !status.grc.available) {
      onChange('local')
    }
  }, [status, value, onChange])

  if (!loaded || !status) {
    return (
      <div className="text-xs text-slate-500 dark:text-slate-400 animate-pulse">AI backend…</div>
    )
  }

  if (!status.grc.enabled) {
    return null
  }

  const localSel = value === 'local'
  const grcSel = value === 'grc'
  const grcOffline = !status.grc.available

  const pillBase =
    'inline-flex items-center gap-2 px-3 py-1.5 rounded-full text-sm font-medium border transition-colors'
  const pillInactive =
    'border-slate-200 dark:border-slate-600 bg-white dark:bg-slate-800 text-slate-600 dark:text-slate-300 hover:bg-slate-50 dark:hover:bg-slate-700/80'
  const pillActive =
    'border-blue-500 dark:border-blue-400 bg-blue-50 dark:bg-blue-900/30 text-blue-800 dark:text-blue-200'

  return (
    <div className="flex flex-wrap items-center gap-2" role="group" aria-label="AI model">
      <span className="text-xs font-medium text-slate-500 dark:text-slate-400 mr-1">AI:</span>
      <button
        type="button"
        onClick={() => onChange('local')}
        className={`${pillBase} ${localSel ? pillActive : pillInactive}`}
      >
        <StatusDot ok={status.local.available} />
        Local
      </button>
      <button
        type="button"
        disabled={grcOffline}
        onClick={() => !grcOffline && onChange('grc')}
        title={grcOffline ? 'GRC model is offline' : 'Use hosted GRC model'}
        className={`${pillBase} ${grcSel ? pillActive : pillInactive} ${
          grcOffline ? 'opacity-50 cursor-not-allowed' : ''
        }`}
      >
        <StatusDot ok={status.grc.available} />
        GRC Model
        {grcOffline ? (
          <span className="text-[11px] text-slate-400 dark:text-slate-500 font-normal">(offline)</span>
        ) : null}
      </button>
    </div>
  )
}

export default ModelSelector
