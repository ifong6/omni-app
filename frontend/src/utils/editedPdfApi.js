import apiConfig from '../config/api.config'

export async function saveEditedPdfVersion(documentId, pdfBytes, changes) {
  const pdfBase64 = await new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onloadend = () => {
      const result = reader.result
      if (typeof result === 'string') {
        const base64 = result.split(',')[1] || ''
        resolve(base64)
      } else {
        reject(new Error('Failed to read PDF bytes'))
      }
    }
    reader.onerror = () => reject(new Error('Failed to read PDF bytes'))
    reader.readAsDataURL(new Blob([pdfBytes], { type: 'application/pdf' }))
  })

  const baseUrl = apiConfig.backend.baseURL.replace(/\/+$/, '')

  const response = await fetch(`${baseUrl}/api/documents/${documentId}/edited-pdf`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
    },
    body: JSON.stringify({
      pdf_base64: pdfBase64,
      changes: changes || [],
    }),
  })

  if (!response.ok) {
    const data = await response.json().catch(() => ({}))
    throw new Error(data.error || 'Failed to save edited PDF')
  }

  return response.json()
}

