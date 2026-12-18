import { useEffect, useMemo, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useAuth } from '../../auth/AuthContext'
import { supabase } from '../../auth/supabaseClient'

const ACCENT = '#8B5CF6'
const ACCENT_TEXT = '#8B5CF6'
const ACTIVE_BG = '#F5F4F9'
const MUTED_TEXT = '#6E6B9E'
const COLLAPSED_WIDTH = 64
const EXPANDED_WIDTH = 232
const ROW_HEIGHT = 44
const TRANSITION = 'width 240ms cubic-bezier(0.22, 1, 0.36, 1)'

const IconHome = ({ size = 18 }) => (
  <svg width={size} height={size} viewBox="0 0 24 24" fill="none" style={{ display: 'block', flexShrink: 0 }}>
    <path
      d="M3 11.5L12 4l9 7.5M5.5 10v9a1 1 0 001 1H9.5a1 1 0 001-1v-4a1 1 0 011-1h1a1 1 0 011 1v4a1 1 0 001 1H17.5a1 1 0 001-1v-9"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
    />
  </svg>
)

const IconReconcile = ({ size = 18 }) => (
  <svg width={size} height={size} viewBox="0 0 24 24" fill="none" style={{ display: 'block', flexShrink: 0 }}>
    <path
      d="M4 8h13l-3-3M20 16H7l3 3"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
    />
  </svg>
)

const IconDashboard = ({ size = 18 }) => (
  <svg width={size} height={size} viewBox="0 0 24 24" fill="none" style={{ display: 'block', flexShrink: 0 }}>
    <rect x="4" y="4" width="7" height="7" rx="1.5" stroke="currentColor" strokeWidth="1.8" />
    <rect x="13" y="4" width="7" height="4" rx="1.5" stroke="currentColor" strokeWidth="1.8" />
    <rect x="13" y="10" width="7" height="10" rx="1.5" stroke="currentColor" strokeWidth="1.8" />
    <rect x="4" y="13" width="7" height="7" rx="1.5" stroke="currentColor" strokeWidth="1.8" />
  </svg>
)

const IconLibrary = ({ size = 18 }) => (
  <svg width={size} height={size} viewBox="0 0 24 24" fill="none" style={{ display: 'block', flexShrink: 0 }}>
    <path
      d="M4 4.5A1.5 1.5 0 015.5 3H10a1.5 1.5 0 011.5 1.5v16A1.5 1.5 0 0110 22H5.5A1.5 1.5 0 014 20.5v-16zM12.5 4.5A1.5 1.5 0 0114 3h4.5A1.5 1.5 0 0120 4.5v16a1.5 1.5 0 01-1.5 1.5H14a1.5 1.5 0 01-1.5-1.5v-16z"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinejoin="round"
    />
  </svg>
)

const IconDocuments = ({ size = 18 }) => (
  <svg width={size} height={size} viewBox="0 0 24 24" fill="none" style={{ display: 'block', flexShrink: 0 }}>
    <path
      d="M6 3h8l4 4v14a1 1 0 01-1 1H6a1 1 0 01-1-1V4a1 1 0 011-1z"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinejoin="round"
    />
    <path d="M14 3v4a1 1 0 001 1h4" stroke="currentColor" strokeWidth="1.8" strokeLinejoin="round" />
    <path d="M8 13h8M8 17h8" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" />
  </svg>
)

const IconSearch = ({ size = 18 }) => (
  <svg width={size} height={size} viewBox="0 0 24 24" fill="none" style={{ display: 'block', flexShrink: 0 }}>
    <circle cx="10.5" cy="10.5" r="6.5" stroke="currentColor" strokeWidth="1.8" />
    <path d="M20 20l-4.35-4.35" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" />
  </svg>
)

const IconLogout = ({ size = 15 }) => (
  <svg width={size} height={size} viewBox="0 0 24 24" fill="none" style={{ display: 'block', flexShrink: 0 }}>
    <path
      d="M9 21H5a1 1 0 01-1-1V4a1 1 0 011-1h4M16 17l5-5-5-5M21 12H9"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
    />
  </svg>
)

const NAV_ITEMS = [
  { id: 'home', label: 'Home', path: '/', icon: IconHome, clickable: true },
  { id: 'reconcile', label: 'Reconcile', path: '/finance/reconcile/upload', icon: IconReconcile, clickable: true },
  { id: 'dashboard', label: 'Dashboard', path: '/dashboard', icon: IconDashboard, clickable: true },
  { id: 'library', label: 'Library', path: '/library', icon: IconLibrary, clickable: true },
  { id: 'documents', label: 'My Documents', path: '/finance', icon: IconDocuments, clickable: true, exact: true },
]

const CMD_ITEMS = [
  { id: 'cmd-home', label: 'Go to Home', kind: 'nav', path: '/', clickable: true },
  { id: 'cmd-reconcile', label: 'Go to Reconcile', kind: 'nav', path: '/finance/reconcile/upload', clickable: true },
  { id: 'cmd-dashboard', label: 'Go to Dashboard', kind: 'nav', path: '/dashboard', clickable: true },
  { id: 'cmd-library', label: 'Go to Library', kind: 'nav', path: '/library', clickable: true },
  { id: 'cmd-documents', label: 'Go to My Documents', kind: 'nav', path: '/finance', clickable: true },
  { id: 'cmd-chat', label: 'Go to Chat', kind: 'nav', path: '/chat', clickable: true },
  { id: 'cmd-profile', label: 'Go to Profile', kind: 'nav', path: '/profile', clickable: true },
  { id: 'cmd-new-job', label: 'New Job', kind: 'nav', path: '/', clickable: true },
]

const isItemActive = (active, path, exact = false) => {
  if (!active) return false
  if (path === '/' || exact) return active === path
  return active === path || active.startsWith(`${path}/`)
}

const NavRail = ({ active, onNavigate }) => {
  const navigate = useNavigate()
  const { user } = useAuth()
  const [isHovered, setIsHovered] = useState(false)
  const [isPaletteOpen, setIsPaletteOpen] = useState(false)
  const [paletteQuery, setPaletteQuery] = useState('')
  const [signingOut, setSigningOut] = useState(false)
  const inputRef = useRef(null)

  useEffect(() => {
    const handleKeyDown = (e) => {
      const isCmdK = (e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k'
      if (isCmdK) {
        e.preventDefault()
        setIsPaletteOpen((open) => !open)
        return
      }
      if (e.key === 'Escape' && isPaletteOpen) {
        setIsPaletteOpen(false)
      }
    }
    window.addEventListener('keydown', handleKeyDown)
    return () => window.removeEventListener('keydown', handleKeyDown)
  }, [isPaletteOpen])

  useEffect(() => {
    if (isPaletteOpen) {
      inputRef.current?.focus()
    } else {
      setPaletteQuery('')
    }
  }, [isPaletteOpen])

  const filteredCmdItems = useMemo(() => {
    const q = paletteQuery.trim().toLowerCase()
    if (!q) return CMD_ITEMS
    return CMD_ITEMS.filter((item) => item.label.toLowerCase().includes(q))
  }, [paletteQuery])

  const handleNavClick = (item) => {
    if (!item.clickable) return
    onNavigate?.(item.path)
  }

  const handleCmdSelect = (item) => {
    if (!item.clickable) return
    if (item.kind === 'nav') {
      onNavigate?.(item.path)
    } else if (item.kind === 'action' && typeof item.run === 'function') {
      item.run()
    }
    setIsPaletteOpen(false)
  }

  const handleSignOut = async (e) => {
    e.stopPropagation()
    setSigningOut(true)
    try {
      await supabase.auth.signOut()
      navigate('/login', { replace: true })
    } finally {
      setSigningOut(false)
    }
  }

  const isExpanded = isHovered
  const initial = (user?.email?.[0] ?? 'F').toUpperCase()

  const railStyle = {
    position: 'fixed',
    top: 0,
    left: 0,
    height: '100vh',
    width: isExpanded ? EXPANDED_WIDTH : COLLAPSED_WIDTH,
    background: isExpanded ? '#FFFFFF' : 'transparent',
    borderRight: isExpanded ? '1px solid rgba(0, 0, 0, 0.07)' : 'none',
    boxShadow: isExpanded ? '0 12px 32px rgba(0, 0, 0, 0.14)' : 'none',
    zIndex: 40,
    display: 'flex',
    flexDirection: 'column',
    overflow: 'hidden',
    transition: TRANSITION,
  }

  return (
    <>
      <div
        style={railStyle}
        onMouseEnter={() => setIsHovered(true)}
        onMouseLeave={() => setIsHovered(false)}
      >
        <nav
          style={{
            display: 'flex',
            flexDirection: 'column',
            gap: 8,
            padding: '20px 8px 0',
          }}
        >
          {NAV_ITEMS.map((item) => {
            const activeItem = isItemActive(active, item.path, item.exact)
            const Icon = item.icon
            const rowOpacity = !item.clickable
              ? 0.4
              : activeItem || isExpanded
              ? 1
              : 0.35
            return (
              <div
                key={item.id}
                onClick={() => handleNavClick(item)}
                title={item.label}
                style={{
                  position: 'relative',
                  display: 'flex',
                  alignItems: 'center',
                  gap: 12,
                  height: ROW_HEIGHT,
                  paddingLeft: 16,
                  borderRadius: 12,
                  cursor: item.clickable ? 'pointer' : 'not-allowed',
                  opacity: rowOpacity,
                  color: activeItem ? ACCENT_TEXT : MUTED_TEXT,
                  background: activeItem ? ACTIVE_BG : 'transparent',
                  whiteSpace: 'nowrap',
                  overflow: 'hidden',
                  fontWeight: activeItem ? 600 : 500,
                  transition: 'background 150ms ease, color 150ms ease, opacity 150ms ease',
                }}
              >
                <div
                  style={{
                    position: 'absolute',
                    left: 0,
                    top: 6,
                    bottom: 6,
                    width: 3,
                    borderRadius: 2,
                    background: ACCENT,
                    opacity: activeItem ? 1 : 0,
                    transition: 'opacity 150ms ease',
                  }}
                />
                <Icon />
                {isExpanded && <span style={{ fontSize: 13 }}>{item.label}</span>}
              </div>
            )
          })}

          <div
            onClick={() => setIsPaletteOpen(true)}
            title="Search"
            style={{
              position: 'relative',
              display: 'flex',
              alignItems: 'center',
              gap: 12,
              height: ROW_HEIGHT,
              marginTop: 8,
              paddingLeft: 16,
              paddingRight: 10,
              borderRadius: 12,
              cursor: 'pointer',
              color: MUTED_TEXT,
              background: '#F5F5F7',
              whiteSpace: 'nowrap',
              overflow: 'hidden',
            }}
          >
            <IconSearch />
            {isExpanded && (
              <>
                <span style={{ fontSize: 13, fontWeight: 500, flex: 1 }}>Search</span>
                <span
                  style={{
                    fontSize: 11,
                    color: '#9a97b3',
                    border: '1px solid rgba(0, 0, 0, 0.12)',
                    borderRadius: 4,
                    padding: '1px 6px',
                    background: '#FFFFFF',
                    flexShrink: 0,
                  }}
                >
                  ⌘K
                </span>
              </>
            )}
          </div>
        </nav>

        <div style={{ flex: 1 }} />

        <div
          onClick={() => navigate('/profile')}
          style={{
            display: 'flex',
            alignItems: 'center',
            gap: 10,
            padding: '12px 12px',
            borderTop: isExpanded ? '1px solid rgba(0, 0, 0, 0.06)' : 'none',
            cursor: 'pointer',
            whiteSpace: 'nowrap',
            overflow: 'hidden',
          }}
        >
          <div
            style={{
              width: 32,
              height: 32,
              borderRadius: '50%',
              flexShrink: 0,
              background: 'linear-gradient(135deg, #a855f7, #6366f1)',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              color: '#fff',
              fontSize: 12,
              fontWeight: 600,
            }}
          >
            {initial}
          </div>
          <div style={{ flex: 1, minWidth: 0, display: isExpanded ? 'block' : 'none' }}>
            <div style={{ fontSize: 13, fontWeight: 600, color: '#111114', overflow: 'hidden', textOverflow: 'ellipsis' }}>
              {user?.name || 'Felix Tai'}
            </div>
            <div style={{ fontSize: 11, fontWeight: 500, color: '#7B52AE', overflow: 'hidden', textOverflow: 'ellipsis' }}>
              Admin
            </div>
            <div style={{ fontSize: 11, color: '#9a97b3', overflow: 'hidden', textOverflow: 'ellipsis' }}>
              {user?.email ?? 'chunpak.consultancy@gmail.com'}
            </div>
          </div>
          {isExpanded && (
            <button
              onClick={handleSignOut}
              disabled={signingOut}
              title="Sign out"
              style={{
                flexShrink: 0,
                width: 28,
                height: 28,
                borderRadius: 8,
                border: 'none',
                background: 'transparent',
                color: MUTED_TEXT,
                cursor: 'pointer',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
              }}
            >
              <IconLogout />
            </button>
          )}
        </div>
      </div>

      {isPaletteOpen && (
        <div
          style={{
            position: 'fixed',
            inset: 0,
            zIndex: 100,
            background: 'rgba(15, 15, 20, 0.35)',
            display: 'flex',
            alignItems: 'flex-start',
            justifyContent: 'center',
            paddingTop: '14vh',
          }}
          onClick={() => setIsPaletteOpen(false)}
        >
          <div
            onClick={(e) => e.stopPropagation()}
            style={{
              width: 520,
              maxWidth: '90vw',
              background: '#ffffff',
              borderRadius: 16,
              boxShadow: '0 24px 64px rgba(0, 0, 0, 0.25)',
              overflow: 'hidden',
            }}
          >
            <input
              ref={inputRef}
              value={paletteQuery}
              onChange={(e) => setPaletteQuery(e.target.value)}
              placeholder="Type a command or search..."
              style={{
                width: '100%',
                boxSizing: 'border-box',
                border: 'none',
                outline: 'none',
                padding: '16px 20px',
                fontSize: 15,
                borderBottom: '1px solid rgba(0, 0, 0, 0.08)',
              }}
            />
            <div style={{ maxHeight: 320, overflowY: 'auto', padding: 8 }}>
              {filteredCmdItems.length === 0 && (
                <div style={{ padding: '16px 12px', color: '#9a97b3', fontSize: 13 }}>No matches</div>
              )}
              {filteredCmdItems.map((item) => (
                <div
                  key={item.id}
                  onClick={() => handleCmdSelect(item)}
                  style={{
                    padding: '10px 12px',
                    borderRadius: 10,
                    fontSize: 14,
                    color: item.clickable ? '#111114' : '#9a97b3',
                    cursor: item.clickable ? 'pointer' : 'not-allowed',
                    opacity: item.clickable ? 1 : 0.5,
                  }}
                >
                  {item.label}
                </div>
              ))}
            </div>
          </div>
        </div>
      )}
    </>
  )
}

export default NavRail
