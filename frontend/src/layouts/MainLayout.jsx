import { useEffect, useState } from 'react'
import { Outlet, useLocation, useNavigate } from 'react-router-dom'
import { HiChat } from 'react-icons/hi'
import NavRail from '../components/NavRail/NavRail'
import { ChatBar } from '../features/chat/components/ChatBar'
import { OmniAgentPanel } from '../features/chat/components/OmniAgentPanel'
import { useChatStore } from '../features/chat/state/chatSlice'
import { NotificationCenter } from '../components/Notification/NotificationCenter'
import TemplatePreviewPanel from '../components/TemplatePreviewPanel'
import { useActiveTemplateStore } from '../state/activeTemplateStore'

// Pages that suppress the bottom composer bar (Home has its own inline
// composer). The chat side panel is reachable everywhere via the command
// palette (⌘K) or the floating chat launcher.
const HIDE_CHAT_ROUTES = ['/', '/chat', '/library', '/preview', '/workflow-setup', '/dashboard', '/finance/reconcile/upload', '/finance/reconcile/workspace']

const matchesRoute = (pathname, routes) =>
  routes.some((route) => pathname === route || pathname.startsWith(`${route}/`))

const MainLayout = () => {
  const navigate = useNavigate()
  const { pathname } = useLocation()
  const showChat = !matchesRoute(pathname, HIDE_CHAT_ROUTES)

  const PANEL_GAP = 12
  // Fixed footprint of the floating Omni-Agent card (400px card + 16px right margin).
  const OMNI_PANEL_WIDTH = 416

  // When the panel is expanded, hide the bottom bar and show the copilot panel.
  // (Empty panels are OK — user can open one via the floating chat button.)
  const { isExpanded } = useChatStore()
  const setChatExpanded = useChatStore((s) => s.setExpanded)
  // /chat is the full-page chat — it renders its own embedded panel, so
  // suppress the side panel and launcher there. The reconcile flow renders its
  // own Omni-Agent panel in-layout, so the global one is suppressed there too —
  // only one panel is ever visible.
  const isOnChatPage = pathname === '/chat'
  const isOnReconcileFlow = pathname.startsWith('/finance/reconcile/upload') || pathname.startsWith('/finance/reconcile/workspace')
  const showPanel = isExpanded && !isOnChatPage && !isOnReconcileFlow
  const showBottomBar = showChat && !showPanel

  // Floating chat launcher: sticky on every page (Home no longer has an inline
  // composer). Hidden while the panel is open, on the chat page itself, and on
  // the reconcile flow (its in-layout panel occupies the same bottom-right area).
  const showChatButton = !isExpanded && !isOnChatPage && !isOnReconcileFlow

  // Template preview panel — coexists with the chat panel.
  const { isPanelOpen: isTemplatePanelOpen, panelWidth: templatePanelWidth } = useActiveTemplateStore()
  const showTemplatePanel = isTemplatePanelOpen
  const [renderTemplatePanel, setRenderTemplatePanel] = useState(showTemplatePanel)

  useEffect(() => {
    if (showTemplatePanel) {
      setRenderTemplatePanel(true)
      return
    }

    const timeout = setTimeout(() => setRenderTemplatePanel(false), 260)
    return () => clearTimeout(timeout)
  }, [showTemplatePanel])

  // Calculate total right offset — both panels can be visible simultaneously
  const templateOffset = showTemplatePanel ? templatePanelWidth + PANEL_GAP : 0
  const chatOffset = showPanel ? OMNI_PANEL_WIDTH + PANEL_GAP : 0
  const rightOffset = templateOffset + chatOffset

  return (
    <div className="flex h-screen overflow-hidden bg-[#F5F5F7]">
      {/* Nav rail (hover-expand overlay, does not push content) */}
      <NavRail active={pathname} onNavigate={navigate} />

      {/* Main Content Area - fixed margin, NavRail overlays on hover */}
      <div
        className="flex-1 flex flex-col transition-all duration-350 ease-apple ml-16"
        style={{ paddingRight: rightOffset }}
      >
        {/* Top bar with notification bell */}
        <div className={`relative z-20 flex items-center justify-end px-6 py-3 shrink-0 ${isOnChatPage ? 'bg-white' : ''}`}>
          <NotificationCenter />
        </div>

        <div className="flex flex-1 flex-col overflow-y-auto">
          <Outlet />
        </div>
        {showBottomBar && <ChatBar />}
        {showPanel && (
          <div
            className="fixed z-30 flex"
            style={{
              top: '0px',
              bottom: '0px',
              right: '0px',
              width: `${OMNI_PANEL_WIDTH}px`,
              maxWidth: '94vw',
            }}
          >
            <OmniAgentPanel />
          </div>
        )}
        {renderTemplatePanel && (
          <div
            className={`fixed z-30 shadow-lg border-l border-gray-200 bg-white transition-all duration-300 ease-out ${
              showTemplatePanel
                ? 'translate-x-0 opacity-100'
                : 'translate-x-8 opacity-0 pointer-events-none'
            }`}
            style={{
              top: '0px',
              bottom: '0px',
              right: showPanel ? `${OMNI_PANEL_WIDTH}px` : '0px',
              width: `${templatePanelWidth}px`,
              maxWidth: '94vw',
              display: 'flex',
              flexDirection: 'column',
            }}
          >
            <TemplatePreviewPanel />
          </div>
        )}
      </div>

      {/* Sticky chat launcher — bottom-right, on every page but Home */}
      {showChatButton && (
        <button
          onClick={() => setChatExpanded(true)}
          className="fixed bottom-6 right-6 z-50 w-14 h-14 bg-[#7B52AE] hover:bg-[#6B4599] rounded-2xl shadow-lg transition-all duration-350 ease-apple hover:scale-105 flex items-center justify-center"
          title="Chat with Omni-Agent"
        >
          <div className="relative">
            <HiChat className="text-white text-2xl" />
            <span className="absolute -top-1 -right-1 w-3 h-3 bg-green-400 rounded-full border-2 border-white"></span>
          </div>
        </button>
      )}
    </div>
  )
}

export default MainLayout
