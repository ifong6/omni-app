/**
 * API配置文件
 * 集中管理所有API相关的配置
 */

// 从环境变量读取配置（Vite使用import.meta.env）
const getEnvConfig = () => ({
  // 后端API配置（Agent Orchestrator）
  // 支持从环境变量读取，如果没有则使用默认值
  BACKEND_API_URL: import.meta.env.VITE_BACKEND_API_URL || 'http://127.0.0.1:8000',

  // 其他API配置
  TIMEOUT: 999999999, // 无超时限制 (仅用于调试!)
})

// API配置对象
export const apiConfig = {
  // 后端API配置
  backend: {
    baseURL: getEnvConfig().BACKEND_API_URL,
    timeout: getEnvConfig().TIMEOUT,

    // API端点
    endpoints: {
      callAgentOrchestrator: '/agent/agent-orchestrator', // 主工作流
      callReconciliation: '/agent/reconciliation',        // 对账引擎
      // ----- NEW CODE: Resume Flow Endpoint -----
      resumeAgentOrchestrator: '/agent/resume-flow', // 恢复中断的流程（专用路由，便于日志区分 fresh vs resume）
      resumeFinanceDirect: '/agent/finance/resume', // 恢复 finance-direct（pendingIntent）流程的中断
      quickActions: '/agent/quick-actions',
      // ----- END NEW CODE -----
      quotations: '/quotations',
      search: '/quotations/search',
      save: '/quotations/save',
      delete: '/quotations/delete',
      dashboardJobs: '/agent/dashboard/jobs',
      dashboardJobDetail: '/agent/dashboard/jobs',
      dashboardQuotations: '/agent/dashboard/quotations',
      dashboardSummary: '/agent/dashboard/summary',
    }
  },

  // Voice Agent API配置
  voiceAgent: {
    baseURL: import.meta.env.VITE_VOICE_AGENT_URL || 'http://127.0.0.1:8010',
    endpoints: {
      audioTurn: '/voice-agent/audio-turn',
      turn: '/voice-agent/turn',
      clearSession: '/voice-agent/session/clear',
      health: '/health',
    },
  },

  // 请求头配置
  headers: {
    'Content-Type': 'application/json',
  }
}

export default apiConfig
