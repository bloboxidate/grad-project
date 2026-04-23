import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { apiJson, setAuthToken } from '../api'
import ThemeSwitcher from '../components/ThemeSwitcher'
import { useThemePreference } from '../useThemePreference'
import polisyncLogo from '../assets/polisync-logo.svg'

type Step = 'credentials' | 'otp'

// Email/password login; admins continue to OTP step via `/api/auth/login-json`.
const Login = () => {
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [otp, setOtp] = useState('')
  const [step, setStep] = useState<Step>('credentials')
  const [sessionId, setSessionId] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [isLoading, setIsLoading] = useState(false)
  const navigate = useNavigate()
  const { preference, setPreference } = useThemePreference()

  // POST credentials; employees get JWT, admins get OTP session id.
  const handleCredentialsSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setError(null)
    setIsLoading(true)

    try {
      const response = await fetch('/api/auth/login-json', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ email, password }),
      })
      const data = await response.json()

      if (!response.ok) {
        throw new Error(data.detail || 'Login failed')
      }

      if (data.requires_otp && data.session_id) {
        setSessionId(data.session_id)
        setStep('otp')
        setOtp('')
        return
      }

      if (data.access_token) {
        setAuthToken(data.access_token)
        const me = await apiJson<{ role: 'admin' | 'employee' }>('/auth/me', { method: 'GET' })
        localStorage.setItem('userRole', me.role)
        navigate(me.role === 'admin' ? '/admin/dashboard' : '/employee/dashboard')
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Login failed. Please check your credentials.')
    } finally {
      setIsLoading(false)
    }
  }

  // Verify admin OTP and store JWT + role.
  const handleOtpSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!sessionId) return
    setError(null)
    setIsLoading(true)

    try {
      const tokenResponse = await apiJson<{ access_token: string }>('/auth/verify-admin-otp', {
        method: 'POST',
        body: JSON.stringify({ session_id: sessionId, otp: otp.trim() }),
      })
      setAuthToken(tokenResponse.access_token)
      const me = await apiJson<{ role: 'admin' | 'employee' }>('/auth/me', { method: 'GET' })
      localStorage.setItem('userRole', me.role)
      navigate('/admin/dashboard')
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Invalid OTP. Check the backend terminal.')
    } finally {
      setIsLoading(false)
    }
  }

  // Abandon OTP flow and show credential form again.
  const handleBackToCredentials = () => {
    setStep('credentials')
    setSessionId(null)
    setOtp('')
    setError(null)
  }

  return (
    <div className="min-h-screen flex flex-col justify-center py-12 sm:px-6 lg:px-8 app-main-bg">
      <div className="sm:mx-auto sm:w-full sm:max-w-md px-4 sm:px-0">
        <div className="flex items-center justify-center gap-3 mb-2">
          <img
            src={polisyncLogo}
            alt="PoliSync"
            className="w-10 h-10 rounded-xl shadow-lg"
            draggable={false}
          />
          <h2 className="text-3xl font-bold text-slate-800 dark:text-slate-100 tracking-tight">PoliSync</h2>
        </div>
        <p className="text-center text-sm text-slate-500 dark:text-slate-400">
          {step === 'otp' ? 'Administrator: enter OTP' : 'Sign in to your account'}
        </p>

        <div className="mt-6">
          <ThemeSwitcher variant="prominent" value={preference} onChange={setPreference} />
        </div>
      </div>

      <div className="mt-6 sm:mx-auto sm:w-full sm:max-w-md px-4 sm:px-0">
        <div className="bg-white/95 dark:bg-slate-800/95 backdrop-blur py-8 px-4 shadow-xl shadow-slate-200/50 dark:shadow-slate-900/50 border border-slate-200/80 dark:border-slate-700/80 rounded-xl sm:px-10 overflow-hidden">
          <div className="h-1 w-full bg-gradient-to-r from-blue-500 via-blue-400 to-transparent dark:from-blue-500 dark:via-blue-400 dark:to-transparent -mt-8 -mx-4 sm:-mx-10 mb-6" />
          {step === 'credentials' ? (
            <form className="space-y-6" onSubmit={handleCredentialsSubmit}>
              <div>
                <label htmlFor="email" className="block text-sm font-medium text-gray-700 dark:text-slate-300 mb-2">
                  Email
                </label>
                <input
                  id="email"
                  name="email"
                  type="email"
                  autoComplete="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  className="appearance-none block w-full px-3 py-2 border border-gray-300 dark:border-slate-600 rounded-md shadow-sm placeholder-gray-400 dark:placeholder-slate-500 bg-white dark:bg-slate-700 text-slate-900 dark:text-slate-100 focus:outline-none focus:ring-blue-500 focus:border-blue-500 sm:text-sm"
                  placeholder="you@example.com"
                />
              </div>

              <div>
                <label htmlFor="password" className="block text-sm font-medium text-gray-700 dark:text-slate-300 mb-2">
                  Password
                </label>
                <input
                  id="password"
                  name="password"
                  type="password"
                  autoComplete="current-password"
                  required
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className="appearance-none block w-full px-3 py-2 border border-gray-300 dark:border-slate-600 rounded-md shadow-sm placeholder-gray-400 dark:placeholder-slate-500 bg-white dark:bg-slate-700 text-slate-900 dark:text-slate-100 focus:outline-none focus:ring-blue-500 focus:border-blue-500 sm:text-sm"
                  placeholder="••••••••"
                />
              </div>

              {error && <p className="text-sm text-red-600 dark:text-red-400">{error}</p>}

              <div>
                <button
                  type="submit"
                  disabled={isLoading}
                  className="w-full flex justify-center py-2 px-4 border border-transparent rounded-md shadow-sm text-sm font-medium text-white bg-blue-600 hover:bg-blue-700 dark:bg-blue-500 dark:hover:bg-blue-600 focus:outline-none focus:ring-2 focus:ring-offset-2 focus:ring-blue-500 dark:focus:ring-offset-slate-800"
                >
                  {isLoading ? 'Signing in...' : 'Sign in'}
                </button>
              </div>
            </form>
          ) : (
            <form className="space-y-6" onSubmit={handleOtpSubmit}>
              <p className="text-sm text-gray-600 dark:text-slate-400">
                A 6-digit code was printed in the{' '}
                <strong className="dark:text-slate-200">terminal where the backend is running</strong>. Enter it below.
              </p>
              <div>
                <label htmlFor="otp" className="block text-sm font-medium text-gray-700 dark:text-slate-300 mb-2">
                  OTP
                </label>
                <input
                  id="otp"
                  name="otp"
                  type="text"
                  inputMode="numeric"
                  autoComplete="one-time-code"
                  required
                  maxLength={6}
                  value={otp}
                  onChange={(e) => setOtp(e.target.value.replace(/\D/g, ''))}
                  className="appearance-none block w-full px-3 py-2 border border-gray-300 dark:border-slate-600 rounded-md shadow-sm placeholder-gray-400 dark:placeholder-slate-500 bg-white dark:bg-slate-700 text-slate-900 dark:text-slate-100 focus:outline-none focus:ring-blue-500 focus:border-blue-500 sm:text-sm"
                  placeholder="123456"
                />
              </div>

              {error && <p className="text-sm text-red-600 dark:text-red-400">{error}</p>}

              <div className="flex gap-3">
                <button
                  type="button"
                  onClick={handleBackToCredentials}
                  className="flex-1 py-2 px-4 border border-gray-300 dark:border-slate-600 rounded-md shadow-sm text-sm font-medium text-gray-700 dark:text-slate-300 bg-white dark:bg-slate-700 hover:bg-gray-50 dark:hover:bg-slate-600"
                >
                  Back
                </button>
                <button
                  type="submit"
                  disabled={isLoading || otp.length !== 6}
                  className="flex-1 flex justify-center py-2 px-4 border border-transparent rounded-md shadow-sm text-sm font-medium text-white bg-blue-600 hover:bg-blue-700 dark:bg-blue-500 dark:hover:bg-blue-600 focus:outline-none focus:ring-2 focus:ring-offset-2 focus:ring-blue-500 dark:focus:ring-offset-slate-800 disabled:opacity-50"
                >
                  {isLoading ? 'Verifying...' : 'Verify OTP'}
                </button>
              </div>
            </form>
          )}
        </div>
      </div>
    </div>
  )
}

export default Login
