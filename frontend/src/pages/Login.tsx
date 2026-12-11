import { useEffect, useState, type FormEvent } from 'react'
import { useNavigate, useLocation, Link } from 'react-router-dom'
import { authApi } from '@/api/auth'
import AuthShell from '@/components/auth/AuthShell'
import { useAppStore } from '@/store/useAppStore'

export default function Login() {
  const navigate = useNavigate()
  const location = useLocation()
  const showToast = useAppStore((s) => s.showToast)
  const [identifier, setIdentifier] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)
  const [show, setShow] = useState(false)
  // When login is refused because the email isn't verified yet, offer to resend.
  const [needsVerify, setNeedsVerify] = useState(false)
  const [resending, setResending] = useState(false)
  const [resent, setResent] = useState<string | null>(null)

  // Land on the Workspace unless the user was heading to a specific page
  const wanted = (location.state as { from?: string })?.from
  const from = wanted && wanted !== '/' ? wanted : '/canvas'

  // Tester build: sign in automatically and skip this screen. In development
  // the server answers 404, so the form below shows as usual.
  const [checkingAuto, setCheckingAuto] = useState(true)
  useEffect(() => {
    authApi.auto()
      .then(() => navigate(from, { replace: true }))
      .catch(() => setCheckingAuto(false))
  }, [])

  async function handleSubmit(e: FormEvent) {
    e.preventDefault()
    setError(null)
    setNeedsVerify(false)
    setResent(null)
    setLoading(true)
    try {
      await authApi.login(identifier, password)
      showToast('Login Successful')
      navigate(from, { replace: true })
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Login failed'
      // The backend returns 403 "Email not verified" until the link is clicked.
      if (msg === 'Email not verified') {
        setNeedsVerify(true)
        setError('Please verify your email before signing in.')
      } else {
        setError(msg)
      }
    } finally {
      setLoading(false)
    }
  }

  async function handleResend() {
    setResending(true)
    setResent(null)
    try {
      const r = await authApi.resendVerification(identifier)
      setResent(r.message)
    } catch (err) {
      setResent(err instanceof Error ? err.message : 'Could not resend.')
    } finally {
      setResending(false)
    }
  }

  if (checkingAuto) return null

  return (
    <AuthShell eyebrow="Welcome back" title="Sign in to LinkSim">
      <form onSubmit={handleSubmit}>
        <div className="field">
          <label htmlFor="identifier">Email or username</label>
          <input id="identifier" autoFocus value={identifier} onChange={(e) => setIdentifier(e.target.value)} autoComplete="username" placeholder="you@company.com" />
        </div>
        <div className="field">
          <label htmlFor="password">Password</label>
          <input id="password" type={show ? 'text' : 'password'} value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="current-password" placeholder="Enter your password" />
          <button type="button" className="show" onClick={() => setShow((v) => !v)}>{show ? 'Hide' : 'Show'}</button>
        </div>

        {error && <div className="err">{error}</div>}
        {needsVerify && (
          <>
            {resent && <div className="note">{resent}</div>}
            <button type="button" className="ghost" disabled={resending || !identifier} onClick={handleResend}>
              {resending ? 'Resending…' : 'Resend verification email'}
            </button>
          </>
        )}

        <button type="submit" disabled={loading || !identifier || !password} className="go">
          {loading ? 'Signing in…' : 'Sign in'} <span aria-hidden="true">→</span>
        </button>

        <p className="alt">
          <Link to="/forgot-password">Forgot password?</Link>
        </p>
        <p className="alt">
          Don't have an account? <Link to="/signup">Sign up</Link>
        </p>
      </form>
    </AuthShell>
  )
}
