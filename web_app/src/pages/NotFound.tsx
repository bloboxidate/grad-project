import { Link } from 'react-router-dom'
import { getAuthToken } from '../api'

// Unknown route: link back to the right home based on auth role.
const NotFound = () => {
  const token = getAuthToken()
  const role = localStorage.getItem('userRole')
  const home =
    token && role === 'admin'
      ? '/admin/dashboard'
      : token && role === 'employee'
      ? '/employee/dashboard'
      : '/login'

  return (
    <div className="min-h-screen flex items-center justify-center app-main-bg px-4">
      <div className="text-center max-w-md">
        <p className="text-sm font-semibold uppercase tracking-wider text-blue-600 dark:text-blue-400">
          Error 404
        </p>
        <h1 className="mt-2 text-4xl font-bold text-slate-900 dark:text-slate-100">
          Page not found
        </h1>
        <p className="mt-4 text-slate-600 dark:text-slate-400">
          The page you requested doesn't exist or was moved.
        </p>
        <Link
          to={home}
          className="mt-6 inline-flex items-center rounded-md bg-blue-600 dark:bg-blue-500 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700 dark:hover:bg-blue-600"
        >
          Go back home
        </Link>
      </div>
    </div>
  )
}

export default NotFound
