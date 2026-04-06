/**
 * Job Store - localStorage wrapper for uploaded jobs
 */

const STORAGE_KEY = 'uploaded-jobs'

/**
 * Save jobs to localStorage
 * @param {Array} jobs - Array of job objects
 */
export const saveJobs = (jobs) => {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(jobs))
  } catch (error) {
    console.error('Failed to save jobs to localStorage:', error)
  }
}

/**
 * Get jobs from localStorage
 * @returns {Array} Array of job objects
 */
export const getJobs = () => {
  try {
    const stored = localStorage.getItem(STORAGE_KEY)
    return stored ? JSON.parse(stored) : []
  } catch (error) {
    console.error('Failed to load jobs from localStorage:', error)
    return []
  }
}

/**
 * Clear all jobs from localStorage
 */
export const clear = () => {
  try {
    localStorage.removeItem(STORAGE_KEY)
  } catch (error) {
    console.error('Failed to clear jobs from localStorage:', error)
  }
}

export default {
  saveJobs,
  getJobs,
  clear
}
