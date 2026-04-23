import { Component } from 'react'
import type { ErrorInfo, ReactNode } from 'react'

interface ErrorBoundaryProps {
  children: ReactNode
}

interface ErrorBoundaryState {
  error: Error | null
}

/**
 * Top-level React error boundary. Catches render-time exceptions from any
 * descendant and shows a recoverable fallback instead of a blank white screen.
 *
 * We don't report to an external service (no Sentry/etc. configured in this
 * project) but we do log to the console so the error is visible in DevTools.
 */
class ErrorBoundary extends Component<ErrorBoundaryProps, ErrorBoundaryState> {
  state: ErrorBoundaryState = { error: null }

  // React lifecycle: store the thrown error so render can show fallback.
  static getDerivedStateFromError(error: Error): ErrorBoundaryState {
    return { error }
  }

  // React lifecycle: log stack for DevTools (no external error service).
  componentDidCatch(error: Error, info: ErrorInfo): void {
    console.error('[PoliSync] Unhandled render error:', error, info)
  }

  // User chooses full reload from the fallback UI.
  handleReload = () => {
    window.location.reload()
  }

  // User chooses retry: clear error and render children again.
  handleReset = () => {
    this.setState({ error: null })
  }

  // Normal tree or error fallback panel.
  render(): ReactNode {
    const { error } = this.state
    if (!error) return this.props.children

    return (
      <div className="min-h-screen flex items-center justify-center bg-slate-100 dark:bg-slate-900 px-4">
        <div className="max-w-lg w-full bg-white dark:bg-slate-800 rounded-2xl shadow-xl p-8 border border-slate-200 dark:border-slate-700">
          <h1 className="text-2xl font-bold text-slate-900 dark:text-slate-100 mb-2">
            Something went wrong
          </h1>
          <p className="text-slate-600 dark:text-slate-400 mb-4">
            The page hit an unexpected error and couldn't finish rendering. You can try to recover
            without losing your place, or reload the app if the problem persists.
          </p>
          <details className="text-xs text-slate-500 dark:text-slate-400 bg-slate-50 dark:bg-slate-900/40 rounded-md p-3 mb-5 border border-slate-200 dark:border-slate-700">
            <summary className="cursor-pointer font-medium">Technical details</summary>
            <pre className="mt-2 whitespace-pre-wrap break-words">
              {error.name}: {error.message}
              {error.stack ? `\n\n${error.stack}` : ''}
            </pre>
          </details>
          <div className="flex gap-2">
            <button
              type="button"
              onClick={this.handleReset}
              className="px-4 py-2 rounded-md bg-indigo-600 hover:bg-indigo-500 text-white text-sm font-medium"
            >
              Try again
            </button>
            <button
              type="button"
              onClick={this.handleReload}
              className="px-4 py-2 rounded-md bg-slate-200 dark:bg-slate-700 hover:bg-slate-300 dark:hover:bg-slate-600 text-slate-800 dark:text-slate-100 text-sm font-medium"
            >
              Reload app
            </button>
          </div>
        </div>
      </div>
    )
  }
}

export default ErrorBoundary
