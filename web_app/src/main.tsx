import React from 'react'
import ReactDOM from 'react-dom/client'
import App from './App.tsx'
import './index.css'
import ErrorBoundary from './components/ErrorBoundary'
import { applyDarkClass, getStoredThemePreference, resolveIsDark } from './theme'

// Apply saved preference before first paint (login + no flash). Default is "system" → device setting.
applyDarkClass(resolveIsDark(getStoredThemePreference()))

// Mount the app under StrictMode with a top-level error boundary.
ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <ErrorBoundary>
      <App />
    </ErrorBoundary>
  </React.StrictMode>,
)
