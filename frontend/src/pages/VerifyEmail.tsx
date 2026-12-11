import { useEffect, useRef, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { authApi } from '@/api/auth'
import AuthShell from '@/components/auth/AuthShell'

type State = 'verifying' | 'done' | 'error'

export default function VerifyEmail() {
  const [params] = useSearchParams()
  const token = params.get('token') || ''
  const [state, setState] = useState<State>('verifying')
  const [message, setMessage] = useState('')
  // React 18 StrictMode mounts effects twice in dev — guard so we verify once.
  const ran = useRef(false)

  useEffect(() => {
    if (ran.current) return
    ran.current = true
    if (!token) {
      setState('error')
      setMessage('This verification link is missing its token.')
      return
    }
    authApi.verifyEmail(token)
      .then((r) => {
        setState('done')
        setMessage(r.message)
      })
      .catch((err) => {
        setState('error')
        setMessage(err instanceof Error ? err.message : 'Verification failed.')
      })
  }, [token])

  return (
    <AuthShell eyebrow="Account" title="Verify your email">
      {state === 'verifying' && <p className="sub">Verifying your email…</p>}
      {state === 'done' && <div className="ok">{message}</div>}
      {state === 'error' && <div className="err">{message}</div>}

      {state !== 'verifying' && (
        <p className="alt">
          <Link to="/login">Go to sign in</Link>
        </p>
      )}
    </AuthShell>
  )
}
