import { useCallback } from 'react'
import { useNavigate } from 'react-router-dom'
import { ChatPanel } from '../features/chat/components/ChatPanel'

/**
 * Full-screen chat page (/chat). Renders the shared Omni-Agent chat in embedded
 * mode (fills the page, floating centered composer). Same chat store as the side
 * panel, so history is shared. Template previews are handled by MainLayout's
 * global TemplatePreviewPanel.
 */
export default function ChatPage() {
  const navigate = useNavigate()

  const handleClose = useCallback(() => {
    navigate('/')
  }, [navigate])

  return (
    <div className="flex h-full min-h-0 flex-1">
      <div className="flex-1 flex flex-col min-w-0">
        <ChatPanel embedded onClose={handleClose} />
      </div>
    </div>
  )
}
