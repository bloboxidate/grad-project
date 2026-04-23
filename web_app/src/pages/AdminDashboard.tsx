import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { apiJson } from '../api'
import Card from '../components/Card'

interface DashboardStats {
  policies_count: number
  analyzed_documents_count: number
  games_count: number
  quizzes_count: number
  users_count: number
  employees_count: number
  game_completions_count: number
  quiz_attempts_count: number
}

// KPI cards loaded from `/admin/dashboard-stats`.
const AdminDashboard = () => {
  const [stats, setStats] = useState<DashboardStats | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    apiJson<DashboardStats>('/admin/dashboard-stats')
      .then(setStats)
      .catch((err) => setError(err instanceof Error ? err.message : 'Failed to load dashboard'))
      .finally(() => setLoading(false))
  }, [])

  if (loading) {
    return (
      <div className="px-4 sm:px-6 lg:px-8">
        <div className="mb-8">
          <h1 className="text-3xl font-bold text-gray-900 dark:text-slate-100">Admin Dashboard</h1>
          <p className="mt-2 text-sm text-gray-600 dark:text-slate-400">Loading…</p>
        </div>
      </div>
    )
  }

  if (error) {
    return (
      <div className="px-4 sm:px-6 lg:px-8">
        <div className="mb-8">
          <h1 className="text-3xl font-bold text-gray-900 dark:text-slate-100">Admin Dashboard</h1>
          <p className="mt-2 text-sm text-red-600 dark:text-red-400">{error}</p>
        </div>
      </div>
    )
  }

  const s = stats!

  const kpis = [
    {
      label: 'Analyzed documents',
      value: s.analyzed_documents_count,
      description: 'Documents with gap analysis',
      link: '/admin/policy-gap',
      linkLabel: 'View all',
    },
    {
      label: 'Games / Quizzes',
      value: s.games_count + s.quizzes_count,
      description: `${s.games_count} active games, ${s.quizzes_count} quizzes`,
      link: '/admin/gamification',
      linkLabel: 'Manage',
    },
    {
      label: 'Employees',
      value: s.employees_count,
      description: 'Registered employee accounts',
      link: '/admin/employees',
      linkLabel: 'Manage',
    },
    {
      label: 'Game completions',
      value: s.game_completions_count + s.quiz_attempts_count,
      description: `${s.game_completions_count} challenges, ${s.quiz_attempts_count} quiz attempts`,
      link: '/admin/gamification',
      linkLabel: 'Leaderboard',
    },
  ]

  return (
    <div className="px-4 sm:px-6 lg:px-8 max-w-[1600px] mx-auto">
      <div className="mb-8 pb-6 border-b border-slate-200/60 dark:border-slate-700/60">
        <div className="flex items-center gap-3 mb-2">
          <div className="h-9 w-1 rounded-full bg-blue-500 dark:bg-blue-400" />
          <h1 className="text-3xl font-bold text-slate-800 dark:text-slate-100 tracking-tight">Admin Dashboard</h1>
        </div>
        <p className="text-sm text-slate-500 dark:text-slate-400 ml-4">
          Overview of compliance and risk management metrics
        </p>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-5 gap-5 mb-8">
        {kpis.map((kpi) => (
          <Card key={kpi.label} className="flex flex-col h-full">
            <div className="flex-1 min-h-0">
              <p className="text-sm font-medium text-gray-500 dark:text-slate-400">{kpi.label}</p>
              <p className="mt-1 text-2xl font-semibold text-gray-900 dark:text-slate-100">{kpi.value}</p>
              <p className="mt-1 text-xs text-gray-600 dark:text-slate-400">{kpi.description}</p>
            </div>
            {kpi.link && kpi.linkLabel && (
              <div className="mt-auto pt-3 border-t border-slate-100 dark:border-slate-700 flex-shrink-0">
                <Link
                  to={kpi.link}
                  className="text-sm font-medium text-blue-600 dark:text-blue-400 hover:text-blue-700 dark:hover:text-blue-300 whitespace-nowrap inline-flex items-center gap-1"
                >
                  {kpi.linkLabel}
                  <span className="text-blue-400 dark:text-blue-400">→</span>
                </Link>
              </div>
            )}
          </Card>
        ))}
      </div>

      <Card title="Quick actions">
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
          <Link
            to="/admin/policy-gap"
            className="flex items-center gap-3 p-4 rounded-lg border border-gray-200 dark:border-slate-600 hover:bg-gray-50 dark:hover:bg-slate-700/50 hover:border-blue-200 dark:hover:border-blue-700"
          >
            <span className="text-2xl">🔍</span>
            <div>
              <p className="font-medium text-gray-900 dark:text-slate-100">Policy Gap Analyzer</p>
              <p className="text-sm text-gray-500 dark:text-slate-400">Upload policies and run compliance gap analysis</p>
            </div>
          </Link>
          <Link
            to="/admin/gamification"
            className="flex items-center gap-3 p-4 rounded-lg border border-gray-200 dark:border-slate-600 hover:bg-gray-50 dark:hover:bg-slate-700/50 hover:border-blue-200 dark:hover:border-blue-700"
          >
            <span className="text-2xl">🎮</span>
            <div>
              <p className="font-medium text-gray-900 dark:text-slate-100">Gamification</p>
              <p className="text-sm text-gray-500 dark:text-slate-400">View leaderboard and manage challenges</p>
            </div>
          </Link>
          <Link
            to="/admin/reports"
            className="flex items-center gap-3 p-4 rounded-lg border border-gray-200 dark:border-slate-600 hover:bg-gray-50 dark:hover:bg-slate-700/50 hover:border-blue-200 dark:hover:border-blue-700"
          >
            <span className="text-2xl">📄</span>
            <div>
              <p className="font-medium text-gray-900 dark:text-slate-100">Reports</p>
              <p className="text-sm text-gray-500 dark:text-slate-400">Compliance and activity reports</p>
            </div>
          </Link>
        </div>
      </Card>
    </div>
  )
}

export default AdminDashboard
