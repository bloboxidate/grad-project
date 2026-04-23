import { BrowserRouter as Router, Routes, Route, Navigate } from 'react-router-dom'
import Login from './pages/Login'
import AdminDashboard from './pages/AdminDashboard'
import AdminEmployees from './pages/AdminEmployees'
import EmployeeDashboard from './pages/EmployeeDashboard'
import PolicyGapAnalyzer from './pages/PolicyGapAnalyzer'
import EgyptianLegalAnalyzer from './pages/EgyptianLegalAnalyzer'
import PolicyChatbot from './pages/PolicyChatbot'
import AdminChatbot from './pages/AdminChatbot'
import Gamification from './pages/Gamification'
import EmployeeGamification from './pages/EmployeeGamification'
import Reports from './pages/Reports'
import PolicyDocuments from './pages/PolicyDocuments'
import NotFound from './pages/NotFound'
import Layout from './components/Layout'
import ProtectedRoute from './components/ProtectedRoute'

// Root route table: admin vs employee layouts, login redirect, and 404.
function App() {
  return (
    <Router future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
      <Routes>
        <Route path="/login" element={<Login />} />

        <Route
          path="/admin"
          element={
            <ProtectedRoute role="admin">
              <Layout />
            </ProtectedRoute>
          }
        >
          <Route index element={<Navigate to="/admin/dashboard" replace />} />
          <Route path="dashboard" element={<AdminDashboard />} />
          <Route path="employees" element={<AdminEmployees />} />
          <Route path="policy-gap" element={<PolicyGapAnalyzer />} />
          <Route path="egyptian-legal" element={<EgyptianLegalAnalyzer />} />
          <Route path="chatbot" element={<AdminChatbot />} />
          <Route path="gamification" element={<Gamification />} />
          <Route path="reports" element={<Reports />} />
        </Route>

        <Route
          path="/employee"
          element={
            <ProtectedRoute role="employee">
              <Layout />
            </ProtectedRoute>
          }
        >
          <Route index element={<Navigate to="/employee/dashboard" replace />} />
          <Route path="dashboard" element={<EmployeeDashboard />} />
          <Route path="policy-documents" element={<PolicyDocuments />} />
          <Route path="chatbot" element={<PolicyChatbot />} />
          <Route path="gamification" element={<EmployeeGamification />} />
        </Route>

        <Route path="/" element={<Navigate to="/login" replace />} />
        <Route path="*" element={<NotFound />} />
      </Routes>
    </Router>
  )
}

export default App
