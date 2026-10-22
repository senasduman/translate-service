import { AuthProvider } from './auth'
import { useAuth } from './auth-context'
import { AuthScreen } from './components/AuthScreen'
import { Workspace } from './components/Workspace'
import './App.css'

function AppContent() {
  const { status } = useAuth()

  if (status === 'checking') {
    return (
      <main id="main-content" className="loading-page" aria-busy="true">
        <div className="brand brand--centered">
          <span className="brand__mark" aria-hidden="true">
            TG
          </span>
          <span className="brand__name">TranslaGuard</span>
        </div>
        <p role="status">Checking your session…</p>
      </main>
    )
  }

  if (status === 'anonymous') {
    return <AuthScreen />
  }

  return <Workspace />
}

function App() {
  return (
    <AuthProvider>
      <AppContent />
    </AuthProvider>
  )
}

export default App
