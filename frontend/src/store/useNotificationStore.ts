import { create } from 'zustand'

/** AI Interaction Matrix types (from design doc) */
export type NotificationType =
  | 'approval_pending'   // Urgent & Active → strong CTA
  | 'task_progress'      // Non-Urgent & Passive → inline loader
  | 'task_completion'    // Non-Urgent & Active → ready for review
  | 'status_update'      // Passive → FYI dot

export type NotificationCategory = 'job' | 'quotation' | 'reconcile'

export interface Notification {
  id: string
  type: NotificationType
  category: NotificationCategory
  title: string
  body: string
  timestamp: number
  read: boolean
  progress?: number       // 0-100 for task_progress type
}

interface NotificationState {
  notifications: Notification[]
  add: (n: Omit<Notification, 'id' | 'read' | 'timestamp'>) => void
  dismiss: (id: string) => void
  markAsRead: (id: string) => void
  clearAll: () => void
  unreadCount: () => number
}

// Mock notifications for demo
const MOCK_NOTIFICATIONS: Notification[] = [
  {
    id: 'mock-1',
    type: 'approval_pending',
    category: 'quotation',
    title: 'Quotation needs your approval',
    body: 'QT-2026-0042 for Pacific Construction — MOP 380,000. Ready for your sign-off.',
    timestamp: Date.now() - 2 * 60 * 1000,  // 2m ago
    read: false,
  },
  {
    id: 'mock-2',
    type: 'task_progress',
    category: 'reconcile',
    title: 'Reconciling January transactions',
    body: 'Matching 128 bank entries against your invoices. This may take a moment.',
    timestamp: Date.now() - 5 * 60 * 1000,  // 5m ago
    read: false,
    progress: 64,
  },
  {
    id: 'mock-3',
    type: 'task_completion',
    category: 'job',
    title: 'Job report is ready',
    body: 'JOB-0017 site inspection report has been drafted and is waiting for your review.',
    timestamp: Date.now() - 18 * 60 * 1000, // 18m ago
    read: false,
  },
  {
    id: 'mock-4',
    type: 'status_update',
    category: 'reconcile',
    title: 'Data sync complete',
    body: 'Your December bank statement has been imported — 94 new entries added.',
    timestamp: Date.now() - 2 * 3600 * 1000, // 2h ago
    read: false,
  },
]

export const useNotificationStore = create<NotificationState>((set, get) => ({
  notifications: MOCK_NOTIFICATIONS,

  add: (n) =>
    set((state) => ({
      notifications: [
        {
          ...n,
          id: crypto.randomUUID(),
          read: false,
          timestamp: Date.now(),
        },
        ...state.notifications,
      ],
    })),

  dismiss: (id) =>
    set((state) => ({
      notifications: state.notifications.filter((n) => n.id !== id),
    })),

  markAsRead: (id) =>
    set((state) => ({
      notifications: state.notifications.map((n) =>
        n.id === id ? { ...n, read: true } : n
      ),
    })),

  clearAll: () => set({ notifications: [] }),

  unreadCount: () => get().notifications.filter((n) => !n.read).length,
}))
