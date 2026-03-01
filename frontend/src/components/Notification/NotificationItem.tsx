import {
  Briefcase, FileText, ArrowLeftRight, Eye, OctagonX, Check, X,
} from 'lucide-react'
import type { Notification, NotificationType, NotificationCategory } from '../../store/useNotificationStore'

/* ── Category avatar config ─────────────────────────────── */

const CATEGORY_CONFIG: Record<NotificationCategory, {
  icon: typeof Briefcase
  bg: string
  color: string
  label: string
}> = {
  job:        { icon: Briefcase,       bg: 'bg-blue-100',   color: 'text-blue-600',  label: 'Jobs' },
  quotation:  { icon: FileText,        bg: 'bg-purple-100', color: 'text-purple-600', label: 'Quotations' },
  reconcile:  { icon: ArrowLeftRight,  bg: 'bg-emerald-100', color: 'text-emerald-600', label: 'Reconcile' },
}

/* ── Action text per type ───────────────────────────────── */

const TYPE_ACTION: Record<NotificationType, string> = {
  approval_pending: 'needs your approval',
  task_progress:    'is in progress',
  task_completion:  'is ready for review',
  status_update:    'update',
}

/* ── Component ──────────────────────────────────────────── */

interface Props {
  notification: Notification
  onDismiss: (id: string) => void
  onAction: (notification: Notification) => void
}

export const NotificationItem = ({ notification, onDismiss, onAction }: Props) => {
  const cat = CATEGORY_CONFIG[notification.category]
  const CatIcon = cat.icon
  const timeAgo = formatTimeAgo(notification.timestamp)

  return (
    <div className="flex gap-3 px-4 py-3 hover:bg-gray-50/80 transition-colors duration-150 rounded-lg">
      {/* Avatar + unread dot */}
      <div className="relative shrink-0">
        <div className={`w-10 h-10 rounded-full ${cat.bg} flex items-center justify-center`}>
          <CatIcon className={`w-[18px] h-[18px] ${cat.color}`} />
        </div>
        {!notification.read && (
          <span className="absolute -top-0.5 -left-0.5 w-2.5 h-2.5 bg-green-500 rounded-full border-2 border-white" />
        )}
      </div>

      {/* Content */}
      <div className="flex-1 min-w-0">
        {/* Title line: "Quotation needs your approval" */}
        <p className="text-[13px] text-gray-900 leading-snug">
          <span className="font-semibold">{notification.title.split(' ')[0]}</span>
          {' '}{TYPE_ACTION[notification.type]} in{' '}
          <span className="font-semibold">{cat.label}</span>
        </p>

        {/* Time + category */}
        <p className="text-[11px] text-gray-400 mt-0.5">
          {timeAgo} <span className="mx-1">·</span> {cat.label}
        </p>

        {/* Body as quoted content block */}
        <div className="mt-2 px-3 py-2.5 bg-gray-50 rounded-xl border border-gray-100">
          <p className="text-[12.5px] text-gray-600 leading-relaxed">
            {notification.body}
          </p>
        </div>

        {/* Progress bar for task_progress */}
        {notification.type === 'task_progress' && notification.progress != null && (
          <div className="mt-2">
            <div className="flex items-center justify-between mb-1">
              <span className="text-[10px] text-gray-400 font-medium">{notification.progress}% complete</span>
            </div>
            <div className="h-1 bg-gray-100 rounded-full overflow-hidden">
              <div
                className="h-full bg-blue-500 rounded-full transition-all duration-500"
                style={{ width: `${notification.progress}%` }}
              />
            </div>
          </div>
        )}

        {/* Action buttons */}
        <div className="flex items-center gap-2 mt-2.5">
          <ActionButtons
            type={notification.type}
            onAction={() => onAction(notification)}
            onDismiss={() => onDismiss(notification.id)}
          />
        </div>
      </div>
    </div>
  )
}

/* ── Action buttons per type ────────────────────────────── */

function ActionButtons({ type, onAction, onDismiss }: {
  type: NotificationType
  onAction: () => void
  onDismiss: () => void
}) {
  if (type === 'approval_pending') {
    return (
      <>
        <button
          onClick={onDismiss}
          className="px-3.5 py-1.5 rounded-lg text-[12px] font-medium
                     text-gray-700 bg-white border border-gray-200 hover:bg-gray-50
                     transition-colors duration-200"
        >
          Decline
        </button>
        <button
          onClick={onAction}
          className="px-3.5 py-1.5 rounded-lg text-[12px] font-medium
                     text-white bg-gray-900 hover:bg-gray-800
                     transition-colors duration-200"
        >
          Accept
        </button>
      </>
    )
  }

  if (type === 'task_progress') {
    return (
      <>
        <button
          onClick={onAction}
          className="flex items-center gap-1 px-3 py-1.5 rounded-lg text-[12px] font-medium
                     text-gray-700 bg-white border border-gray-200 hover:bg-gray-50
                     transition-colors duration-200"
        >
          <Eye className="w-3.5 h-3.5" />
          Details
        </button>
        <button
          onClick={onDismiss}
          className="flex items-center gap-1 px-3 py-1.5 rounded-lg text-[12px] font-medium
                     text-red-600 bg-white border border-gray-200 hover:bg-red-50
                     transition-colors duration-200"
        >
          <OctagonX className="w-3.5 h-3.5" />
          Stop
        </button>
      </>
    )
  }

  if (type === 'task_completion') {
    return (
      <>
        <button
          onClick={onDismiss}
          className="px-3.5 py-1.5 rounded-lg text-[12px] font-medium
                     text-gray-700 bg-white border border-gray-200 hover:bg-gray-50
                     transition-colors duration-200"
        >
          Dismiss
        </button>
        <button
          onClick={onAction}
          className="flex items-center gap-1 px-3.5 py-1.5 rounded-lg text-[12px] font-medium
                     text-white bg-gray-900 hover:bg-gray-800
                     transition-colors duration-200"
        >
          <Eye className="w-3.5 h-3.5" />
          View
        </button>
      </>
    )
  }

  // status_update — minimal
  return (
    <button
      onClick={onDismiss}
      className="flex items-center gap-1 px-3 py-1.5 rounded-lg text-[12px] font-medium
                 text-gray-500 bg-white border border-gray-200 hover:bg-gray-50
                 transition-colors duration-200"
    >
      <Check className="w-3.5 h-3.5" />
      Got it
    </button>
  )
}

/* ── Helpers ─────────────────────────────────────────────── */

function formatTimeAgo(ts: number): string {
  const diff = Math.floor((Date.now() - ts) / 1000)
  if (diff < 60) return 'now'
  if (diff < 3600) return `${Math.floor(diff / 60)}m ago`
  if (diff < 86400) return `${Math.floor(diff / 3600)}h ago`
  return `${Math.floor(diff / 86400)}d ago`
}
