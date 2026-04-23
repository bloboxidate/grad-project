import { useEffect, useMemo, useState } from 'react'
import { clearAuth, getAuthToken } from '../api'

/**
 * Shows a sticky banner near the top of the app when the user's JWT is about to
 * expire. We read the ``exp`` claim directly from the token (no signature
 * verification — this is purely a UX hint; the backend is still the source of
 * truth for session validity).
 *
 * Warning threshold: 5 minutes before expiry. Updates every 15 seconds.
 * The "Sign in again" button just clears auth and sends the user to /login,
 * letting them re-authenticate without losing unsaved work on their local tab.
 */

const WARN_SECONDS = 5 * 60
const POLL_MS = 15_000

// Read JWT `exp` (unix seconds) from an unparsed token string (UX only).
function decodeJwtExp(token: string): number | null {
  try {
    const parts = token.split('.')
    if (parts.length < 2) return null
    // JWT payload is base64url, not plain base64.
    const b64 = parts[1].replace(/-/g, '+').replace(/_/g, '/')
    const pad = b64.length % 4 === 0 ? '' : '='.repeat(4 - (b64.length % 4))
    const json = atob(b64 + pad)
    const payload = JSON.parse(json) as { exp?: number }
    return typeof payload.exp === 'number' ? payload.exp : null
  } catch {
    return null
  }
}

// Human-readable countdown for the banner (e.g. "4m 30s").
function formatRemaining(seconds: number): string {
  if (seconds <= 0) return 'now'
  const m = Math.floor(seconds / 60)
  const s = Math.floor(seconds % 60)
  if (m <= 0) return `${s}s`
  if (s === 0) return `${m}m`
  return `${m}m ${s.toString().padStart(2, '0')}s`
}

// Sticky warning when JWT is within WARN_SECONDS of exp; offers re-login.
const SessionExpiryBanner = () => {
  const [now, setNow] = useState<number>(() => Math.floor(Date.now() / 1000))
  const [dismissed, setDismissed] = useState<number | null>(null)

  const exp = useMemo(() => {
    const t = getAuthToken()
    return t ? decodeJwtExp(t) : null
  }, [])

  useEffect(() => {
    if (!exp) return
    const id = window.setInterval(() => {
      setNow(Math.floor(Date.now() / 1000))
    }, POLL_MS)
    return () => window.clearInterval(id)
  }, [exp])

  if (!exp) return null
  const remaining = exp - now
  if (remaining > WARN_SECONDS) return null
  // Allow user to dismiss the banner for the remaining life of this exp.
  if (dismissed === exp) return null

  const expired = remaining <= 0

  // Clear client auth and hard-navigate to login.
  const handleSignOut = () => {
    clearAuth()
    window.location.href = '/login'
  }

  const bg = expired
    ? 'bg-rose-600 text-white'
    : 'bg-amber-500 text-slate-900'

  return (
    <div
      role="alert"
      className={`sticky top-0 z-50 w-full ${bg} shadow-md`}
    >
      <div className="max-w-7xl mx-auto px-4 py-2 flex flex-wrap items-center gap-3 text-sm font-medium">
        <span className="flex-1">
          {expired ? (
            <>Your session has expired. Please sign in again to continue.</>
          ) : (
            <>Your session will expire in <span className="font-semibold">{formatRemaining(remaining)}</span>. Sign in again to avoid losing work.</>
          )}
        </span>
        <button
          type="button"
          onClick={handleSignOut}
          className="px-3 py-1 rounded-md bg-black/20 hover:bg-black/30 text-white font-semibold"
        >
          Sign in again
        </button>
        {!expired && (
          <button
            type="button"
            onClick={() => setDismissed(exp)}
            className="px-2 py-1 rounded-md bg-black/10 hover:bg-black/20"
            aria-label="Dismiss"
          >
            ×
          </button>
        )}
      </div>
    </div>
  )
}

export default SessionExpiryBanner
