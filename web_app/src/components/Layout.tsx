import { Outlet } from 'react-router-dom'
import Sidebar from './Sidebar'
import Header from './Header'
import SessionExpiryBanner from './SessionExpiryBanner'
import { useThemePreference } from '../useThemePreference'

// Authenticated shell: sidebar, header, session banner, and routed page outlet.
const Layout = () => {
  const { preference, setPreference } = useThemePreference()

  // ProtectedRoute guarantees a valid token and role before this component
  // mounts, so we can safely read the role here without a redirect guard.
  const storedRole = localStorage.getItem('userRole')
  const role: 'admin' | 'employee' = storedRole === 'admin' ? 'admin' : 'employee'

  return (
    <div className="h-screen overflow-y-auto bg-slate-100/80 dark:bg-slate-900">
      <SessionExpiryBanner />
      <div className="flex min-h-full items-stretch">
        <Sidebar role={role} />
        <div className="flex-1 flex flex-col min-w-0 self-start">
          <Header role={role} themePreference={preference} onThemePreferenceChange={setPreference} />
          <main className="app-main-bg py-6">
            <Outlet />
          </main>
        </div>
      </div>
    </div>
  )
}

export default Layout
