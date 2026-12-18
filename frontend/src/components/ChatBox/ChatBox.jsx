import { useState, useRef, useEffect } from 'react'
import { useNavigate } from 'react-router-dom'
import { callAgentOrchestrator, sendHumanFeedback, resetSession, getSessionId, checkBackendHealth } from '../../services/agentOrchestratorService'
import { HiPaperAirplane, HiMicrophone, HiPaperClip, HiCog } from 'react-icons/hi'
import { extractQuotationFromAgentOrchestrator } from '../../utils/quotationDataAdapter'

// 🔧 配置开关：仅使用 Agent Orchestrator
const USE_AGENT_ORCHESTRATOR = true

// 仅使用 Agent Orchestrator，不再内置直接 AI Prompt

const ChatBox = ({
  // ----- NEW CODE: Generic Form Handler -----
  // onQuotationGenerated,  // DEPRECATED: Use onFormGenerated instead
  onFormGenerated,
  initialMessage  // Message passed from Home page
  // ----- END NEW CODE -----
}) => {
  const navigate = useNavigate()
  const [messages, setMessages] = useState([])
  const [inputValue, setInputValue] = useState('')
  const [isLoading, setIsLoading] = useState(false)
  const [sessionId] = useState(getSessionId())  // Agent Orchestrator session ID

  // ----- NEW CODE: Interrupt State Tracking (Step 1) -----
  // Persist `isWaitingForFeedback` to localStorage so a page reload mid-flow
  // still routes the user's next reply to /agent/resume-flow instead of
  // /agent/agent-orchestrator (the latter would treat it as a fresh call,
  // exposing intent-classifier misroutes for declarative clarifier replies).
  const feedbackFlagKey = `omni:chat:waitingForFeedback:${sessionId}`

  const [isWaitingForFeedback, _setIsWaitingForFeedback] = useState(() => {
    try {
      return localStorage.getItem(feedbackFlagKey) === 'true'
    } catch {
      return false
    }
  })

  const setIsWaitingForFeedback = (value) => {
    _setIsWaitingForFeedback(value)
    try {
      if (value) localStorage.setItem(feedbackFlagKey, 'true')
      else localStorage.removeItem(feedbackFlagKey)
    } catch {
      // ignore: storage quota / privacy mode
    }
  }

  const [interruptContext, setInterruptContext] = useState(null)           // Store interrupt metadata (optional)
  // ----- END NEW CODE -----

  const messagesEndRef = useRef(null)

  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }


  // ----- NEW CODE: Generic Form Handler -----
  // ---------------------------------------------------------------
  // Helper: Handle Form Generation (Quotation, Invoice, Receipt)
  // ---------------------------------------------------------------
  const handleFormGeneration = (formType, rawData) => {
    if (!rawData) {
      console.warn(`[handleFormGeneration] No data provided for ${formType}`)
      return
    }

    console.log(`📄 Handling ${formType} form generation:`, rawData)

    // Normalize data based on form type
    let normalizedData = rawData
    if (formType === 'quotation') {
      // Use existing quotation adapter if needed
      normalizedData = extractQuotationFromAgentOrchestrator(rawData) || rawData
    }
    // Future: Add normalizers for invoice and receipt
    // if (formType === 'invoice') {
    //   normalizedData = extractInvoiceFromMainFlow(rawData) || rawData
    // }

    // Call parent callback with structured event
    onFormGenerated?.({
      type: formType,        // 'quotation' | 'invoice' | 'receipt'
      data: normalizedData,
      timestamp: new Date(),
      source: 'agent_orchestrator'
    })
  }
  // ----- END NEW CODE -----

  useEffect(() => {
    scrollToBottom()
  }, [messages])

  // 组件加载时检查后端健康状态
  useEffect(() => {
    const checkHealth = async () => {
      const isHealthy = await checkBackendHealth()
      if (!isHealthy) {
        console.warn('⚠️ 后端服务连接失败，请确保服务已启动')
      }
    }
    checkHealth()
  }, [])

  // If we restored isWaitingForFeedback from localStorage after a page reload,
  // surface a system message so the user knows their next reply will resume
  // the interrupted flow (rather than start a fresh request).
  useEffect(() => {
    if (isWaitingForFeedback && messages.length === 0) {
      setMessages([{
        id: Date.now(),
        role: 'assistant',
        content: 'Resuming where we left off — please reply to my last question to continue.',
        timestamp: new Date().toLocaleTimeString('en-US', { hour: '2-digit', minute: '2-digit' }),
      }])
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  // Auto-send initial message from Home page
  useEffect(() => {
    if (initialMessage) {
      setInputValue(initialMessage)
      // Small delay to ensure component is fully mounted
      const timer = setTimeout(() => {
        handleSendWithMessage(initialMessage)
      }, 100)
      return () => clearTimeout(timer)
    }
  }, [initialMessage])

  // Helper function to send a message (used by both handleSend and auto-send)
  const handleSendWithMessage = async (messageText) => {
    if (!messageText.trim()) return

    const userMessage = {
      id: Date.now(),
      role: 'user',
      content: messageText,
      timestamp: new Date().toLocaleTimeString('en-US', { hour: '2-digit', minute: '2-digit' })
    }

    setMessages(prev => [...prev, userMessage])
    setInputValue('')
    setIsLoading(true)

    await processMessage(userMessage)
  }

  const handleSend = async () => {
    await handleSendWithMessage(inputValue)
  }

  const processMessage = async (userMessage) => {

    try {
      if (USE_AGENT_ORCHESTRATOR) {
        // ⭐ 使用 Agent Orchestrator（Multi-Agent 系统）

        // ----- NEW CODE: API Routing Logic (Step 2) -----
        // 🔀 Routing Logic: Decide which API to call
        let result;
        if (isWaitingForFeedback) {
          // 🔄 RESUME MODE: User is providing feedback to interrupted flow
          console.log('🔄 RESUME MODE: Sending feedback to /resume-flow')
          console.log('📝 Session ID:', sessionId)
          console.log('💬 User feedback:', userMessage.content)

          result = await sendHumanFeedback(userMessage.content)
        } else {
          // 🆕 NORMAL MODE: Starting new flow or continuing normal conversation
          console.log('🆕 NORMAL MODE: Calling /agent/agent-orchestrator')
          console.log('📝 Session ID:', sessionId)
          console.log('💬 用户消息:', userMessage.content)

          result = await callAgentOrchestrator(userMessage.content)
        }
        // ----- END NEW CODE -----

        console.log('✅ Agent Orchestrator 响应:', result)

        const aiResponse = {
          id: Date.now() + 1,
          role: 'assistant',
          content: typeof result.message === 'string' ? result.message : JSON.stringify(result.message),
          timestamp: new Date().toLocaleTimeString('en-US', { hour: '2-digit', minute: '2-digit' })
        }
        
        setMessages(prev => [...prev, aiResponse])

        // ----- NEW CODE: Generic Form Handling -----
        // 处理 Human-in-the-Loop 情况
        if (result.needsHumanFeedback) {
          console.log('🤝 需要人工确认')

          if (result.showQuoteForm && result.quotationData) {
            // 显示报价单表单
            console.log('📄 显示报价单表单（Human-in-the-Loop）')
            // if (onQuotationGenerated) {
            //   onQuotationGenerated(result.quotationData)
            // }
            handleFormGeneration('quotation', result.quotationData)
          }
        }

        // 检查是否包含表单数据（报价单、发票、收据等）
        if (result.quotationData) {
          console.log('📄 检测到报价单数据（已转换）', result.quotationData)
          // if (onQuotationGenerated) {
          //   onQuotationGenerated(result.quotationData)
          // }
          handleFormGeneration('quotation', result.quotationData)
        } else if (result.invoiceData) {
          console.log('📄 检测到发票数据', result.invoiceData)
          handleFormGeneration('invoice', result.invoiceData)
        } else if (result.receiptData) {
          console.log('📄 检测到收据数据', result.receiptData)
          handleFormGeneration('receipt', result.receiptData)
        } else if (result.template) {
          // NEW: Handle filled template from finance agent
          console.log('📄 检测到填充模板', result.template)
          const { doc_type, jsx_code, schema, template_name } = result.template
          handleFormGeneration(doc_type, {
            template_name,
            jsx_code,
            schema,
            data: result.data || {},
            source: 'finance_agent_v3'
          })
        } else if (result.data) {
          // 尝试从data中提取报价单数据（向后兼容）
          const extractedQuotation = extractQuotationFromAgentOrchestrator(result.data)
          if (extractedQuotation) {
            console.log('📄 从响应数据中提取报价单', extractedQuotation)
            // if (onQuotationGenerated) {
            //   onQuotationGenerated(extractedQuotation)
            // }
            handleFormGeneration('quotation', extractedQuotation)
          }
        }
        // ----- END NEW CODE -----

        // ----- NEW CODE: Update Interrupt State (Step 3) -----
        // ⚡ Step 3: UPDATE INTERRUPT STATE based on backend response
        if (result.needsHumanFeedback === true) {
          // Backend needs clarification - enter waiting mode
          console.log('⏸️ Entering WAITING mode - next input will resume flow')
          setIsWaitingForFeedback(true)

          // Optionally store interrupt context for debugging
          setInterruptContext({
            timestamp: new Date(),
            lastMessage: result.message,
            source: 'agent_orchestrator'
          })
        } else {
          // Flow completed or no feedback needed - exit waiting mode
          console.log('✅ Exiting WAITING mode - back to normal conversation')
          setIsWaitingForFeedback(false)
          setInterruptContext(null)  // Clear context
        }
        // ----- END NEW CODE -----
      }

    } catch (error) {
      console.error('❌ 调用失败:', error)
      
      // 格式化错误消息，支持多行显示
      let errorContent = `❌ 抱歉，Agent Orchestrator 出现错误：\n\n${error.message}\n\n`
      
      if (error.message.includes('Connection error') || error.message.includes('Worker Agent')) {
        errorContent += `🔧 解决方案：\n`
        errorContent += `1. 确保主服务器已启动（main_server.py - 端口 8000）\n`
        errorContent += `2. 启动 Finance Agent 服务器（finance_agent_server.py - 端口 8001）\n`
        errorContent += `3. 检查后端日志查看详细错误信息\n`
        errorContent += `4. 查看"启动项目说明.md"了解完整启动步骤`
      } else if (error.message.includes('无法连接到后端服务')) {
        errorContent += `🔧 请检查：\n`
        errorContent += `1. 后端服务是否已启动（http://localhost:8000）\n`
        errorContent += `2. 访问 http://localhost:8000/docs 确认服务正常\n`
        errorContent += `3. 检查防火墙设置`
      } else {
        errorContent += `🔧 请检查：\n`
        errorContent += `1. 后端服务是否正常运行\n`
        errorContent += `2. 网络连接是否正常\n`
        errorContent += `3. 查看浏览器控制台和后端日志获取详细信息`
      }
      
      const errorMessage = {
        id: Date.now() + 1,
        role: 'assistant',
        content: errorContent,
        timestamp: new Date().toLocaleTimeString('en-US', { hour: '2-digit', minute: '2-digit' })
      }
      
      setMessages(prev => [...prev, errorMessage])
    } finally {
      setIsLoading(false)
    }
  }

  // 报价单生成与信息提取已由 Agent Orchestrator 后端处理

  const handleKeyPress = (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      handleSend()
    }
  }

  return (
    <div className="flex flex-col h-full bg-white">
      {/* Header */}
      <div className="flex items-center justify-between px-6 py-4 border-b border-gray-100 bg-white">
        <div className="flex items-center gap-3">
          <div className="w-10 h-10 bg-btn-brand rounded-xl flex items-center justify-center shadow-lg shadow-purple-500/20">
            <span className="text-white font-bold text-lg">O</span>
          </div>
          <div>
            <h1 className="text-lg font-semibold text-gray-900 tracking-tight">Omnigence AI</h1>
            <p className="text-xs text-gray-500 flex items-center gap-1.5">
              <span className="w-1.5 h-1.5 bg-green-500 rounded-full animate-pulse"></span>
              Online
            </p>
          </div>
        </div>
        <button
          onClick={() => navigate('/settings')}
          className="p-2 rounded-lg text-gray-400 hover:text-gray-600 hover:bg-gray-100 transition-colors"
          title="Settings"
        >
          <HiCog className="text-xl" />
        </button>
      </div>

      {/* Messages Area */}
      <div className="flex-1 overflow-y-auto py-8 px-4 md:px-16 lg:px-32 xl:px-48 space-y-6 bg-gray-50/50">
        {messages.map((message) => (
          <div
            key={message.id}
            className={`flex ${message.role === 'user' ? 'justify-end' : 'justify-start'}`}
          >
            <div className={`max-w-[75%] ${message.role === 'user' ? 'order-2' : 'order-1'}`}>
              <div className="flex items-start gap-3">
                {message.role === 'assistant' && (
                  <div className="w-8 h-8 bg-btn-brand rounded-xl flex items-center justify-center flex-shrink-0 shadow-lg shadow-purple-500/20">
                    <span className="text-white text-sm font-semibold">O</span>
                  </div>
                )}
                <div className="flex-1">
                  <div
                    className={`text-[15px] leading-relaxed font-normal ${
                      message.role === 'user'
                        ? 'px-4 py-3 bg-purple-600 text-white font-medium rounded-2xl rounded-br-md shadow-md'
                        : 'text-gray-800'
                    }`}
                  >
                    <p className="whitespace-pre-wrap">{message.content}</p>
                  </div>
                  <div className="text-[11px] text-gray-400 mt-1.5 px-1">{message.timestamp}</div>
                </div>
              </div>
            </div>
          </div>
        ))}
        {isLoading && (
          <div className="flex justify-start">
            <div className="flex items-start gap-3">
              <div className="w-8 h-8 bg-btn-brand rounded-xl flex items-center justify-center flex-shrink-0 shadow-lg shadow-purple-500/20">
                <span className="text-white text-sm font-semibold">O</span>
              </div>
              <div className="flex items-center gap-1.5 px-4 py-3 bg-gray-100 rounded-2xl rounded-bl-md">
                <div className="w-2 h-2 bg-purple-500 rounded-full animate-bounce"></div>
                <div className="w-2 h-2 bg-purple-500 rounded-full animate-bounce" style={{ animationDelay: '0.15s' }}></div>
                <div className="w-2 h-2 bg-purple-500 rounded-full animate-bounce" style={{ animationDelay: '0.3s' }}></div>
              </div>
            </div>
          </div>
        )}
        <div ref={messagesEndRef} />
      </div>

      {/* Input Area */}
      <div className="py-4 px-4 md:px-16 lg:px-32 xl:px-48 border-t border-gray-100 bg-white">
        {/* Input container */}
        <div className="relative bg-white rounded-2xl transition-all duration-300 ease-apple border border-gray-300">
          <input
            type="text"
            value={inputValue}
            onChange={(e) => setInputValue(e.target.value)}
            onKeyPress={handleKeyPress}
            placeholder="Ask Omnigence AI"
            className="w-full px-5 py-4 bg-transparent border-0 text-[15px] text-gray-800 placeholder-gray-400 tracking-wide focus:outline-none"
          />

          {/* Action buttons */}
          <div className="absolute right-3 top-1/2 transform -translate-y-1/2 flex items-center gap-1">
            <button
              className="p-2 rounded-lg text-gray-400 hover:text-gray-600 hover:bg-gray-200 transition-all duration-200"
              title="Attach file"
            >
              <HiPaperClip className="text-lg" />
            </button>
            <button
              className="p-2 rounded-lg text-gray-400 hover:text-gray-600 hover:bg-gray-200 transition-all duration-200"
              title="Voice input"
            >
              <HiMicrophone className="text-lg" />
            </button>
            <button
              onClick={handleSend}
              disabled={isLoading || !inputValue.trim()}
              className={`p-2.5 rounded-xl transition-all duration-300 ease-apple ml-1 ${
                inputValue.trim() && !isLoading
                  ? 'bg-[#E3E8F8] hover:bg-[#D4DBF0] text-gray-700'
                  : 'bg-gray-100 text-gray-300 cursor-not-allowed'
              }`}
              title="Send message"
            >
              <HiPaperAirplane className="text-lg transform rotate-90" />
            </button>
          </div>
        </div>
      </div>
    </div>
  )
}

export default ChatBox
