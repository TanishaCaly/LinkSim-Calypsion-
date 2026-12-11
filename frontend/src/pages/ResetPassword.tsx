import { useState, type FormEvent } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { authApi } from '@/api/auth'
import AuthShell from '@/components/auth/AuthShell'
import { useAppStore } from '@/store/useAppStore'

const MIN_PASSWORD = 8

export default function ResetPassword() {
  const navigate = useNavigate()
  const showToast = useAppStore((s) => s.showToast)
  const [params] = useSearchParams()
  const token = params.get('token') || ''

  const [password, setPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)
  const [show, setShow] = useState(false)

  async function handleSubmit(e: FormEvent) {
    e.preventDefault()
    setError(null)
    if (password.length < MIN_PASSWORD) {
      setError(`Password must be at least ${MIN_PASSWORD} characters`)
      return
    }
    if (password !== confirmPassword) {
      setError('Passwords do not match')
      return
    }
    setLoading(true)
    try {
      await authApi.resetPassword(token, password)
      showToast('Password reset — please sign in')
      navigate('/login', { replace: true })
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Reset failed')
    } finally {
      setLoading(false)
    }
  }

  if (!token) {
    return (
      <AuthShell eyebrow="Account" title="Set a new password">
        <div className="err">This password-reset link is missing its token.</div>
        <p className="alt">
          <Link to="/forgot-password">Request a new link</Link>
        </p>
      </AuthShell>
    )
  }

  return (
    <AuthShell eyebrow="Account" title="Set a new password">
      <form onSubmit={handleSubmit}>
        <div className="field">
          <label htmlFor="password">New password</label>
          <input id="password" type={show ? 'text' : 'password'} autoFocus value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="new-password" placeholder={`At least ${MIN_PASSWORD} characters`} />
          <button type="button" className="show" onClick={() => setShow((v) => !v)}>{show ? 'Hide' : 'Show'}</button>
        </div>
        <div className="field">
          <label htmlFor="confirmPassword">Confirm password</label>
          <input id="confirmPassword" type={show ? 'text' : 'password'} value={confirmPassword} onChange={(e) => setConfirmPassword(e.target.value)} autoComplete="new-password" placeholder="Repeat your password" />
        </div>

        {error && <div className="err">{error}</div>}

        <button type="submit" disabled={loading || !password || !confirmPassword} className="go">
          {loading ? 'Saving…' : 'Reset password'} <span aria-hidden="true">→</span>
        </button>

        <p className="alt">
          <Link to="/login">Back to sign in</Link>
        </p>
      </form>
    </AuthShell>
  )
}
