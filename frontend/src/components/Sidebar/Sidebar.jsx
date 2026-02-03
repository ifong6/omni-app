import { useState, useRef, useEffect } from 'react'
import { NavLink, useNavigate, useLocation } from 'react-router-dom'
import { useAuth } from '../../auth/AuthContext'
import { supabase } from '../../auth/supabaseClient'
import {
  HiHome,
  HiViewGrid,
  HiChat,
  HiBookOpen,
  HiChevronLeft,
  HiChevronRight,
  HiOutlineChatAlt2,
  HiFolder,
  HiUser,
  HiGlobe,
  HiQuestionMarkCircle,
  HiLogout,
  HiChevronUp,
  HiChevronDown,
  HiTemplate,
} from 'react-icons/hi'

const mainMenuItems = [
  { path: '/', label: 'Home', icon: HiHome },
  { path: '/dashboard', label: 'Dashboard', icon: HiViewGrid },
  { path: '/chat', label: 'Chat', icon: HiChat },
  { path: '/saved-documents', label: 'Documents', icon: HiFolder },
]

const TEMPLATE_SUBITEMS = [
  { path: '/library/template', label: 'Template' },
]

const LANGUAGES = [
  { code: 'en', label: 'English' },
  { code: 'zh', label: '中文' },
  { code: 'es', label: 'Español' },
  { code: 'fr', label: 'Français' },
  { code: 'de', label: 'Deutsch' },
  { code: 'ja', label: '日本語' },
  { code: 'ko', label: '한국어' },
]

const Sidebar = ({ isExpanded, setIsExpanded }) => {
  const navigate = useNavigate()
  const location = useLocation()
  const { user } = useAuth()
  const [showUserMenu, setShowUserMenu] = useState(false)
  const [showLanguageSubmenu, setShowLanguageSubmenu] = useState(false)
  const [showTemplateDropdown, setShowTemplateDropdown] = useState(false)
  const [selectedLanguage, setSelectedLanguage] = useState('en')
  const [companyName, setCompanyName] = useState('')
  const menuRef = useRef(null)
  const templateRef = useRef(null)

  // Check if any template subitem is active
  const isTemplateActive = TEMPLATE_SUBITEMS.some((item) => location.pathname === item.path)

  // Load company profile from localStorage
  useEffect(() => {
    if (user?.id) {
      const savedProfile = localStorage.getItem(`company_profile_${user.id}`)
      if (savedProfile) {
        try {
          const parsed = JSON.parse(savedProfile)
          setCompanyName(parsed.companyName || '')
        } catch (e) {
          console.error('Failed to parse company profile:', e)
        }
      }
    }
  }, [user?.id])

  // Close menu when clicking outside
  useEffect(() => {
    const handleClickOutside = (event) => {
      if (menuRef.current && !menuRef.current.contains(event.target)) {
        setShowUserMenu(false)
        setShowLanguageSubmenu(false)
      }
      if (templateRef.current && !templateRef.current.contains(event.target)) {
        setShowTemplateDropdown(false)
      }
    }
    document.addEventListener('mousedown', handleClickOutside)
    return () => document.removeEventListener('mousedown', handleClickOutside)
  }, [])

  // Load saved language preference
  useEffect(() => {
    const savedLang = localStorage.getItem('app_language')
    if (savedLang) setSelectedLanguage(savedLang)
  }, [])

  const handleNewChat = () => {
    navigate('/chat')
    window.location.href = '/chat'
  }

  const handleLogout = async () => {
    await supabase.auth.signOut()
    navigate('/login', { replace: true })
  }

  const handleLanguageSelect = (langCode) => {
    setSelectedLanguage(langCode)
    localStorage.setItem('app_language', langCode)
    setShowLanguageSubmenu(false)
    setShowUserMenu(false)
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
          {/* Template icon in mini mode */}
          <NavLink
            to="/library/template"
            title="Template"
            className={({ isActive }) =>
              `w-10 h-10 flex items-center justify-center rounded-xl transition-all duration-300 ease-apple ${
                isActive
                  ? 'bg-[#F5F4F9] text-[#8B5CF6]'
                  : 'text-[#6E6B9E] hover:bg-[#F5F4F9]/50 hover:text-[#8B5CF6]'
              }`
            }
          >
            <HiBookOpen className="text-xl" />
          </NavLink>
        </nav>

        {/* No user avatar in minimized state */}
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

      {/* New Chat Button */}
      <div className="px-3 mb-2">
        <button
          onClick={handleNewChat}
          className="w-full flex items-center justify-center gap-2 px-4 py-2.5 rounded-xl bg-gray-200 hover:bg-gray-300 text-gray-700 transition-all duration-300 ease-apple"
        >
          <HiOutlineChatAlt2 className="text-lg" />
          <span className="text-sm font-medium">New Chat</span>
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

        {/* Template with dropdown */}
        <div ref={templateRef} className="relative">
          <button
            onClick={() => setShowTemplateDropdown(!showTemplateDropdown)}
            className={`w-full flex items-center justify-between px-3 py-2.5 rounded-xl mb-1 transition-all duration-300 ease-apple ${
              isTemplateActive
                ? 'bg-[#F5F4F9] text-[#8B5CF6]'
                : 'text-[#6E6B9E] hover:bg-[#F5F4F9]/50 hover:text-[#8B5CF6]'
            }`}
          >
            <div className="flex items-center gap-3">
              <HiBookOpen className="text-xl" />
              <span className="text-sm font-medium">Library</span>
            </div>
            {showTemplateDropdown ? (
              <HiChevronUp className="text-sm" />
            ) : (
              <HiChevronDown className="text-sm" />
            )}
          </button>

          {/* Template dropdown items */}
          {showTemplateDropdown && (
            <div className="ml-8 mb-1">
              {TEMPLATE_SUBITEMS.map((item) => (
                <NavLink
                  key={item.path}
                  to={item.path}
                  onClick={() => setShowTemplateDropdown(false)}
                  className={({ isActive }) =>
                    `flex items-center gap-2 px-3 py-2 rounded-lg text-sm transition-all duration-300 ease-apple ${
                      isActive
                        ? 'bg-[#F5F4F9] text-[#8B5CF6]'
                        : 'text-[#6E6B9E] hover:bg-[#F5F4F9]/50 hover:text-[#8B5CF6]'
                    }`
                  }
                >
                  <HiTemplate className="text-base" />
                  <span>{item.label}</span>
                </NavLink>
              ))}
            </div>
          )}
        </div>
      </nav>

      {/* Spacer */}
      <div className="flex-1"></div>

      {/* User Profile Section with Dropdown */}
      <div className="p-3 border-t border-gray-200/60 relative" ref={menuRef}>
        {/* Dropdown Menu */}
        {showUserMenu && (
          <div className="absolute bottom-full left-3 right-3 mb-2 bg-white rounded-xl shadow-lg border border-gray-200 overflow-hidden">
            {/* Email */}
            <div className="px-4 py-3 border-b border-gray-100">
              <p className="text-sm text-gray-900 truncate">{user?.email ?? 'Not signed in'}</p>
            </div>

            {/* Menu Items */}
            <div className="py-1">
              <button
                onClick={() => {
                  setShowUserMenu(false)
                  navigate('/profile')
                }}
                className="w-full flex items-center gap-3 px-4 py-2.5 text-sm text-gray-700 hover:bg-gray-50 transition-colors"
              >
                <HiUser className="text-lg text-gray-500" />
                <span>Profile</span>
              </button>

              {/* Language with submenu */}
              <div className="relative">
                <button
                  onClick={() => setShowLanguageSubmenu(!showLanguageSubmenu)}
                  className="w-full flex items-center justify-between px-4 py-2.5 text-sm text-gray-700 hover:bg-gray-50 transition-colors"
                >
                  <div className="flex items-center gap-3">
                    <HiGlobe className="text-lg text-gray-500" />
                    <span>Language</span>
                  </div>
                  <HiChevronRight className="text-gray-400" />
                </button>

                {/* Language submenu */}
                {showLanguageSubmenu && (
                  <div className="absolute left-full bottom-0 ml-1 bg-white rounded-xl shadow-lg border border-gray-200 min-w-[140px] py-1">
                    {LANGUAGES.map((lang) => (
                      <button
                        key={lang.code}
                        onClick={() => handleLanguageSelect(lang.code)}
                        className={`w-full flex items-center px-4 py-2 text-sm hover:bg-gray-50 transition-colors ${
                          selectedLanguage === lang.code ? 'text-purple-600 bg-purple-50' : 'text-gray-700'
                        }`}
                      >
                        {lang.label}
                      </button>
                    ))}
                  </div>
                )}
              </div>

              <button
                onClick={() => {
                  setShowUserMenu(false)
                  window.open('https://help.omnigence.ai', '_blank')
                }}
                className="w-full flex items-center gap-3 px-4 py-2.5 text-sm text-gray-700 hover:bg-gray-50 transition-colors"
              >
                <HiQuestionMarkCircle className="text-lg text-gray-500" />
                <span>Get help</span>
              </button>
            </div>

            {/* Log out */}
            <div className="border-t border-gray-100 py-1">
              <button
                onClick={handleLogout}
                className="w-full flex items-center gap-3 px-4 py-2.5 text-sm text-gray-700 hover:bg-gray-50 transition-colors"
              >
                <HiLogout className="text-lg text-gray-500" />
                <span>Log out</span>
              </button>
            </div>
          </div>
        )}

        {/* User Profile Button */}
        <button
          onClick={() => setShowUserMenu(!showUserMenu)}
          className="w-full flex items-center gap-3 p-2 rounded-xl hover:bg-gray-100 transition-all duration-300 ease-apple"
        >
          <div className="w-10 h-10 rounded-full bg-gradient-to-br from-purple-500 to-indigo-500 flex items-center justify-center text-white text-sm font-medium">
            {(user?.email?.[0] ?? 'U').toUpperCase()}
          </div>
          <div className="flex-1 min-w-0 text-left">
            <p className="text-sm font-medium text-gray-900 truncate">{companyName || user?.email || 'Guest'}</p>
            <p className="text-xs text-gray-500">Pro plan</p>
          </div>
          {showUserMenu ? (
            <HiChevronDown className="text-gray-400" />
          ) : (
            <HiChevronUp className="text-gray-400" />
          )}
        </button>
      </div>
    </div>
  )
}

export default Sidebar
