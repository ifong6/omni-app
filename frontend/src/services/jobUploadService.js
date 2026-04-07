/**
 * Job Upload Service
 * Handles job list upload, confirmation, and retrieval
 */

import { apiConfig } from '../config'

const BACKEND_URL = apiConfig.backend.baseURL

/**
 * Upload a job list file and detect jobs
 * @param {File} file - Job list file (xlsx, pdf, or image)
 * @returns {Promise<{uploadId: string, jobsDetected: number, totalItems: number, jobs: Array}>}
 */
export const uploadJobList = async (file) => {
  const formData = new FormData()
  formData.append('file', file)

  const response = await fetch(`${BACKEND_URL}/api/jobs/upload`, {
    method: 'POST',
    body: formData,
  })

  if (!response.ok) {
    const errorText = await response.text()
    throw new Error(`Upload failed: ${response.status} ${errorText}`)
  }

  const data = await response.json()

  return {
    uploadId: data.upload_id,
    jobsDetected: data.jobs_detected,
    totalItems: data.total_items,
    jobs: data.jobs,
    formatPattern: data.format_pattern,
    detectedPrefix: data.detected_prefix,
    explanation: data.explanation || '',
    segments: data.segments || [],
  }
}

/**
 * Confirm and save the uploaded jobs
 * @param {string} uploadId - Upload session ID
 * @returns {Promise<{success: boolean, jobsCreated: number, totalItems: number}>}
 */
export const confirmJobs = async (uploadId) => {
  const response = await fetch(`${BACKEND_URL}/api/jobs/confirm`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
    },
    body: JSON.stringify({ upload_id: uploadId }),
  })

  if (!response.ok) {
    const errorText = await response.text()
    throw new Error(`Confirm failed: ${response.status} ${errorText}`)
  }

  const data = await response.json()

  if (data.error) {
    throw new Error(data.error)
  }

  return {
    success: data.success,
    jobsCreated: data.jobs_created,
    totalItems: data.total_items
  }
}

/**
 * Get all uploaded jobs
 * @returns {Promise<{jobs: Array, total: number}>}
 */
export const listJobs = async () => {
  const response = await fetch(`${BACKEND_URL}/api/jobs/list`, {
    method: 'GET',
  })

  if (!response.ok) {
    const errorText = await response.text()
    throw new Error(`List jobs failed: ${response.status} ${errorText}`)
  }

  const data = await response.json()

  return {
    jobs: data.jobs || [],
    total: data.total || 0
  }
}

/**
 * Check if a pattern file already exists for the given prefix
 * @param {string} prefix - Job prefix (e.g. "JCP")
 * @returns {Promise<boolean>}
 */
export const checkPatternExists = async (prefix) => {
  try {
    const response = await fetch(`${BACKEND_URL}/api/jobs/pattern-exists/${encodeURIComponent(prefix)}`)
    if (!response.ok) return false
    const data = await response.json()
    return data.exists === true
  } catch {
    return false
  }
}

export default {
  uploadJobList,
  confirmJobs,
  listJobs,
  checkPatternExists
}
