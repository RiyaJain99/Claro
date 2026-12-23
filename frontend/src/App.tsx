import { useEffect, useState } from 'react'
import Landing from './pages/Landing'
import Dashboard from './pages/Dashboard'
import { api, type AuthStatus } from './api/client'

const SIGN_IN_MESSAGES: Record<string, string> = {
  denied: "Google didn't let you in. While Claro is in testing, only invited Gmail addresses can sign in. You can try the demo instead.",
  expired: 'Sign-in took too long. Please try again.',
  failed: 'Google sign-in failed. Please try again.',
  google_not_configured: "Google sign-in isn't set up on this server yet. You can try the demo.",
  google_reauth: 'Your Google sign-in expired. Please sign in again.',
}

export default function App() {
  const [status, setStatus] = useState<AuthStatus | null>(null)
  // A message from Google's redirect back (?auth=error&reason=...), if any.
  const [message, setMessage] = useState(() => {
    const params = new URLSearchParams(window.location.search)
    if (params.get('auth') !== 'error') return ''
    return SIGN_IN_MESSAGES[params.get('reason') || ''] || SIGN_IN_MESSAGES.failed
  })

  useEffect(() => {
    if (new URLSearchParams(window.location.search).has('auth')) {
      window.history.replaceState({}, '', window.location.pathname)   // clean the address bar
    }

    api.getAuthStatus()
      .then(setStatus)
      .catch(() => setStatus({ authenticated: false, mode: null, email: null, gmail_login: false }))

    const onSignedOut = (e: Event) => {
      const code = (e as CustomEvent).detail?.code
      setMessage(code === 'google_reauth' ? SIGN_IN_MESSAGES.google_reauth : '')
      setStatus(prev => ({ ...(prev ?? { gmail_login: false, email: null, mode: null }), authenticated: false }))
    }
    window.addEventListener('claro:signed-out', onSignedOut)
    return () => window.removeEventListener('claro:signed-out', onSignedOut)
  }, [])

  const handleLogout = async () => {
    try {
      await api.logout()
    } catch (e) {
      console.error('Logout failed:', e)
    }
    setMessage('')
    setStatus(prev => ({ ...(prev ?? { gmail_login: false, email: null, mode: null }), authenticated: false }))
  }

  if (status === null) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-background">
        <p className="font-mono text-mono-sm text-on-surface-variant">Loading…</p>
      </div>
    )
  }

  if (status.authenticated) {
    return <Dashboard onLogout={handleLogout} account={{ mode: status.mode, email: status.email }} />
  }

  return <Landing gmailLogin={status.gmail_login} message={message} />
}
