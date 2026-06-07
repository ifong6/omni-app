import { useEffect, useState } from 'react'
import { Outlet, useLocation } from 'react-router-dom'
import Sidebar from '../components/Sidebar/Sidebar'
import { ReconcileChatBar } from '../features/finance-reconciliation/components/reconcile-chat/ReconcileChatBar'
import { ReconcileChatPanel } from '../features/finance-reconciliation/components/reconcile-chat/ReconcileChatPanel'
import { useReconcileChatStore } from '../features/finance-reconciliation/state/reconcileChatSlice'
import { NotificationCenter } from '../components/Notification/NotificationCenter'
import TemplatePreviewPanel from '../components/TemplatePreviewPanel'
import { useActiveTemplateStore } from '../state/activeTemplateStore'

const HIDE_CHAT_ROUTES = ['/', '/chat', '/library', '/preview', '/workflow-setup']

const MainLayout = () => {
  const [isSidebarExpanded, setIsSidebarExpanded] = useState(() => {
    const stored = localStorage.getItem('sidebar-expanded')
    return stored !== null ? stored === 'true' : true
  })

  const handleSidebarToggle = (expanded) => {
    setIsSidebarExpanded(expanded)
    localStorage.setItem('sidebar-expanded', String(expanded))
  }
  const { pathname } = useLocation()
  const showChat = !HIDE_CHAT_ROUTES.includes(pathname)

  const isOnChatPage = pathname === '/chat'
  const PANEL_GAP = 12

  // When a conversation exists and the panel is expanded, hide the bottom bar and show copilot panel
  const { messages, isExpanded, panelWidth } = useReconcileChatStore()
  const hasConversation = messages.length > 0
  // On /chat page, ChatPage handles its own panels
  const showPanel = !isOnChatPage && isExpanded && hasConversation
  const showBottomBar = showChat && !showPanel

  // Template preview panel — now coexists with chat panel (but not on /chat)
  const { isPanelOpen: isTemplatePanelOpen, panelWidth: templatePanelWidth } = useActiveTemplateStore()
  const showTemplatePanel = !isOnChatPage && isTemplatePanelOpen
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
  const chatOffset = showPanel ? panelWidth + PANEL_GAP : 0
  const rightOffset = templateOffset + chatOffset

  return (
    <div className="flex h-screen overflow-hidden bg-[#F5F5F7]">
      {/* Sidebar */}
      <Sidebar
        isExpanded={isSidebarExpanded}
        setIsExpanded={handleSidebarToggle}
      />

      {/* Main Content Area - adjusts margin based on sidebar state */}
      <div
        className={`flex-1 flex flex-col transition-all duration-350 ease-apple ${
          isSidebarExpanded ? 'ml-72' : 'ml-16'
        }`}
        style={{ paddingRight: rightOffset }}
      >
        {/* Top bar with notification bell (hidden on /chat for max space) */}
        {!isOnChatPage && (
          <div className="relative z-20 flex items-center justify-end px-6 py-3 shrink-0">
            <NotificationCenter />
          </div>
        )}

        <div className={`flex flex-1 flex-col ${isOnChatPage ? 'min-h-0' : 'overflow-y-auto'}`}>
          <Outlet />
        </div>
        {showBottomBar && <ReconcileChatBar />}
        {showPanel && (
          <div
            className="fixed z-30 shadow-lg border-l border-gray-200 bg-white"
            style={{
              top: '0px',
              bottom: '0px',
              right: '0px',
              width: `${panelWidth}px`,
              maxWidth: '94vw',
              display: 'flex',
              flexDirection: 'column',
            }}
          >
            <ReconcileChatPanel />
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
              right: showPanel ? `${panelWidth}px` : '0px',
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
    </div>
  )
}

export default MainLayout
