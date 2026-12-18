import { Routes, Route } from 'react-router-dom'
import { Suspense, lazy } from 'react'
import MainLayout from './layouts/MainLayout'
import Home from './pages/Home'
import ChatPage from './pages/ChatPage'
import Dashboard from './pages/Dashboard'
import JobDetail from './pages/JobDetail'
import Library from './pages/Library'
import Settings from './pages/Settings'
import UseTemplatePage from './pages/UseTemplatePage'
import HtmlTemplateEditor from './pages/HtmlTemplateEditor'
import Login from './pages/Login'
import Signup from './pages/Signup'
import Profile from './pages/Profile'
import TemplatePreview from './pages/TemplatePreview'
import WorkflowSetup from './pages/WorkflowSetup'
import RequireAuth from './auth/RequireAuth'

// Finance Reconciliation feature pages (lazy loaded)
const FinanceWorkspace = lazy(() => import('./features/finance-reconciliation/pages/FinanceWorkspace'))
const ReconcilePage = lazy(() => import('./features/finance-reconciliation/pages/ReconcilePage'))
const ReconcileWorkspacePage = lazy(() => import('./features/finance-reconciliation/pages/ReconcileWorkspacePage'))
const ReconcileFlowLayout = lazy(() => import('./features/finance-reconciliation/pages/ReconcileFlowLayout'))
const CloudStoragePage = lazy(() => import('./features/finance-reconciliation/pages/CloudStoragePage'))
const OAuthCallbackPage = lazy(() => import('./features/finance-reconciliation/pages/OAuthCallbackPage'))
const ReconciliationDashboardPage = lazy(() => import('./features/finance-reconciliation/pages/ReconciliationDashboardPage'))

// Placeholder pages for quick navigation items
const CalendarPage = () => (
  <div className="min-h-screen bg-[#F5F5F7] p-8">
    <div className="max-w-5xl mx-auto">
      <h1 className="text-3xl font-bold text-gray-900 mb-2">Calendar</h1>
      <p className="text-gray-500">Coming soon...</p>
    </div>
  </div>
)

const InboxPage = () => (
  <div className="min-h-screen bg-[#F5F5F7] p-8">
    <div className="max-w-5xl mx-auto">
      <h1 className="text-3xl font-bold text-gray-900 mb-2">Approvals</h1>
      <p className="text-gray-500">Coming soon...</p>
    </div>
  </div>
)

const SearchPage = () => (
  <div className="min-h-screen bg-[#F5F5F7] p-8">
    <div className="max-w-5xl mx-auto">
      <h1 className="text-3xl font-bold text-gray-900 mb-2">Search</h1>
      <p className="text-gray-500">Coming soon...</p>
    </div>
  </div>
)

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
      <Route
        path="/templates/:templateId/edit-layout"
        element={
          <RequireAuth>
            <HtmlTemplateEditor />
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
        <Route path="/chat" element={<ChatPage />} />
        <Route path="/dashboard" element={<Dashboard />} />
        <Route path="/dashboard/jobs/:jobId" element={<JobDetail />} />
        <Route path="/workflow-setup" element={<WorkflowSetup />} />
        <Route path="/library" element={<Library />} />
        <Route path="/preview" element={<TemplatePreview />} />
        <Route path="/settings" element={<Settings />} />
        <Route path="/profile" element={<Profile />} />

        {/* Quick navigation placeholder routes */}
        <Route path="/calendar" element={<CalendarPage />} />
        <Route path="/inbox" element={<InboxPage />} />
        <Route path="/search" element={<SearchPage />} />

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
          element={
            <Suspense fallback={<div className="min-h-screen bg-[#F5F5F7] flex items-center justify-center"><div className="text-center"><div className="inline-block animate-spin rounded-full h-12 w-12 border-b-2 border-purple-600 mb-4"></div><p className="text-gray-600">Loading...</p></div></div>}>
              <ReconcileFlowLayout />
            </Suspense>
          }
        >
          <Route
            path="/finance/reconcile/upload"
            element={
              <Suspense fallback={<div className="min-h-screen bg-[#F5F5F7] flex items-center justify-center"><div className="text-center"><div className="inline-block animate-spin rounded-full h-12 w-12 border-b-2 border-purple-600 mb-4"></div><p className="text-gray-600">Loading...</p></div></div>}>
                <ReconcilePage />
              </Suspense>
            }
          />
          <Route
            path="/finance/reconcile/workspace"
            element={
              <Suspense fallback={<div className="min-h-screen bg-[#F5F5F7] flex items-center justify-center"><div className="text-center"><div className="inline-block animate-spin rounded-full h-12 w-12 border-b-2 border-purple-600 mb-4"></div><p className="text-gray-600">Loading...</p></div></div>}>
                <ReconcileWorkspacePage />
              </Suspense>
            }
          />
        </Route>
        <Route
          path="/finance/oauth/callback"
          element={
            <Suspense fallback={<div className="min-h-screen bg-[#F5F5F7] flex items-center justify-center"><div className="text-center"><div className="inline-block animate-spin rounded-full h-12 w-12 border-b-2 border-purple-600 mb-4"></div><p className="text-gray-600">Connecting...</p></div></div>}>
              <OAuthCallbackPage />
            </Suspense>
          }
        />
        <Route
          path="/finance/reconciliationDashboard"
          element={
            <Suspense fallback={<div className="min-h-screen bg-[#F5F5F7] flex items-center justify-center"><div className="text-center"><div className="inline-block animate-spin rounded-full h-12 w-12 border-b-2 border-purple-600 mb-4"></div><p className="text-gray-600">Loading...</p></div></div>}>
              <ReconciliationDashboardPage />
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
