import { useEffect, useState } from 'react'
import {
  applyDarkClass,
  getStoredThemePreference,
  resolveIsDark,
  setStoredThemePreference,
  type ThemePreference,
} from './theme'

// Hook: persisted light/dark/system theme, syncs `dark` class and listens for OS changes in system mode.
export function useThemePreference() {
  const [preference, setPreferenceState] = useState<ThemePreference>(() => getStoredThemePreference())

  // Update React state and localStorage together.
  const setPreference = (next: ThemePreference) => {
    setPreferenceState(next)
    setStoredThemePreference(next)
  }

  useEffect(() => {
    setStoredThemePreference(preference)
    // Apply Tailwind dark class from current preference.
    const sync = () => {
      applyDarkClass(resolveIsDark(preference))
    }
    sync()

    if (preference !== 'system') return

    const mq = window.matchMedia('(prefers-color-scheme: dark)')
    // Re-sync when OS theme changes while in "system" mode.
    const onChange = () => sync()
    mq.addEventListener('change', onChange)
    return () => mq.removeEventListener('change', onChange)
  }, [preference])

  return { preference, setPreference }
}
