import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import Layout from '@/components/layout/Layout'
import RequireAuth from '@/components/RequireAuth'
import RequireLicense from '@/components/RequireLicense'
import License from '@/pages/License'
import Login from '@/pages/Login'
import Signup from '@/pages/Signup'
import VerifyEmail from '@/pages/VerifyEmail'
import ForgotPassword from '@/pages/ForgotPassword'
import ResetPassword from '@/pages/ResetPassword'
import ScenarioManager from '@/pages/ScenarioManager'
import RunDashboard from '@/pages/RunDashboard'
import Canvas from '@/pages/Canvas'
import Insights from '@/pages/Insights'

const queryClient = new QueryClient({
  defaultOptions: {
    queries: { retry: 1, staleTime: 10_000 },
  },
})

export default function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <BrowserRouter future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
        <Routes>
          <Route path="license" element={<License />} />
          <Route element={<RequireLicense />}>
            <Route path="login" element={<Login />} />
            <Route path="signup" element={<Signup />} />
            <Route path="verify-email" element={<VerifyEmail />} />
            <Route path="forgot-password" element={<ForgotPassword />} />
            <Route path="reset-password" element={<ResetPassword />} />
            <Route
              element={
                <RequireAuth>
                  <Layout />
                </RequireAuth>
              }
            >
              <Route index element={<ScenarioManager />} />
              <Route path="run" element={<RunDashboard />} />
              <Route path="canvas" element={<Canvas />} />
              <Route path="interfaces" element={<Insights />} />
              <Route path="insights" element={<Navigate to="/interfaces" replace />} />
            </Route>
          </Route>
        </Routes>
      </BrowserRouter>
    </QueryClientProvider>
  )
}
