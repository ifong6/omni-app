import React from 'react'
import { NavLink, useNavigate } from 'react-router-dom'
import { useAuth } from '../../auth/AuthContext'
import { useWorkspaceProgress } from '../../hooks/useWorkspaceProgress'
import {
  HiChevronLeft,
  HiChevronRight,
} from 'react-icons/hi'

const mainMenuItems = [
  { path: '/dashboard', label: 'Dashboard', iconClass: 'fas fa-chart-bar' },
  { path: '/workflow', label: 'Workflow', iconClass: 'fas fa-object-group' },
  // { path: '/chat', label: 'Chat', iconClass: 'fas fa-comments' }, // Chat page temporarily hidden
  { path: '/library', label: 'Library', iconClass: 'fas fa-book-open' },
  { path: '/finance', label: 'My Documents', iconClass: 'fas fa-folder-open' },
]

// Quick access navigation items
const quickNavItems = [
  { id: 'home', label: 'Home', iconClass: 'fas fa-home' },
  { id: 'chat', label: 'Chat', iconClass: 'fas fa-comments' },
  { id: 'inbox', label: 'Approvals', iconClass: 'fas fa-clipboard-check' },
  { id: 'search', label: 'Search', iconClass: 'fas fa-search' },
]

// Mock conversation history
const mockConversations = [
  { id: 1, title: 'Project Discussion', date: '2 hours ago' },
  { id: 2, title: 'Budget Review', date: 'Yesterday' },
  { id: 3, title: 'Client Meeting Notes', date: '2 days ago' },
  { id: 4, title: 'Template Updates', date: '1 week ago' },
]

const Sidebar = ({ isExpanded, setIsExpanded }) => {
  const navigate = useNavigate()
  const { user } = useAuth()
  const workspaceProgress = useWorkspaceProgress()
  const [selectedQuickNav, setSelectedQuickNav] = React.useState('home')

  const handleQuickNavClick = (id) => {
    setSelectedQuickNav(id)
    // Navigate based on quick nav item
    if (id === 'home') {
      navigate('/')
    } else if (id === 'inbox') {
      navigate('/inbox')
    } else if (id === 'search') {
      navigate('/search')
    }
    // chat stays on current page and shows chat view
  }

  // Mini sidebar (icon-only)
  if (!isExpanded) {
    return (
      <div className="w-16 h-screen bg-white/80 backdrop-blur-xl flex flex-col items-center fixed left-0 top-0 py-4 z-40 border-r border-gray-200/60">
        {/* Logo */}
        <div className="mb-6">
          <div className="w-10 h-10 bg-btn-brand rounded-xl flex items-center justify-center shadow-lg shadow-purple-500/20">
            <span className="text-white font-bold text-lg">O</span>
          </div>
        </div>

        {/* Expand button */}
        <button
          onClick={() => setIsExpanded(true)}
          className="w-10 h-10 flex items-center justify-center text-gray-400 hover:text-gray-700 hover:bg-gray-100 rounded-xl transition-all duration-300 ease-apple mb-4"
          title="Expand sidebar"
        >
          <HiChevronRight className="text-xl" />
        </button>

        {/* Navigation */}
        <nav className="flex-1 flex flex-col items-center gap-2">
          {mainMenuItems.map((item) => (
            <NavLink
              key={item.path}
              to={item.path}
              title={item.label}
              className={({ isActive }) =>
                `w-10 h-10 flex items-center justify-center rounded-xl transition-all duration-300 ease-apple ${
                  isActive
                    ? 'bg-[#F5F4F9] text-[#8B5CF6]'
                    : 'text-[#6E6B9E] hover:bg-[#F5F4F9]/50 hover:text-[#8B5CF6]'
                }`
              }
            >
              <i className={`${item.iconClass} text-lg`} />
            </NavLink>
          ))}
        </nav>

        {/* Bottom - User avatar */}
        <div className="flex flex-col items-center gap-2 mt-auto">
          <div className="w-8 h-8 rounded-full bg-gradient-to-br from-purple-500 to-indigo-500 flex items-center justify-center text-white text-xs font-medium">
            U
          </div>
        </div>
      </div>
    )
  }

  // Expanded sidebar
  return (
    <div className="w-72 h-screen bg-white/80 backdrop-blur-xl flex flex-col fixed left-0 top-0 z-40 border-r border-gray-200/60">
      {/* Header */}
      <div className="p-4 flex items-center justify-between">
        <div className="flex items-center gap-3">
          <div className="w-10 h-10 bg-btn-brand rounded-xl flex items-center justify-center shadow-lg shadow-purple-500/20">
            <span className="text-white font-bold text-lg">C</span>
          </div>
          <span className="text-gray-900 font-semibold text-lg tracking-tight">CHUNPAK</span>
        </div>
        <button
          onClick={() => setIsExpanded(false)}
          className="w-8 h-8 flex items-center justify-center text-gray-400 hover:text-gray-700 hover:bg-gray-100 rounded-lg transition-all duration-300 ease-apple"
          title="Collapse sidebar"
        >
          <HiChevronLeft className="text-lg" />
        </button>
      </div>

      {/* Horizontal Quick Navigation */}
      <div className="px-3 mb-4">
        <nav className="flex items-center gap-2 pb-1">
          {quickNavItems.map((item) => {
            const isActive = selectedQuickNav === item.id
            return (
              <button
                key={item.id}
                onClick={() => handleQuickNavClick(item.id)}
                className={`flex items-center gap-1.5 px-3 py-2 rounded-full text-xs font-medium transition-all duration-300 ease-apple whitespace-nowrap ${
                  isActive
                    ? 'bg-[#8B5CF6] text-white shadow-sm'
                    : 'bg-gray-100 text-gray-600 hover:bg-gray-200 hover:text-gray-900'
                }`}
              >
                <i className={`${item.iconClass} text-base`} />
                {isActive && <span>{item.label}</span>}
              </button>
            )
          })}
        </nav>
      </div>

      {/* Setup Workspace Card - Fixed component */}
      <div className="px-3 mb-4">
        <div
          onClick={() => navigate('/workflow-setup')}
          className="bg-white rounded-2xl p-4 border border-gray-200 shadow-sm cursor-pointer hover:shadow-md hover:border-gray-300 transition-all duration-200"
        >
          {/* Header */}
          <div className="mb-2.5">
            <h3 className="text-gray-900 font-semibold text-sm leading-tight">
              Set up your workflow
            </h3>
          </div>

          {/* Progress Bar with Inline Percentage */}
          <div className="flex items-center gap-2.5">
            <div className="w-14 bg-gray-200 rounded-full h-1.5">
              <div className="bg-blue-500 h-1.5 rounded-full transition-all duration-300" style={{ width: `${workspaceProgress}%` }}></div>
            </div>
            <span className="text-xs font-medium text-gray-600">{workspaceProgress}%</span>
          </div>
        </div>
      </div>

      {/* Chat-specific content */}
      {selectedQuickNav === 'chat' && (
        <div className="px-3 mb-4">
          {/* New Chat Button */}
          <button className="w-full flex items-center justify-center gap-2 px-4 py-2.5 rounded-xl bg-[#8B5CF6] text-white hover:bg-[#7C4FD4] transition-all duration-300 ease-apple mb-3">
            <span className="text-lg">+</span>
            <span className="text-sm font-medium">New Chat</span>
          </button>

          {/* Conversation History */}
          <div className="space-y-1">
            <div className="text-xs font-medium text-gray-500 px-2 mb-2">Recent Conversations</div>
            {mockConversations.map((conversation) => (
              <button
                key={conversation.id}
                className="w-full text-left px-3 py-2 rounded-lg hover:bg-gray-100 transition-all duration-200 group"
              >
                <div className="text-sm font-medium text-gray-900 truncate group-hover:text-[#8B5CF6]">
                  {conversation.title}
                </div>
                <div className="text-xs text-gray-500">{conversation.date}</div>
              </button>
            ))}
          </div>
        </div>
      )}

      {/* Main Navigation */}
      {selectedQuickNav !== 'chat' && (
        <nav className="px-3 py-2">
          {mainMenuItems.map((item) => (
            <NavLink
              key={item.path}
              to={item.path}
              className={({ isActive }) =>
                `flex items-center gap-3 px-3 py-2.5 rounded-xl mb-1 transition-all duration-300 ease-apple ${
                  isActive
                    ? 'bg-[#F5F4F9] text-[#8B5CF6]'
                    : 'text-[#6E6B9E] hover:bg-[#F5F4F9]/50 hover:text-[#8B5CF6]'
                }`
              }
            >
              <i className={`${item.iconClass} text-lg`} />
              <span className="text-sm font-medium">{item.label}</span>
            </NavLink>
          ))}
        </nav>
      )}

      {/* Spacer */}
      <div className="flex-1"></div>

      {/* User Profile Section */}
      <div className="p-3 border-t border-gray-200/60">
        <div
          onClick={() => navigate('/profile')}
          className="flex items-center gap-3 p-2 rounded-xl hover:bg-gray-100 transition-all duration-300 ease-apple cursor-pointer"
        >
          <div className="relative">
            <div className="w-10 h-10 rounded-full bg-gradient-to-br from-purple-500 to-indigo-500 flex items-center justify-center text-white text-sm font-medium">
              {(user?.email?.[0] ?? 'U').toUpperCase()}
            </div>
            <span className="absolute bottom-0 right-0 w-3 h-3 bg-green-500 rounded-full border-2 border-white"></span>
          </div>
          <div className="flex-1 min-w-0">
            <p className="text-sm font-medium text-gray-900 truncate">{user ? 'Signed in' : 'Guest'}</p>
            <p className="text-xs text-gray-500 truncate">{user?.email ?? 'Click to sign in'}</p>
          </div>
          <span className="text-xs text-green-600 bg-green-50 px-2 py-0.5 rounded-full border border-green-200">Pro</span>
        </div>
      </div>
    </div>
  )
}

export default Sidebar
