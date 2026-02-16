export interface UploadedFile {
  id: string
  file: File
  type: 'pdf' | 'word' | 'powerpoint' | 'image' | 'unknown'
  conversions?: Record<string, { conversionType: string; data: any; html: string | null; convertedAt: number }>
}

export type ConversionType = 'invoice' | 'quotation' | 'receipt' | 'purchase' | 'contract' | 'report'

export type UploaderMode = 'upload' | 'create-template' | 'use-template'

export interface UploaderProps {
  mode?: UploaderMode
  docType?: string
  templateId?: string
  onClose?: () => void
  onTemplateCreated?: () => void
}

export interface ConversionResultData {
  data: any
  html: string | null
  fileName: string
  fileId?: string
}

export const ACCEPTED_TYPES: Record<string, UploadedFile['type']> = {
  'application/pdf': 'pdf',
  'application/msword': 'word',
  'application/vnd.openxmlformats-officedocument.wordprocessingml.document': 'word',
  'application/vnd.ms-powerpoint': 'powerpoint',
  'application/vnd.openxmlformats-officedocument.presentationml.presentation': 'powerpoint',
  'image/png': 'image',
  'image/jpeg': 'image',
  'image/webp': 'image',
  'image/svg+xml': 'image',
}

export const FILE_ICONS: Record<UploadedFile['type'], string> = {
  pdf: '📄',
  word: '📝',
  powerpoint: '📊',
  image: '🖼️',
  unknown: '📎',
}

export const FILE_LABELS: Record<UploadedFile['type'], string> = {
  pdf: 'PDF',
  word: 'Word',
  powerpoint: 'PowerPoint',
  image: 'Image',
  unknown: 'File',
}

export const CONVERSION_OPTIONS: { value: ConversionType; label: string; icon: string }[] = [
  { value: 'invoice', label: 'Invoice', icon: '🧾' },
  { value: 'quotation', label: 'Quotation', icon: '📋' },
  { value: 'receipt', label: 'Receipt', icon: '🧾' },
  { value: 'purchase', label: 'Purchase Order', icon: '📝' },
  { value: 'contract', label: 'Contract', icon: '📄' },
]

export function formatFileSize(bytes: number): string {
  if (bytes === 0) return '0 B'
  const k = 1024
  const sizes = ['B', 'KB', 'MB', 'GB']
  const i = Math.floor(Math.log(bytes) / Math.log(k))
  return `${parseFloat((bytes / Math.pow(k, i)).toFixed(1))} ${sizes[i]}`
}
