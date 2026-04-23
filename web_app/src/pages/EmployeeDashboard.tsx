import { useEffect, useState } from 'react'
import Card from '../components/Card'
import { apiJson } from '../api'

interface BackendPolicy {
  id: number
  title: string
  updated_at: string
}

// Employee home: quick list of published policies.
const EmployeeDashboard = () => {
  const [policies, setPolicies] = useState<BackendPolicy[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    // Fetch policy list for dashboard cards.
    const loadPolicies = async () => {
      try {
        const data = await apiJson<BackendPolicy[]>('/policies/', {
          method: 'GET',
        })
        setPolicies(data)
      } catch (err) {
        let message = 'Failed to load policies.'
        if (err instanceof Error) {
          message = err.message
        }
        setError(message)
      } finally {
        setLoading(false)
      }
    }

    loadPolicies()
  }, [])

  return (
    <div className="px-4 sm:px-6 lg:px-8 max-w-[1600px] mx-auto">
      <div className="mb-8 pb-6 border-b border-slate-200/60 dark:border-slate-700/60">
        <h1 className="text-3xl font-bold text-gray-900 dark:text-slate-100">Employee Dashboard</h1>
        <p className="mt-2 text-sm text-gray-600 dark:text-slate-400">
          View your assigned policies and compliance status
        </p>
      </div>

      <Card title="Assigned Policies" className="mb-8">
        {loading && <p className="text-gray-600 dark:text-slate-400">Loading policies...</p>}
        {error && <p className="text-red-600 dark:text-red-400">{error}</p>}

        {!loading && !error && (
          <ul className="divide-y divide-gray-200 dark:divide-slate-600">
            {policies.map((policy) => (
              <li key={policy.id}>
                <div className="px-4 py-4 sm:px-6">
                  <div className="flex items-center justify-between">
                    <div className="flex items-center">
                      <div className="flex-shrink-0">
                        <div className="w-10 h-10 bg-blue-100 dark:bg-blue-900/40 rounded-md flex items-center justify-center">
                          <span className="text-blue-600 dark:text-blue-400 font-semibold">P</span>
                        </div>
                      </div>
                      <div className="ml-4">
                        <div className="text-sm font-medium text-gray-900 dark:text-slate-100">
                          {policy.title}
                        </div>
                        <div className="text-sm text-gray-500 dark:text-slate-400">
                          Last updated:{' '}
                          {new Date(policy.updated_at).toLocaleDateString()}
                        </div>
                      </div>
                    </div>
                    <div>
                      <span className="px-2 inline-flex text-xs leading-5 font-semibold rounded-full bg-green-100 dark:bg-green-900/50 text-green-800 dark:text-green-200">
                        Active
                      </span>
                    </div>
                  </div>
                </div>
              </li>
            ))}
            {policies.length === 0 && (
              <li className="px-4 py-4 text-sm text-gray-600 dark:text-slate-400">
                No policies available yet.
              </li>
            )}
          </ul>
        )}
      </Card>

      <Card>
        <h3 className="text-lg font-medium text-gray-900 dark:text-slate-100 mb-4">
          Quick Actions
        </h3>
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <button className="bg-blue-600 dark:bg-blue-500 text-white px-4 py-2 rounded-md hover:bg-blue-700 dark:hover:bg-blue-600 text-sm font-medium">
            View All Policies
          </button>
          <button className="bg-gray-200 dark:bg-slate-600 text-gray-700 dark:text-slate-200 px-4 py-2 rounded-md hover:bg-gray-300 dark:hover:bg-slate-500 text-sm font-medium">
            Request Policy Review
          </button>
        </div>
      </Card>
    </div>
  )
}

export default EmployeeDashboard

