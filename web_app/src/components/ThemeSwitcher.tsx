import type { ThemePreference } from '../theme'

interface ThemeSwitcherProps {
  value: ThemePreference
  onChange: (value: ThemePreference) => void
  /** Larger touch targets and label on login */
  variant?: 'compact' | 'prominent'
}

const options: { value: ThemePreference; label: string; title: string }[] = [
  { value: 'system', label: 'Auto', title: 'Match device light or dark mode' },
  { value: 'light', label: 'Light', title: 'Always light' },
  { value: 'dark', label: 'Dark', title: 'Always dark' },
]

// Segmented control for light / dark / system appearance.
export default function ThemeSwitcher({ value, onChange, variant = 'compact' }: ThemeSwitcherProps) {
  const base =
    variant === 'prominent'
      ? 'rounded-lg border border-slate-200 dark:border-slate-600 bg-slate-50/80 dark:bg-slate-700/50 p-1'
      : 'rounded-md border border-slate-200/90 dark:border-slate-600/90 bg-slate-50/90 dark:bg-slate-700/40 p-0.5'

  const btn =
    variant === 'prominent'
      ? 'flex-1 px-3 py-2.5 text-sm font-medium rounded-md transition-colors'
      : 'px-2.5 py-1.5 text-xs font-medium rounded transition-colors sm:px-3'

  return (
    <div className={variant === 'prominent' ? 'w-full' : ''}>
      {variant === 'prominent' && (
        <p className="text-xs font-medium text-slate-500 dark:text-slate-400 mb-2">Appearance</p>
      )}
      <div className={`flex gap-0.5 ${base}`} role="group" aria-label="Theme">
        {options.map((opt) => {
          const active = value === opt.value
          return (
            <button
              key={opt.value}
              type="button"
              title={opt.title}
              aria-pressed={active}
              onClick={() => onChange(opt.value)}
              className={`${btn} ${
                active
                  ? 'bg-white dark:bg-slate-600 text-blue-700 dark:text-blue-200 shadow-sm ring-1 ring-slate-200/80 dark:ring-slate-500/80'
                  : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-slate-100 hover:bg-slate-100/80 dark:hover:bg-slate-600/50'
              }`}
            >
              {opt.label}
            </button>
          )
        })}
      </div>
    </div>
  )
}
