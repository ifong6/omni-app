import { useState } from 'react'
import { Outlet, useLocation } from 'react-router-dom'
import Sidebar from '../components/Sidebar/Sidebar'
import { ReconcileChatBar } from '../features/finance-checker/components/reconcile-chat/ReconcileChatBar'

const HIDE_CHAT_ROUTES = ['/', '/chat']

const MainLayout = () => {
  const [isSidebarExpanded, setIsSidebarExpanded] = useState(false)
  const { pathname } = useLocation()
  const showChat = !HIDE_CHAT_ROUTES.includes(pathname)

  return (
    <div className="flex h-screen overflow-hidden bg-[#F5F5F7]">
      {/* Sidebar */}
      <Sidebar
        isExpanded={isSidebarExpanded}
        setIsExpanded={setIsSidebarExpanded}
      />

      {/* Main Content Area - adjusts margin based on sidebar state */}
      <div
        className={`flex-1 flex flex-col transition-all duration-350 ease-apple ${
          isSidebarExpanded ? 'ml-64' : 'ml-16'
        }`}
      >
        <div className="flex flex-1 flex-col overflow-y-auto">
          <Outlet />
        </div>
        {showChat && (
          <ReconcileChatBar />
        )}
      </div>
    </div>
  )
}

export default MainLayout
