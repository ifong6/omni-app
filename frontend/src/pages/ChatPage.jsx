import { useCallback } from 'react'
import { useNavigate } from 'react-router-dom'
import { ReconcileChatPanel } from '../features/finance-reconciliation/components/reconcile-chat/ReconcileChatPanel'
import TemplatePreviewPanel from '../components/TemplatePreviewPanel'
import { useActiveTemplateStore } from '../state/activeTemplateStore'

export default function ChatPage() {
  const navigate = useNavigate()
  const { isPanelOpen: isTemplatePanelOpen, panelWidth: templatePanelWidth } = useActiveTemplateStore()

  const handleClose = useCallback(() => {
    navigate('/')
  }, [navigate])

  return (
    <div className="flex h-full min-h-0">
      {/* Chat — fills remaining space */}
      <div className="flex-1 flex flex-col min-w-0">
        <ReconcileChatPanel embedded onClose={handleClose} />
      </div>

      {/* Template Preview — resizable, on the right */}
      {isTemplatePanelOpen && (
        <div
          className="border-l border-gray-200 flex flex-col shrink-0"
          style={{ width: templatePanelWidth }}
        >
          <TemplatePreviewPanel />
        </div>
      )}
    </div>
  )
}
