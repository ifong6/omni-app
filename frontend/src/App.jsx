import { Routes, Route } from 'react-router-dom'
import MainLayout from './layouts/MainLayout'
import Home from './pages/Home'
import Dashboard from './pages/Dashboard'
import Chat from './pages/Chat'
import Library from './pages/Library'
import Settings from './pages/Settings'
import UseTemplatePage from './pages/UseTemplatePage'

function App() {
  return (
    <Routes>
      {/* Standalone pages (no sidebar/layout) */}
      <Route path="/use-template/:templateId" element={<UseTemplatePage />} />
      
      {/* Pages with main layout */}
      <Route element={<MainLayout />}>
        <Route path="/" element={<Home />} />
        <Route path="/dashboard" element={<Dashboard />} />
        <Route path="/chat" element={<Chat />} />
        <Route path="/library" element={<Library />} />
        <Route path="/settings" element={<Settings />} />
      </Route>
    </Routes>
  )
}

export default App
