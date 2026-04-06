import { useState } from 'react'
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
  const [isSidebarExpanded, setIsSidebarExpanded] = useState(false)
  const { pathname } = useLocation()
  const showChat = !HIDE_CHAT_ROUTES.includes(pathname)

  const PANEL_GAP = 12

  // When a conversation exists and the panel is expanded, hide the bottom bar and show copilot panel
  const { messages, isExpanded, panelWidth } = useReconcileChatStore()
  const hasConversation = messages.length > 0
  const showPanel = isExpanded && hasConversation   // panel can show even on routes where bar is hidden
  const showBottomBar = showChat && !showPanel

  // Template preview panel (right side, independent of chat)
  const { isPanelOpen: isTemplatePanelOpen, panelWidth: templatePanelWidth } = useActiveTemplateStore()
  const showTemplatePanel = isTemplatePanelOpen && !showPanel  // chat panel takes priority

  const rightOffset = showPanel
    ? panelWidth + PANEL_GAP
    : showTemplatePanel
      ? templatePanelWidth + PANEL_GAP
      : 0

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
          isSidebarExpanded ? 'ml-72' : 'ml-16'
        }`}
        style={{ paddingRight: rightOffset }}
      >
        {/* Top bar with notification bell */}
        <div className="flex items-center justify-end px-6 py-3 shrink-0">
          <NotificationCenter />
        </div>

        <div className="flex flex-1 flex-col overflow-y-auto">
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
        {showTemplatePanel && (
          <div
            className="fixed z-30 shadow-lg border-l border-gray-200 bg-white"
            style={{
              top: '0px',
              bottom: '0px',
              right: '0px',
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
