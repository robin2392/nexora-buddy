import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { AuthProvider, useAuth } from './hooks/useAuth'
import AppLayout from './layouts/AppLayout'
import ChatPage from './pages/ChatPage'
import EmployeeHomePage from './pages/EmployeeHomePage'
import HrPortalPage from './pages/HrPortalPage'
import ItPortalPage from './pages/ItPortalPage'
import LoginPage from './pages/LoginPage'
import { homePath, type Role } from './types'

function RequireAuth({ children }: { children: React.ReactNode }) {
  const { user, loading } = useAuth()
  if (loading) return <p className="p-8 text-center text-sm text-muted">Loading…</p>
  if (!user) return <Navigate to="/login" replace />
  return <>{children}</>
}

/** Navigation convenience only: the backend still enforces who may call each portal's API. Used inside RequireAuth. */
function RequireRole({ role, children }: { role: Role; children: React.ReactNode }) {
  const { user } = useAuth()
  if (user?.role !== role) return <Navigate to={homePath(user?.role)} replace />
  return <>{children}</>
}

/** Sends the signed-in user to their own landing page. Used inside RequireAuth. */
function GoHome() {
  const { user } = useAuth()
  return <Navigate to={homePath(user?.role)} replace />
}

export default function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route
            element={
              <RequireAuth>
                <AppLayout />
              </RequireAuth>
            }
          >
            <Route path="/chat" element={<ChatPage />} />
            <Route path="/employee/home" element={<RequireRole role="EMPLOYEE"><EmployeeHomePage /></RequireRole>} />
            <Route path="/hr" element={<RequireRole role="HR"><HrPortalPage /></RequireRole>} />
            <Route path="/it" element={<RequireRole role="IT"><ItPortalPage /></RequireRole>} />
          </Route>
          <Route path="*" element={<RequireAuth><GoHome /></RequireAuth>} />
        </Routes>
      </BrowserRouter>
    </AuthProvider>
  )
}
