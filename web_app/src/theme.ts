export const THEME_KEY = 'grc-theme'

export type ThemePreference = 'light' | 'dark' | 'system'

// Read light/dark/system from localStorage (default system).
export function getStoredThemePreference(): ThemePreference {
  if (typeof localStorage === 'undefined') return 'system'
  const v = localStorage.getItem(THEME_KEY)
  if (v === 'dark' || v === 'light' || v === 'system') return v
  return 'system'
}

// Persist theme choice for the next visit.
export function setStoredThemePreference(preference: ThemePreference): void {
  localStorage.setItem(THEME_KEY, preference)
}

// True when the OS/browser prefers dark mode (for "system" theme).
export function prefersColorSchemeDark(): boolean {
  if (typeof window === 'undefined' || !window.matchMedia) return false
  return window.matchMedia('(prefers-color-scheme: dark)').matches
}

// Map preference to a concrete dark-or-not flag.
export function resolveIsDark(preference: ThemePreference): boolean {
  if (preference === 'dark') return true
  if (preference === 'light') return false
  return prefersColorSchemeDark()
}

// Toggle the `dark` class on document.documentElement for Tailwind dark mode.
export function applyDarkClass(isDark: boolean): void {
  const root = document.documentElement
  if (isDark) root.classList.add('dark')
  else root.classList.remove('dark')
}

// Convenience: resolve preference and apply the dark class in one call.
export function applyFromPreference(preference: ThemePreference): void {
  applyDarkClass(resolveIsDark(preference))
}
