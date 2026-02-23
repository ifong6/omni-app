import { Routes, Route } from 'react-router-dom'
import { Suspense, lazy } from 'react'
import MainLayout from './layouts/MainLayout'
import Home from './pages/Home'
import Dashboard from './pages/Dashboard'
import Chat from './pages/Chat'
import Library from './pages/Library'
import Settings from './pages/Settings'
import UseTemplatePage from './pages/UseTemplatePage'
import Login from './pages/Login'
import Signup from './pages/Signup'
import Profile from './pages/Profile'
import RequireAuth from './auth/RequireAuth'

// Finance Checker feature pages (lazy loaded)
const FinanceWorkspace = lazy(() => import('./features/finance-checker/pages/FinanceWorkspace'))
const ReconcilePage = lazy(() => import('./features/finance-checker/pages/ReconcilePage'))
const CloudStoragePage = lazy(() => import('./features/finance-checker/pages/CloudStoragePage'))
const OAuthCallbackPage = lazy(() => import('./features/finance-checker/pages/OAuthCallbackPage'))

function App() {
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route path="/signup" element={<Signup />} />
      <Route
        path="/use-template/:templateId"
        element={
          <RequireAuth>
            <UseTemplatePage />
          </RequireAuth>
        }
      />
      
      {/* Pages with main layout */}
      <Route
        element={
          <RequireAuth>
            <MainLayout />
          </RequireAuth>
        }
      >
        <Route path="/" element={<Home />} />
        <Route path="/dashboard" element={<Dashboard />} />
        <Route path="/chat" element={<Chat />} />
        <Route path="/library" element={<Library />} />
        <Route path="/settings" element={<Settings />} />
        <Route path="/profile" element={<Profile />} />

        {/* Finance Checker feature routes */}
        <Route
          path="/finance"
          element={
            <Suspense fallback={<div className="min-h-screen bg-[#F5F5F7] flex items-center justify-center"><div className="text-center"><div className="inline-block animate-spin rounded-full h-12 w-12 border-b-2 border-purple-600 mb-4"></div><p className="text-gray-600">Loading...</p></div></div>}>
              <FinanceWorkspace />
            </Suspense>
          }
        />
        <Route
          path="/finance/reconcile"
          element={
            <Suspense fallback={<div className="min-h-screen bg-[#F5F5F7] flex items-center justify-center"><div className="text-center"><div className="inline-block animate-spin rounded-full h-12 w-12 border-b-2 border-purple-600 mb-4"></div><p className="text-gray-600">Loading...</p></div></div>}>
              <ReconcilePage />
            </Suspense>
          }
        />
        <Route
          path="/finance/oauth/callback"
          element={
            <Suspense fallback={<div className="min-h-screen bg-[#F5F5F7] flex items-center justify-center"><div className="text-center"><div className="inline-block animate-spin rounded-full h-12 w-12 border-b-2 border-purple-600 mb-4"></div><p className="text-gray-600">Connecting...</p></div></div>}>
              <OAuthCallbackPage />
            </Suspense>
          }
        />
        <Route
          path="/finance/storage"
          element={
            <Suspense fallback={<div className="min-h-screen bg-[#F5F5F7] flex items-center justify-center"><div className="text-center"><div className="inline-block animate-spin rounded-full h-12 w-12 border-b-2 border-purple-600 mb-4"></div><p className="text-gray-600">Loading...</p></div></div>}>
              <CloudStoragePage />
            </Suspense>
          }
        />
      </Route>
    </Routes>
  )
}

export default App
