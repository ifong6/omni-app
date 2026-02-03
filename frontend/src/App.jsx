import { Routes, Route } from 'react-router-dom'
import { Suspense, lazy } from 'react'
import MainLayout from './layouts/MainLayout'
import Home from './pages/Home'
import Dashboard from './pages/Dashboard'
import Chat from './pages/Chat'
import Template from './pages/Template'
import Settings from './pages/Settings'
import UseTemplatePage from './pages/UseTemplatePage'
import Login from './pages/Login'
import Signup from './pages/Signup'
import Profile from './pages/Profile'
import RequireAuth from './auth/RequireAuth'

// Lazy load SavedDocumentsPage to prevent import errors from crashing the app
const SavedDocumentsPage = lazy(() => import('./pages/SavedDocumentsPage'))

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
        <Route path="/template" element={<Template/>} />
        <Route 
          path="/saved-documents" 
          element={
            <Suspense fallback={<div className="min-h-screen bg-[#F5F5F7] flex items-center justify-center"><div className="text-center"><div className="inline-block animate-spin rounded-full h-12 w-12 border-b-2 border-purple-600 mb-4"></div><p className="text-gray-600">Loading...</p></div></div>}>
              <SavedDocumentsPage />
            </Suspense>
          } 
        />
        <Route path="/settings" element={<Settings />} />
        <Route path="/profile" element={<Profile />} />
      </Route>
    </Routes>
  )
}

export default App
