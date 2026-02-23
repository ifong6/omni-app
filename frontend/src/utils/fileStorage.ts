/**
 * File Storage Utility
 * Persists uploaded files using IndexedDB so they survive page refreshes
 */

interface StoredFileMetadata {
  id: string
  name: string
  size: number
  type: string
  fileType: 'pdf' | 'word' | 'powerpoint' | 'image' | 'unknown'
  uploadedAt: number
}

export interface ConversionResult {
  conversionType: string
  data: any
  html: string | null
  convertedAt: number
}

const DB_NAME = 'DocumentUploaderDB'
const STORE_NAME = 'uploadedFiles'
const DB_VERSION = 1

let db: IDBDatabase | null = null

/**
 * Initialize IndexedDB
 */
function initDB(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    if (db) {
      resolve(db)
      return
    }

    const request = indexedDB.open(DB_NAME, DB_VERSION)

    request.onerror = () => {
      reject(new Error('Failed to open IndexedDB'))
    }

    request.onsuccess = () => {
      db = request.result
      resolve(db)
    }

    request.onupgradeneeded = (event) => {
      const database = (event.target as IDBOpenDBRequest).result
      if (!database.objectStoreNames.contains(STORE_NAME)) {
        database.createObjectStore(STORE_NAME, { keyPath: 'id' })
      }
    }
  })
}

/**
 * Convert File to ArrayBuffer for storage
 */
function fileToArrayBuffer(file: File): Promise<ArrayBuffer> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onload = () => resolve(reader.result as ArrayBuffer)
    reader.onerror = reject
    reader.readAsArrayBuffer(file)
  })
}

/**
 * ArrayBuffer to File conversion
 */
function arrayBufferToFile(
  buffer: ArrayBuffer,
  metadata: StoredFileMetadata
): File {
  const blob = new Blob([buffer], { type: metadata.type })
  return new File([blob], metadata.name, { type: metadata.type })
}

/**
 * Save a file to IndexedDB
 */
export async function saveFile(
  id: string,
  file: File,
  fileType: 'pdf' | 'word' | 'powerpoint' | 'image' | 'unknown'
): Promise<void> {
  const database = await initDB()
  const buffer = await fileToArrayBuffer(file)

  const metadata: StoredFileMetadata = {
    id,
    name: file.name,
    size: file.size,
    type: file.type,
    fileType,
    uploadedAt: Date.now(),
  }

  return new Promise((resolve, reject) => {
    const transaction = database.transaction([STORE_NAME], 'readwrite')
    const store = transaction.objectStore(STORE_NAME)

    const data = {
      id,
      metadata,
      buffer,
      conversions: {} as Record<string, ConversionResult>, // Store conversion results by type
    }

    const request = store.put(data)
    request.onsuccess = () => resolve()
    request.onerror = () => reject(new Error('Failed to save file'))
  })
}

/**
 * Load all files from IndexedDB
 */
export async function loadAllFiles(): Promise<
  Array<{ id: string; file: File; type: 'pdf' | 'word' | 'powerpoint' | 'image' | 'unknown'; conversions?: Record<string, ConversionResult> }>
> {
  const database = await initDB()

  return new Promise((resolve, reject) => {
    const transaction = database.transaction([STORE_NAME], 'readonly')
    const store = transaction.objectStore(STORE_NAME)
    const request = store.getAll()

    request.onsuccess = () => {
      const results = request.result
      const files = results.map((item: any) => ({
        id: item.metadata.id,
        file: arrayBufferToFile(item.buffer, item.metadata),
        type: item.metadata.fileType,
        conversions: item.conversions || {}, // Include conversion results
      }))
      resolve(files)
    }

    request.onerror = () => reject(new Error('Failed to load files'))
  })
}

/**
 * Delete a file from IndexedDB
 */
export async function deleteFile(id: string): Promise<void> {
  const database = await initDB()

  return new Promise((resolve, reject) => {
    const transaction = database.transaction([STORE_NAME], 'readwrite')
    const store = transaction.objectStore(STORE_NAME)
    const request = store.delete(id)

    request.onsuccess = () => resolve()
    request.onerror = () => reject(new Error('Failed to delete file'))
  })
}

/**
 * Clear all files from IndexedDB
 */
export async function clearAllFiles(): Promise<void> {
  const database = await initDB()

  return new Promise((resolve, reject) => {
    const transaction = database.transaction([STORE_NAME], 'readwrite')
    const store = transaction.objectStore(STORE_NAME)
    const request = store.clear()

    request.onsuccess = () => resolve()
    request.onerror = () => reject(new Error('Failed to clear files'))
  })
}

/**
 * Get storage usage information
 */
export async function getStorageInfo(): Promise<{
  fileCount: number
  totalSize: number
}> {
  const database = await initDB()

  return new Promise((resolve, reject) => {
    const transaction = database.transaction([STORE_NAME], 'readonly')
    const store = transaction.objectStore(STORE_NAME)
    const request = store.getAll()

    request.onsuccess = () => {
      const results = request.result
      const totalSize = results.reduce(
        (sum: number, item: any) => sum + (item.metadata?.size || 0),
        0
      )
      resolve({
        fileCount: results.length,
        totalSize,
      })
    }

    request.onerror = () => reject(new Error('Failed to get storage info'))
  })
}

/**
 * Save conversion result for a file
 */
export async function saveConversionResult(
  fileId: string,
  conversionType: string,
  data: any,
  html: string | null
): Promise<void> {
  const database = await initDB()

  return new Promise((resolve, reject) => {
    const transaction = database.transaction([STORE_NAME], 'readwrite')
    const store = transaction.objectStore(STORE_NAME)
    const request = store.get(fileId)

    request.onsuccess = () => {
      const item = request.result
      if (!item) {
        reject(new Error('File not found'))
        return
      }

      // Update conversions
      if (!item.conversions) {
        item.conversions = {}
      }

      item.conversions[conversionType] = {
        conversionType,
        data,
        html,
        convertedAt: Date.now(),
      }

      const updateRequest = store.put(item)
      updateRequest.onsuccess = () => resolve()
      updateRequest.onerror = () => reject(new Error('Failed to save conversion result'))
    }

    request.onerror = () => reject(new Error('Failed to get file'))
  })
}

/**
 * Get conversion result for a file
 */
export async function getConversionResult(
  fileId: string,
  conversionType: string
): Promise<ConversionResult | null> {
  const database = await initDB()

  return new Promise((resolve, reject) => {
    const transaction = database.transaction([STORE_NAME], 'readonly')
    const store = transaction.objectStore(STORE_NAME)
    const request = store.get(fileId)

    request.onsuccess = () => {
      const item = request.result
      if (!item || !item.conversions) {
        resolve(null)
        return
      }

      const conversion = item.conversions[conversionType]
      resolve(conversion || null)
    }

    request.onerror = () => reject(new Error('Failed to get file'))
  })
}
