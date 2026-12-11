import { useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { authApi } from '@/api/auth'
import AuthShell from '@/components/auth/AuthShell'

export default function ForgotPassword() {
  const [email, setEmail] = useState('')
  const [sent, setSent] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)

  async function handleSubmit(e: FormEvent) {
    e.preventDefault()
    setError(null)
    setLoading(true)
    try {
      const r = await authApi.forgotPassword(email.trim())
      setSent(r.message)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Something went wrong.')
    } finally {
      setLoading(false)
    }
  }

  return (
    <AuthShell eyebrow="Account" title="Reset your password" sub="Enter your email and we'll send you a reset link.">
      {sent ? (
        <>
          <div className="ok">{sent}</div>
          <p className="alt">
            <Link to="/login">Back to sign in</Link>
          </p>
        </>
      ) : (
        <form onSubmit={handleSubmit}>
          <div className="field">
            <label htmlFor="email">Email</label>
            <input id="email" type="email" autoFocus value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="email" placeholder="you@company.com" />
          </div>

          {error && <div className="err">{error}</div>}

          <button type="submit" disabled={loading || !email} className="go">
            {loading ? 'Sending…' : 'Send reset link'} <span aria-hidden="true">→</span>
          </button>

          <p className="alt">
            Remembered it? <Link to="/login">Sign in</Link>
          </p>
        </form>
      )}
    </AuthShell>
  )
}
