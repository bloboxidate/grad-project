import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { apiJson, apiDelete } from '../api'
import Card from '../components/Card'
import Table from '../components/Table'

interface Employee {
  id: number
  email: string
  full_name: string | null
  is_active: boolean
  created_at: string
  total_points: number
}

// CRUD-lite for employee users: list, add, password reset, delete.
const AdminEmployees = () => {
  const [employees, setEmployees] = useState<Employee[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [showAddForm, setShowAddForm] = useState(false)
  const [passwordEmployeeId, setPasswordEmployeeId] = useState<number | null>(null)
  const [newPassword, setNewPassword] = useState('')
  const [addEmail, setAddEmail] = useState('')
  const [addFullName, setAddFullName] = useState('')
  const [addPassword, setAddPassword] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [message, setMessage] = useState<{ type: 'success' | 'error'; text: string } | null>(null)

  // Refresh table from `/admin/employees`.
  const loadEmployees = () => {
    setLoading(true)
    setError(null)
    apiJson<unknown>('/admin/employees')
      .then((data) => {
        const list = Array.isArray(data) ? data : []
        setEmployees(list as Employee[])
        setError(null)
      })
      .catch((err) => {
        setError(err instanceof Error ? err.message : 'Failed to load employees')
        setEmployees([])
      })
      .finally(() => setLoading(false))
  }

  useEffect(() => {
    loadEmployees()
  }, [])

  // POST new employee then prepend to table state.
  const handleAddEmployee = (e: React.FormEvent) => {
    e.preventDefault()
    if (!addEmail.trim()) return
    setSubmitting(true)
    setMessage(null)
    apiJson<Employee>('/admin/employees', {
      method: 'POST',
      body: JSON.stringify({
        email: addEmail.trim(),
        full_name: addFullName.trim() || null,
        password: addPassword,
      }),
    })
      .then((created) => {
        setEmployees((prev) => [created, ...prev])
        setShowAddForm(false)
        setAddEmail('')
        setAddFullName('')
        setAddPassword('')
        setMessage({ type: 'success', text: 'Employee added successfully.' })
      })
      .catch((err) => setMessage({ type: 'error', text: err instanceof Error ? err.message : 'Failed to add employee' }))
      .finally(() => setSubmitting(false))
  }

  // PATCH password for the row in `passwordEmployeeId`.
  const handleSetPassword = (e: React.FormEvent) => {
    e.preventDefault()
    if (passwordEmployeeId == null || !newPassword.trim()) return
    setSubmitting(true)
    setMessage(null)
    apiJson(`/admin/employees/${passwordEmployeeId}/password`, {
      method: 'PATCH',
      body: JSON.stringify({ new_password: newPassword }),
    })
      .then(() => {
        setPasswordEmployeeId(null)
        setNewPassword('')
        setMessage({ type: 'success', text: 'Password updated.' })
      })
      .catch((err) => setMessage({ type: 'error', text: err instanceof Error ? err.message : 'Failed to update password' }))
      .finally(() => setSubmitting(false))
  }

  // DELETE employee after confirm; drop from local state.
  const handleRemove = (emp: Employee) => {
    if (!window.confirm(`Remove employee "${emp.full_name || emp.email}"? This cannot be undone.`)) return
    setSubmitting(true)
    setMessage(null)
    apiDelete(`/admin/employees/${emp.id}`)
      .then(() => {
        setEmployees((prev) => prev.filter((e) => e.id !== emp.id))
        setMessage({ type: 'success', text: 'Employee removed.' })
      })
      .catch((err) => setMessage({ type: 'error', text: err instanceof Error ? err.message : 'Failed to remove employee' }))
      .finally(() => setSubmitting(false))
  }

  // Short locale datetime for the employees table.
  const formatDate = (iso: string) => {
    if (!iso) return '—'
    return new Date(iso).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' })
  }

  if (loading) {
    return (
      <div className="px-4 sm:px-6 lg:px-8 max-w-[1600px] mx-auto">
        <div className="mb-8 pb-6 border-b border-slate-200/60 dark:border-slate-700/60">
          <div className="flex items-center gap-3 mb-2">
            <div className="h-9 w-1 rounded-full bg-blue-500 dark:bg-blue-400" />
            <h1 className="text-3xl font-bold text-slate-800 dark:text-slate-100 tracking-tight">Manage employees</h1>
          </div>
          <p className="mt-2 text-sm text-slate-500 dark:text-slate-400 ml-4">Loading…</p>
        </div>
      </div>
    )
  }

  return (
    <div className="px-4 sm:px-6 lg:px-8 max-w-[1600px] mx-auto">
      <div className="mb-8 pb-6 border-b border-slate-200/60 dark:border-slate-700/60 flex flex-wrap items-center justify-between gap-4">
        <div>
          <div className="flex items-center gap-3 mb-2">
            <div className="h-9 w-1 rounded-full bg-blue-500 dark:bg-blue-400" />
            <h1 className="text-3xl font-bold text-slate-800 dark:text-slate-100 tracking-tight">Manage employees</h1>
          </div>
          <p className="text-sm text-slate-500 dark:text-slate-400 ml-4">
            View, add, and manage registered employee accounts.
          </p>
        </div>
        <Link
          to="/admin/dashboard"
          className="text-sm font-medium text-blue-600 dark:text-blue-400 hover:text-blue-700 dark:hover:text-blue-300 inline-flex items-center gap-1"
        >
          <span className="text-blue-400">←</span> Back to dashboard
        </Link>
      </div>

      {message && (
        <div
          className={`mb-4 rounded-md p-3 text-sm ${message.type === 'success' ? 'bg-green-50 dark:bg-green-900/30 text-green-800 dark:text-green-200' : 'bg-red-50 dark:bg-red-900/30 text-red-800 dark:text-red-200'}`}
        >
          {message.text}
        </div>
      )}

      <Card title="Registered employees" className="mb-6">
        <div className="mb-4 flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => setShowAddForm(true)}
            disabled={submitting}
            className="px-4 py-2 bg-blue-600 text-white text-sm font-medium rounded-md hover:bg-blue-700 disabled:opacity-50"
          >
            Add new employee
          </button>
          <Link
            to="/admin/gamification"
            className="px-4 py-2 border border-gray-300 dark:border-slate-600 text-sm font-medium rounded-md hover:bg-gray-50 dark:hover:bg-slate-700 text-gray-700 dark:text-slate-200"
          >
            View leaderboard
          </Link>
        </div>

        {showAddForm && (
          <form
            onSubmit={handleAddEmployee}
            className="mb-6 p-4 border border-gray-200 dark:border-slate-600 rounded-lg bg-gray-50 dark:bg-slate-700/40"
          >
            <h3 className="text-sm font-semibold text-gray-900 dark:text-slate-100 mb-3">New employee</h3>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div>
                <label className="block text-xs font-medium text-gray-600 dark:text-slate-400 mb-1">Email *</label>
                <input
                  type="email"
                  value={addEmail}
                  onChange={(e) => setAddEmail(e.target.value)}
                  required
                  className="block w-full px-3 py-2 border border-gray-300 dark:border-slate-600 rounded-md text-sm bg-white dark:bg-slate-700 text-gray-900 dark:text-slate-100"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-gray-600 dark:text-slate-400 mb-1">Full name</label>
                <input
                  type="text"
                  value={addFullName}
                  onChange={(e) => setAddFullName(e.target.value)}
                  className="block w-full px-3 py-2 border border-gray-300 dark:border-slate-600 rounded-md text-sm bg-white dark:bg-slate-700 text-gray-900 dark:text-slate-100"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-gray-600 dark:text-slate-400 mb-1">Password *</label>
                <input
                  type="password"
                  value={addPassword}
                  onChange={(e) => setAddPassword(e.target.value)}
                  required
                  minLength={6}
                  className="block w-full px-3 py-2 border border-gray-300 dark:border-slate-600 rounded-md text-sm bg-white dark:bg-slate-700 text-gray-900 dark:text-slate-100"
                />
              </div>
            </div>
            <div className="mt-3 flex gap-2">
              <button
                type="submit"
                disabled={submitting}
                className="px-3 py-1.5 bg-blue-600 text-white text-sm rounded-md hover:bg-blue-700 dark:bg-blue-500 dark:hover:bg-blue-600 disabled:opacity-50"
              >
                {submitting ? 'Adding…' : 'Add employee'}
              </button>
              <button
                type="button"
                onClick={() => setShowAddForm(false)}
                className="px-3 py-1.5 border border-gray-300 dark:border-slate-600 text-sm rounded-md hover:bg-gray-100 dark:hover:bg-slate-600 text-gray-700 dark:text-slate-200"
              >
                Cancel
              </button>
            </div>
          </form>
        )}

        {error && <p className="text-sm text-red-600 dark:text-red-400 mb-4">{error}</p>}

        {!Array.isArray(employees) || employees.length === 0 ? (
          <p className="text-sm text-gray-500 dark:text-slate-400">No employees yet. Add one above.</p>
        ) : (
          <Table headers={['Name', 'Email', 'Points', 'Registered', 'Status', 'Actions']}>
            {employees.map((emp, index) => (
              <tr key={String(emp?.id ?? emp?.email ?? index)} className="hover:bg-gray-50 dark:hover:bg-slate-700/50">
                <td className="px-6 py-4 whitespace-nowrap text-sm font-medium text-gray-900 dark:text-slate-100">
                  {emp?.full_name || '—'}
                </td>
                <td className="px-6 py-4 whitespace-nowrap text-sm text-gray-600 dark:text-slate-300">{emp?.email ?? '—'}</td>
                <td className="px-6 py-4 whitespace-nowrap text-sm text-gray-600 dark:text-slate-300">
                  <Link
                    to="/admin/gamification"
                    className="text-blue-600 dark:text-blue-400 hover:text-blue-800 dark:hover:text-blue-300 font-medium"
                    title="View leaderboard"
                  >
                    {emp?.total_points ?? 0}
                  </Link>
                </td>
                <td className="px-6 py-4 whitespace-nowrap text-sm text-gray-500 dark:text-slate-400">{formatDate(emp?.created_at ?? '')}</td>
                <td className="px-6 py-4 whitespace-nowrap">
                  <span className={`px-2 py-0.5 text-xs rounded-full ${emp?.is_active ? 'bg-green-100 dark:bg-green-900/50 text-green-800 dark:text-green-200' : 'bg-gray-100 dark:bg-slate-600 text-gray-600 dark:text-slate-300'}`}>
                    {emp?.is_active ? 'Active' : 'Inactive'}
                  </span>
                </td>
                <td className="px-6 py-4 whitespace-nowrap text-sm">
                  <button
                    type="button"
                    onClick={() => emp && setPasswordEmployeeId(emp.id)}
                    className="text-blue-600 dark:text-blue-400 hover:text-blue-800 dark:hover:text-blue-300 mr-3"
                  >
                    Change password
                  </button>
                  <button
                    type="button"
                    onClick={() => emp && handleRemove(emp)}
                    disabled={submitting}
                    className="text-red-600 dark:text-red-400 hover:text-red-800 dark:hover:text-red-300 disabled:opacity-50"
                  >
                    Remove
                  </button>
                </td>
              </tr>
            ))}
          </Table>
        )}
      </Card>

      {passwordEmployeeId !== null && (
        <div
          className="fixed inset-0 bg-black/50 flex items-center justify-center z-50 p-4"
          onClick={() => setPasswordEmployeeId(null)}
          role="dialog"
          aria-modal="true"
          aria-label="Change password"
        >
          <div
            className="bg-white dark:bg-slate-800 rounded-lg shadow-xl max-w-sm w-full p-6 border border-slate-200 dark:border-slate-700"
            onClick={(e) => e.stopPropagation()}
          >
            <h3 className="text-lg font-semibold text-gray-900 dark:text-slate-100 mb-3">Change password</h3>
            <form onSubmit={handleSetPassword}>
              <label className="block text-sm font-medium text-gray-600 dark:text-slate-400 mb-1">New password</label>
              <input
                type="password"
                value={newPassword}
                onChange={(e) => setNewPassword(e.target.value)}
                required
                minLength={6}
                className="block w-full px-3 py-2 border border-gray-300 dark:border-slate-600 rounded-md text-sm mb-4 bg-white dark:bg-slate-700 text-gray-900 dark:text-slate-100"
              />
              <div className="flex gap-2">
                <button
                  type="submit"
                  disabled={submitting}
                  className="px-3 py-1.5 bg-blue-600 dark:bg-blue-500 text-white text-sm rounded-md hover:bg-blue-700 dark:hover:bg-blue-600 disabled:opacity-50"
                >
                  {submitting ? 'Updating…' : 'Update password'}
                </button>
                <button
                  type="button"
                  onClick={() => { setPasswordEmployeeId(null); setNewPassword('') }}
                  className="px-3 py-1.5 border border-gray-300 dark:border-slate-600 text-sm rounded-md hover:bg-gray-100 dark:hover:bg-slate-600 text-gray-700 dark:text-slate-200"
                >
                  Cancel
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  )
}

export default AdminEmployees
