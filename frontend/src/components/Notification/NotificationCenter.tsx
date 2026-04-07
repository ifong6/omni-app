import { useEffect, useState } from 'react'
import { Inbox } from 'lucide-react'
import { useNotificationStore } from '../../store/useNotificationStore'
import type { Notification } from '../../store/useNotificationStore'
import { NotificationItem } from './NotificationItem'

const TABS = ['General', 'Urgent', 'Completed', 'Archive'] as const
type Tab = (typeof TABS)[number]

const TAB_FILTER: Record<Tab, (n: Notification) => boolean> = {
  General: () => true,
  Urgent: (n) => n.type === 'approval_pending',
  Completed: (n) => n.type === 'task_completion' || n.type === 'status_update',
  Archive: (n) => n.read,
}

export const NotificationCenter = () => {
  const { notifications, dismiss, clearAll, markAsRead } = useNotificationStore()
  const unread = useNotificationStore((s) => s.unreadCount())
  const [open, setOpen] = useState(false)
  const [renderPanel, setRenderPanel] = useState(false)
  const [tab, setTab] = useState<Tab>('General')

  const filtered = notifications.filter(TAB_FILTER[tab])

  const handleAction = (n: Notification) => {
    markAsRead(n.id)
  }

  useEffect(() => {
    if (open) {
      setRenderPanel(true)
      return
    }

    const timeout = setTimeout(() => setRenderPanel(false), 220)
    return () => clearTimeout(timeout)
  }, [open])

  return (
    <div className="relative z-20">
      <button
        onClick={() => setOpen((prev) => !prev)}
        className="relative flex min-h-9 items-center gap-2 rounded-full px-3 py-1.5 transition-all duration-200 hover:bg-black/[0.04]"
      >
        <div className="relative">
          <Inbox className="h-5 w-5 text-gray-600" />
          {unread > 0 && (
            <span className="absolute -right-1 -top-1 h-2 w-2 rounded-full bg-red-500 ring-2 ring-[#F5F5F7]" />
          )}
        </div>
        {unread > 0 && (
          <span className="hidden text-[13px] font-medium text-gray-700 sm:inline">
            {unread} Unread
          </span>
        )}
      </button>

      {renderPanel && (
        <div
          className={`absolute right-0 top-full z-20 mt-2 flex max-h-[80vh] w-[min(420px,calc(100vw-6rem))] flex-col overflow-hidden rounded-2xl border border-gray-100 bg-white shadow-2xl origin-top-right transform-gpu transition-all duration-200 ease-out ${
            open
              ? 'translate-y-0 scale-100 opacity-100'
              : 'pointer-events-none -translate-y-1 scale-[0.98] opacity-0'
          }`}
        >
          <div className="px-5 pb-0 pt-4">
            <div className="mb-3 flex items-center justify-between">
              <h2 className="text-base font-bold text-gray-900">Notifications</h2>
              {notifications.length > 0 && (
                <button
                  onClick={clearAll}
                  className="text-[11px] text-gray-400 transition-colors hover:text-gray-600"
                >
                  Clear all
                </button>
              )}
            </div>

            <div className="flex items-center gap-5 border-b border-gray-100">
              {TABS.map((t) => (
                <button
                  key={t}
                  onClick={() => setTab(t)}
                  className={`-mb-px border-b-2 pb-2.5 text-[13px] font-medium transition-all duration-200 ${
                    tab === t
                      ? 'border-gray-900 text-gray-900'
                      : 'border-transparent text-gray-400 hover:text-gray-600'
                  }`}
                >
                  {t}
                </button>
              ))}
            </div>
          </div>

          <div className="flex-1 divide-y divide-gray-50 overflow-y-auto py-1">
            {filtered.length === 0 ? (
              <div className="py-12 text-center text-sm text-gray-400">
                No notifications
              </div>
            ) : (
              filtered.map((n) => (
                <NotificationItem
                  key={n.id}
                  notification={n}
                  onDismiss={dismiss}
                  onAction={handleAction}
                />
              ))
            )}
          </div>
        </div>
      )}

      {renderPanel && (
        <div
          className={`fixed inset-0 -z-10 transition-opacity duration-200 ${open ? 'opacity-100' : 'opacity-0'}`}
          onClick={() => setOpen(false)}
        />
      )}
    </div>
  )
}
