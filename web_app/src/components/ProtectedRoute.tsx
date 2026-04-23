import { Navigate, useLocation } from 'react-router-dom'
import type { ReactNode } from 'react'
import { getAuthToken } from '../api'

type Role = 'admin' | 'employee'

interface ProtectedRouteProps {
  /** Required role for this route. Omit to allow any authenticated user. */
  role?: Role
  children: ReactNode
}

// Require JWT + role: send strangers to /login; block cross-role URL entry.
const ProtectedRoute = ({ role, children }: ProtectedRouteProps) => {
  const location = useLocation()
  const token = getAuthToken()
  const storedRole = localStorage.getItem('userRole') as Role | null

  if (!token || (storedRole !== 'admin' && storedRole !== 'employee')) {
    return <Navigate to="/login" replace state={{ from: location.pathname }} />
  }

  if (role && storedRole !== role) {
    const home = storedRole === 'admin' ? '/admin/dashboard' : '/employee/dashboard'
    return <Navigate to={home} replace />
  }

  return <>{children}</>
}

export default ProtectedRoute
