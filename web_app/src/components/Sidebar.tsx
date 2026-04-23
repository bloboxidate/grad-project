import { Link, useLocation } from 'react-router-dom'
import polisyncLogo from '../assets/polisync-logo.svg'

interface SidebarProps {
  role: 'admin' | 'employee'
}

// Role-based nav links with active-route styling.
const Sidebar = ({ role }: SidebarProps) => {
  const location = useLocation()

  const adminLinks = [
    { path: '/admin/dashboard', label: 'Dashboard', icon: '📊' },
    { path: '/admin/employees', label: 'Employees', icon: '👥' },
    { path: '/admin/policy-gap', label: 'Policy Gap Analyzer', icon: '🔍' },
    { path: '/admin/egyptian-legal', label: 'Egyptian Legal Analyzer', icon: '⚖️' },
    { path: '/admin/chatbot', label: 'Chatbot', icon: '💬' },
    { path: '/admin/gamification', label: 'Gamification', icon: '🎮' },
    { path: '/admin/reports', label: 'Reports', icon: '📄' },
  ]

  const employeeLinks = [
    { path: '/employee/dashboard', label: 'Dashboard', icon: '📊' },
    { path: '/employee/policy-documents', label: 'Policy Documents', icon: '📄' },
    { path: '/employee/chatbot', label: 'Policy Chatbot', icon: '💬' },
    { path: '/employee/gamification', label: 'Quizzes', icon: '📝' },
  ]

  const links = role === 'admin' ? adminLinks : employeeLinks

  return (
    <aside className="w-64 flex-shrink-0 flex flex-col min-h-full bg-white dark:bg-slate-800 border-r border-slate-200/90 dark:border-slate-700/90 shadow-sm">
      <div className="h-[57px] px-6 border-b border-slate-200/80 dark:border-slate-700/80 bg-white dark:bg-slate-800 flex-shrink-0 flex items-center">
        <div className="flex items-center gap-2">
          <img
            src={polisyncLogo}
            alt="PoliSync"
            className="w-8 h-8 rounded-lg shadow-sm"
            draggable={false}
          />
          <h2 className="text-lg font-bold text-blue-600 dark:text-blue-400 tracking-tight">PoliSync</h2>
        </div>
      </div>
      <nav className="flex-1 py-4">
        {links.map((link) => {
          const isActive = location.pathname === link.path
          return (
            <Link
              key={link.path}
              to={link.path}
              className={`flex items-center px-5 py-2.5 mx-2 rounded-lg text-sm font-medium transition-colors ${
                isActive
                  ? 'bg-blue-50 dark:bg-blue-900/40 text-blue-700 dark:text-blue-300 border border-blue-100 dark:border-blue-800 shadow-sm'
                  : 'text-slate-600 dark:text-slate-400 hover:bg-slate-50 dark:hover:bg-slate-700/50 hover:text-slate-900 dark:hover:text-slate-100 border border-transparent'
              }`}
            >
              <span className="mr-3 text-base opacity-90">{link.icon}</span>
              {link.label}
            </Link>
          )
        })}
      </nav>
      <div className="p-4 border-t border-slate-100 dark:border-slate-700 text-xs text-slate-400 dark:text-slate-500 flex-shrink-0">
        Compliance & risk
      </div>
    </aside>
  )
}

export default Sidebar

