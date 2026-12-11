import { useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { authApi } from '@/api/auth'
import AuthShell from '@/components/auth/AuthShell'

const MIN_PASSWORD = 8

export default function Signup() {
  const [username, setUsername] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)
  const [show, setShow] = useState(false)
  // Set once the account is created — signup no longer logs in; the user must
  // verify their email first, so we show a "check your inbox" confirmation.
  const [sent, setSent] = useState<string | null>(null)
  const [resending, setResending] = useState(false)
  const [resent, setResent] = useState<string | null>(null)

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
      const r = await authApi.signup(email.trim(), password, username.trim() || undefined)
      setSent(r.message)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Signup failed')
    } finally {
      setLoading(false)
    }
  }

  async function handleResend() {
    setResending(true)
    setResent(null)
    try {
      const r = await authApi.resendVerification(email.trim() || username)
      setResent(r.message)
    } catch (err) {
      setResent(err instanceof Error ? err.message : 'Could not resend.')
    } finally {
      setResending(false)
    }
  }

  // Email is required; username is optional now.
  const ready = email && password && confirmPassword

  if (sent) {
    return (
      <AuthShell eyebrow="Almost there" title="Check your inbox" sub={`We sent a verification link to ${email.trim()}.`}>
        <div className="ok">{sent}</div>
        <p className="sub">Click the link in that email to activate your account, then sign in.</p>
        {resent && <div className="note" style={{ marginTop: 16 }}>{resent}</div>}
        <button type="button" className="ghost" disabled={resending} onClick={handleResend}>
          {resending ? 'Resending…' : 'Resend verification email'}
        </button>
        <p className="alt">
          <Link to="/login">Go to sign in</Link>
        </p>
      </AuthShell>
    )
  }

  return (
    <AuthShell eyebrow="Get started" title="Create your account" sub="Build and run your first line in minutes.">
      <form onSubmit={handleSubmit}>
        <div className="field">
          <label htmlFor="email">Email</label>
          <input id="email" type="email" autoFocus value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="email" placeholder="you@company.com" />
        </div>
        <div className="field">
          <label htmlFor="username">Username <span style={{ fontWeight: 400, color: 'var(--mute)' }}>(optional)</span></label>
          <input id="username" value={username} onChange={(e) => setUsername(e.target.value)} autoComplete="username" placeholder="Shown in the app (defaults to your email name)" />
        </div>
        <div className="field">
          <label htmlFor="password">Password</label>
          <input id="password" type={show ? 'text' : 'password'} value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="new-password" placeholder={`At least ${MIN_PASSWORD} characters`} />
          <button type="button" className="show" onClick={() => setShow((v) => !v)}>{show ? 'Hide' : 'Show'}</button>
        </div>
        <div className="field">
          <label htmlFor="confirmPassword">Confirm password</label>
          <input id="confirmPassword" type={show ? 'text' : 'password'} value={confirmPassword} onChange={(e) => setConfirmPassword(e.target.value)} autoComplete="new-password" placeholder="Repeat your password" />
        </div>

        {error && <div className="err">{error}</div>}

        <button type="submit" disabled={loading || !ready} className="go">
          {loading ? 'Creating account…' : 'Create account'} <span aria-hidden="true">→</span>
        </button>

        <p className="alt">
          Already have an account? <Link to="/login">Sign in</Link>
        </p>
      </form>
    </AuthShell>
  )
}
