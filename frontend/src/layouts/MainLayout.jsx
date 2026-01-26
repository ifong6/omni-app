import { useState } from 'react'
import { Outlet } from 'react-router-dom'
import Sidebar from '../components/Sidebar/Sidebar'

const MainLayout = () => {
  const [isSidebarExpanded, setIsSidebarExpanded] = useState(false)

  return (
    <div className="flex min-h-screen bg-[#F5F5F7]">
      {/* Sidebar */}
      <Sidebar
        isExpanded={isSidebarExpanded}
        setIsExpanded={setIsSidebarExpanded}
      />

      {/* Main Content Area - adjusts margin based on sidebar state */}
      <div
        className={`flex-1 transition-all duration-350 ease-apple ${
          isSidebarExpanded ? 'ml-64' : 'ml-16'
        }`}
      >
        <Outlet />
      </div>
    </div>
  )
}

export default MainLayout
