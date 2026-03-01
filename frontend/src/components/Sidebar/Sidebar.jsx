import { NavLink, useNavigate } from 'react-router-dom'
import { useAuth } from '../../auth/AuthContext'
import {
  HiHome,
  HiViewGrid,
  // HiChat,
  HiBookOpen,
  HiChevronLeft,
  HiChevronRight,
  HiOutlineChatAlt2,
  HiFolder
} from 'react-icons/hi'

const mainMenuItems = [
  { path: '/', label: 'Home', icon: HiHome },
  { path: '/dashboard', label: 'Dashboard', icon: HiViewGrid },
  // { path: '/chat', label: 'Chat', icon: HiChat }, // Chat page temporarily hidden
  { path: '/library', label: 'Library', icon: HiBookOpen },
  { path: '/finance', label: 'My Documents', icon: HiFolder },
]

const Sidebar = ({ isExpanded, setIsExpanded }) => {
  const navigate = useNavigate()
  const { user } = useAuth()

  const handleNewChat = () => {
    // Chat page temporarily hidden
    navigate('/')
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
              <item.icon className="text-xl" />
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
    <div className="w-64 h-screen bg-white/80 backdrop-blur-xl flex flex-col fixed left-0 top-0 z-40 border-r border-gray-200/60">
      {/* Header */}
      <div className="p-4 flex items-center justify-between">
        <div className="flex items-center gap-3">
          <div className="w-10 h-10 bg-btn-brand rounded-xl flex items-center justify-center shadow-lg shadow-purple-500/20">
            <span className="text-white font-bold text-lg">O</span>
          </div>
          <span className="text-gray-900 font-semibold text-lg tracking-tight">Omnigence</span>
        </div>
        <button
          onClick={() => setIsExpanded(false)}
          className="w-8 h-8 flex items-center justify-center text-gray-400 hover:text-gray-700 hover:bg-gray-100 rounded-lg transition-all duration-300 ease-apple"
          title="Collapse sidebar"
        >
          <HiChevronLeft className="text-lg" />
        </button>
      </div>

      {/* New Chat Button (disabled while chat page is hidden) */}
      <div className="px-3 mb-2">
        <button
          onClick={handleNewChat}
          className="w-full flex items-center justify-center gap-2 px-4 py-2.5 rounded-xl bg-gray-100 text-gray-400 cursor-not-allowed"
          disabled
        >
          <HiOutlineChatAlt2 className="text-lg" />
          <span className="text-sm font-medium">Chat (hidden)</span>
        </button>
      </div>

      {/* Main Navigation */}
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
            <item.icon className="text-xl" />
            <span className="text-sm font-medium">{item.label}</span>
          </NavLink>
        ))}
      </nav>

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
