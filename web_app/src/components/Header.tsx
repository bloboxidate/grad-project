import { useNavigate } from 'react-router-dom'
import ThemeSwitcher from './ThemeSwitcher'
import type { ThemePreference } from '../theme'

interface HeaderProps {
  role: 'admin' | 'employee'
  themePreference: ThemePreference
  onThemePreferenceChange: (value: ThemePreference) => void
}

// Top bar: portal title, theme toggle, logout (JWT cleared in api helpers on 401).
const Header = ({ role, themePreference, onThemePreferenceChange }: HeaderProps) => {
  const navigate = useNavigate()

  // Clear role cookie and return to login (token may still exist until next API call).
  const handleLogout = () => {
    localStorage.removeItem('userRole')
    navigate('/login')
  }

  return (
    <header className="bg-white dark:bg-slate-800 border-b border-slate-200/80 dark:border-slate-700/80 shadow-sm h-[57px] flex items-center flex-shrink-0">
      <div className="flex justify-between items-center w-full px-4 sm:px-6 gap-3 min-w-0">
        <div className="flex items-center gap-3 min-w-0">
          <div className="h-8 w-1 rounded-full bg-blue-500 dark:bg-blue-400 shrink-0" />
          <h1 className="text-lg font-semibold text-slate-800 dark:text-slate-100 truncate">
            {role === 'admin' ? 'Admin Portal' : 'Employee Portal'}
          </h1>
        </div>
        <div className="flex items-center gap-2 sm:gap-3 shrink-0">
          <span className="hidden md:inline text-sm text-slate-500 dark:text-slate-400 bg-slate-50 dark:bg-slate-700/80 px-2 py-1 rounded-md">
            {role === 'admin' ? 'Administrator' : 'Employee'}
          </span>
          <ThemeSwitcher value={themePreference} onChange={onThemePreferenceChange} variant="compact" />
          <button
            onClick={handleLogout}
            className="text-sm text-slate-600 dark:text-slate-300 hover:text-slate-900 dark:hover:text-slate-100 hover:bg-slate-100 dark:hover:bg-slate-700 px-2 sm:px-3 py-1.5 rounded-md transition-colors whitespace-nowrap"
          >
            Logout
          </button>
        </div>
      </div>
    </header>
  )
}

export default Header
