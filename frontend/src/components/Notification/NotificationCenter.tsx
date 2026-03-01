import { useState } from 'react'
import { Inbox } from 'lucide-react'
import { useNotificationStore } from '../../store/useNotificationStore'
import type { Notification, NotificationCategory } from '../../store/useNotificationStore'
import { NotificationItem } from './NotificationItem'

const TABS = ['General', 'Urgent', 'Completed', 'Archive'] as const
type Tab = (typeof TABS)[number]

const TAB_FILTER: Record<Tab, (n: Notification) => boolean> = {
  General:   () => true,
  Urgent:    (n) => n.type === 'approval_pending',
  Completed: (n) => n.type === 'task_completion' || n.type === 'status_update',
  Archive:   (n) => n.read,
}

export const NotificationCenter = () => {
  const { notifications, dismiss, clearAll, markAsRead } = useNotificationStore()
  const unread = useNotificationStore((s) => s.unreadCount())
  const [open, setOpen] = useState(false)
  const [tab, setTab] = useState<Tab>('General')

  const filtered = notifications.filter(TAB_FILTER[tab])

  const handleAction = (n: Notification) => {
    markAsRead(n.id)
  }

  return (
    <div className="relative z-50">
      {/* Trigger — pill with unread count */}
      <button
        onClick={() => setOpen(!open)}
        className="relative flex items-center gap-2 px-3 py-1.5 rounded-full transition-all duration-200 hover:bg-black/[0.04]"
      >
        <div className="relative">
          <Inbox className="w-5 h-5 text-gray-600" />
          {unread > 0 && (
            <span className="absolute -top-1 -right-1 w-2 h-2 bg-red-500 rounded-full ring-2 ring-[#F5F5F7]" />
          )}
        </div>
        {unread > 0 && (
          <span className="text-[13px] font-medium text-gray-700">
            {unread} Unread
          </span>
        )}
      </button>

      {/* Dropdown panel */}
      {open && (
        <div className="absolute right-0 top-full mt-2 w-[420px] max-h-[80vh]
                        rounded-2xl bg-white shadow-2xl border border-gray-100
                        animate-scale-in flex flex-col overflow-hidden">

          {/* Header */}
          <div className="px-5 pt-4 pb-0">
            <div className="flex items-center justify-between mb-3">
              <h2 className="text-base font-bold text-gray-900">Notifications</h2>
              {notifications.length > 0 && (
                <button
                  onClick={clearAll}
                  className="text-[11px] text-gray-400 hover:text-gray-600 transition-colors"
                >
                  Clear all
                </button>
              )}
            </div>

            {/* Tabs — underline style */}
            <div className="flex items-center gap-5 border-b border-gray-100">
              {TABS.map((t) => (
                <button
                  key={t}
                  onClick={() => setTab(t)}
                  className={`pb-2.5 text-[13px] font-medium transition-all duration-200 border-b-2 -mb-px ${
                    tab === t
                      ? 'text-gray-900 border-gray-900'
                      : 'text-gray-400 border-transparent hover:text-gray-600'
                  }`}
                >
                  {t}
                </button>
              ))}
            </div>
          </div>

          {/* Feed list */}
          <div className="flex-1 overflow-y-auto py-1 divide-y divide-gray-50">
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

      {/* Backdrop — click outside to close */}
      {open && (
        <div className="fixed inset-0 -z-10" onClick={() => setOpen(false)} />
      )}
    </div>
  )
}
