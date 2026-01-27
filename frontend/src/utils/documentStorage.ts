/**
 * Document Storage Utility
 * Persists autofilled documents using IndexedDB
 */

export interface SavedDocument {
  id: string
  templateId: string
  templateName: string
  docType: string
  fileName: string
  fieldValues: Record<string, any>
  lineItems: any[]
  html: string | null
  savedAt: number
  updatedAt: number
}

const DB_NAME = 'SavedDocumentsDB'
const STORE_NAME = 'savedDocuments'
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
        const store = database.createObjectStore(STORE_NAME, { keyPath: 'id' })
        store.createIndex('templateId', 'templateId', { unique: false })
        store.createIndex('docType', 'docType', { unique: false })
        store.createIndex('savedAt', 'savedAt', { unique: false })
      }
    }
  })
}

/**
 * Generate unique ID
 */
function generateId(): string {
  return `doc_${Date.now()}_${Math.random().toString(36).substr(2, 9)}`
}

/**
 * Save a document
 */
export async function saveDocument(
  document: Omit<SavedDocument, 'id' | 'savedAt' | 'updatedAt'>
): Promise<SavedDocument> {
  const database = await initDB()
  
  const now = Date.now()
  const savedDoc: SavedDocument = {
    ...document,
    id: generateId(),
    savedAt: now,
    updatedAt: now,
  }

  return new Promise((resolve, reject) => {
    const transaction = database.transaction([STORE_NAME], 'readwrite')
    const store = transaction.objectStore(STORE_NAME)
    const request = store.add(savedDoc)

    request.onsuccess = () => resolve(savedDoc)
    request.onerror = () => reject(new Error('Failed to save document'))
  })
}

/**
 * Update a document
 */
export async function updateDocument(
  id: string,
  updates: Partial<Omit<SavedDocument, 'id' | 'savedAt'>>
): Promise<SavedDocument> {
  const database = await initDB()

  return new Promise((resolve, reject) => {
    const transaction = database.transaction([STORE_NAME], 'readwrite')
    const store = transaction.objectStore(STORE_NAME)
    const getRequest = store.get(id)

    getRequest.onsuccess = () => {
      const doc = getRequest.result
      if (!doc) {
        reject(new Error('Document not found'))
        return
      }

      const updatedDoc: SavedDocument = {
        ...doc,
        ...updates,
        updatedAt: Date.now(),
      }

      const putRequest = store.put(updatedDoc)
      putRequest.onsuccess = () => resolve(updatedDoc)
      putRequest.onerror = () => reject(new Error('Failed to update document'))
    }

    getRequest.onerror = () => reject(new Error('Failed to get document'))
  })
}

/**
 * Get a single document by ID
 */
export async function getDocument(id: string): Promise<SavedDocument | null> {
  const database = await initDB()

  return new Promise((resolve, reject) => {
    const transaction = database.transaction([STORE_NAME], 'readonly')
    const store = transaction.objectStore(STORE_NAME)
    const request = store.get(id)

    request.onsuccess = () => resolve(request.result || null)
    request.onerror = () => reject(new Error('Failed to get document'))
  })
}

/**
 * Load all saved documents
 */
export async function loadAllDocuments(): Promise<SavedDocument[]> {
  const database = await initDB()

  return new Promise((resolve, reject) => {
    const transaction = database.transaction([STORE_NAME], 'readonly')
    const store = transaction.objectStore(STORE_NAME)
    const request = store.getAll()

    request.onsuccess = () => {
      // Sort by savedAt descending (newest first)
      const docs = request.result.sort((a: SavedDocument, b: SavedDocument) => b.savedAt - a.savedAt)
      resolve(docs)
    }

    request.onerror = () => reject(new Error('Failed to load documents'))
  })
}

/**
 * Load documents by template ID
 */
export async function loadDocumentsByTemplate(templateId: string): Promise<SavedDocument[]> {
  const database = await initDB()

  return new Promise((resolve, reject) => {
    const transaction = database.transaction([STORE_NAME], 'readonly')
    const store = transaction.objectStore(STORE_NAME)
    const index = store.index('templateId')
    const request = index.getAll(templateId)

    request.onsuccess = () => {
      const docs = request.result.sort((a: SavedDocument, b: SavedDocument) => b.savedAt - a.savedAt)
      resolve(docs)
    }

    request.onerror = () => reject(new Error('Failed to load documents'))
  })
}

/**
 * Load documents by doc type
 */
export async function loadDocumentsByType(docType: string): Promise<SavedDocument[]> {
  const database = await initDB()

  return new Promise((resolve, reject) => {
    const transaction = database.transaction([STORE_NAME], 'readonly')
    const store = transaction.objectStore(STORE_NAME)
    const index = store.index('docType')
    const request = index.getAll(docType)

    request.onsuccess = () => {
      const docs = request.result.sort((a: SavedDocument, b: SavedDocument) => b.savedAt - a.savedAt)
      resolve(docs)
    }

    request.onerror = () => reject(new Error('Failed to load documents'))
  })
}

/**
 * Delete a document
 */
export async function deleteDocument(id: string): Promise<void> {
  const database = await initDB()

  return new Promise((resolve, reject) => {
    const transaction = database.transaction([STORE_NAME], 'readwrite')
    const store = transaction.objectStore(STORE_NAME)
    const request = store.delete(id)

    request.onsuccess = () => resolve()
    request.onerror = () => reject(new Error('Failed to delete document'))
  })
}

/**
 * Clear all documents
 */
export async function clearAllDocuments(): Promise<void> {
  const database = await initDB()

  return new Promise((resolve, reject) => {
    const transaction = database.transaction([STORE_NAME], 'readwrite')
    const store = transaction.objectStore(STORE_NAME)
    const request = store.clear()

    request.onsuccess = () => resolve()
    request.onerror = () => reject(new Error('Failed to clear documents'))
  })
}

/**
 * Get document count
 */
export async function getDocumentCount(): Promise<number> {
  const database = await initDB()

  return new Promise((resolve, reject) => {
    const transaction = database.transaction([STORE_NAME], 'readonly')
    const store = transaction.objectStore(STORE_NAME)
    const request = store.count()

    request.onsuccess = () => resolve(request.result)
    request.onerror = () => reject(new Error('Failed to count documents'))
  })
}
