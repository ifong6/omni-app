import { useState, useEffect, useRef } from "react";
import { uploadJobList, confirmJobs, checkPatternExists } from "../services/jobUploadService";
import { fetchWorkspaceStatus, applyWorkspaceStatus } from "../services/workspaceService";
import { saveJobs, clear as clearJobs } from "../services/jobStore";
import Uploader from "./Uploader/Uploader";
import NumberingConfirmationModal from "./NumberingConfirmationModal";
import TemplatePipelineOverlay from "./TemplatePipelineOverlay";
import JobUploadProgress from "./JobUploadProgress";
import Toast from "./Toast";
import { useAuth } from "../auth/AuthContext";

const FLASK_API_BASE_URL = import.meta.env.VITE_FLASK_API_BASE_URL || 'http://localhost:5001';
const TEMPLATE_DOC_TYPES = ['quotation', 'invoice', 'receipt'];

function useFontAwesome() {
  useEffect(() => {
    if (!document.querySelector('link[href*="font-awesome"]')) {
      const link = document.createElement("link");
      link.rel = "stylesheet";
      link.href = "https://cdnjs.cloudflare.com/ajax/libs/font-awesome/5.15.4/css/all.min.css";
      document.head.appendChild(link);
    }
  }, []);
}

/**
 * Extract numbering pattern from detected jobs
 * Uses template pipeline format matching NumberingRule.format_pattern
 *
 * Pattern variables:
 * - {year:Nd} - Year with N-digit padding
 * - {job:Nd} - Job/project number with N-digit padding
 * - {item:Nd} - Item number within job with N-digit padding
 * - {sequence:Nd} - Generic sequence number with N-digit padding
 * - {month:2d} - Month (if applicable)
 *
 * @param {Array} jobs - Detected jobs from backend
 * @returns {string} Pattern like "JICP-{year:2d}-{job:2d}-{item:1d}"
 */
const SETUP_ITEMS = [
  {
    id: "job_registry",
    icon: "fas fa-clipboard-list",
    label: "Job / Project Registry",
    labelZh: "工程編號登記",
    description: "Upload examples and we'll learn your numbering system",
    settings: [
      { type: "upload", label: "Upload job list", description: "xlsx, pdf, or image of your job list", status: "pending", summary: null, error: null, fileInfo: null },
      { type: "checkpoint", label: "Auto-detect patterns", description: "Required before AI can generate documents", status: "pending" },
    ],
  },
  {
    id: "quotation",
    icon: "fas fa-file-invoice",
    label: "Quotation",
    labelZh: "報價單",
    description: "Teach us your quotation format so we can generate them",
    settings: [
      { type: "upload", label: "Upload quotation template", description: "Your existing quotation PDF or Word doc", status: "pending", summary: null, error: null, fileInfo: null, minSuggested: 3, uploadCount: 0 },
      { type: "checkpoint", label: "Auto-numbering", description: "Detected from template schema", status: "pending" },
      { type: "checkpoint", label: "Currency", description: "Detected from template schema", status: "pending" },
    ],
  },
  {
    id: "invoice",
    icon: "fas fa-file-invoice-dollar",
    label: "Invoice",
    labelZh: "發票",
    description: "Set up your invoice template and payment workflow",
    settings: [
      { type: "upload", label: "Upload invoice template", description: "Your existing invoice format", status: "pending", summary: null, error: null, fileInfo: null, minSuggested: 3, uploadCount: 0 },
    ],
  },
  {
    id: "receipt",
    icon: "fas fa-receipt",
    label: "Receipt",
    labelZh: "收據",
    description: "Configure how receipts are issued and recorded",
    settings: [
      { type: "upload", label: "Upload receipt template", description: "Your existing receipt format", status: "pending", summary: null, error: null, fileInfo: null, minSuggested: 3, uploadCount: 0 },
      { type: "toggle", label: "Auto-generate on payment", description: "Create receipt when payment is recorded", enabled: true },
    ],
  },
  {
    id: "bankbook",
    icon: "fas fa-university",
    label: "Bankbook",
    labelZh: "銀行簿",
    description: "Connect your bank format for automatic matching",
    settings: [
      { type: "select", label: "Bank", description: "Primary bank account", options: ["BNU", "ICBC", "BOC", "BCA", "Other"], selected: "BNU" },
      { type: "toggle", label: "Auto-match transactions", description: "Match bank entries to invoices/receipts", enabled: false },
      { type: "upload", label: "Upload bankbook sample", description: "A recent bank statement for format detection", status: "pending", summary: null, error: null, fileInfo: null },
    ],
  },
  {
    id: "expenditure_revenue",
    icon: "fas fa-balance-scale",
    label: "Expenditure & Revenue",
    labelZh: "收支記錄",
    description: "Define your categories and how you track money in/out",
    settings: [
      { type: "select", label: "Fiscal year start", description: "When does your financial year begin?", options: ["January", "April", "July"], selected: "January" },
      { type: "toggle", label: "Auto-categorize", description: "LLM categorizes transactions automatically", enabled: true },
      { type: "upload", label: "Upload chart of accounts", description: "Your existing account categories (optional)", status: "pending", summary: null, error: null, fileInfo: null },
    ],
  },
];

/**
 * Calculate progress percentage for a setup item based on its settings
 * @param {Array} settings - Array of setting objects
 * @returns {number} Progress percentage (0-100)
 */
function calculateItemProgress(settings) {
  if (!settings || settings.length === 0) return 0;

  // Filter settings that count toward progress
  const countableSettings = settings.filter(setting =>
    setting.type === 'upload' || setting.type === 'checkpoint'
  );

  if (countableSettings.length === 0) return 0;

  // Count completed settings
  const completedSettings = countableSettings.filter(setting =>
    setting.status === 'done'
  );

  // Calculate percentage
  const progress = Math.round((completedSettings.length / countableSettings.length) * 100);
  return progress;
}

/**
 * Save progress to localStorage
 * @param {Array} items - Array of setup items with settings
 */
function saveProgress(items) {
  const data = {
    version: "1.0",
    lastUpdated: new Date().toISOString(),
    items: {}
  };

  items.forEach(item => {
    data.items[item.id] = {
      settings: {}
    };
    item.settings.forEach((setting, index) => {
      const key = setting.label.toLowerCase().replace(/\s+/g, '_');
      if (setting.type === 'upload') {
        data.items[item.id].settings[key] = {
          status: setting.status,
          summary: setting.summary,
          error: setting.error,
          fileInfo: setting.fileInfo,
          uploadCount: setting.uploadCount,
        };
      } else if (setting.type === 'checkpoint') {
        data.items[item.id].settings[key] = {
          status: setting.status,
          summary: setting.summary
        };
      } else if (setting.type === 'toggle') {
        data.items[item.id].settings[key] = { enabled: setting.enabled };
      } else if (setting.type === 'select') {
        data.items[item.id].settings[key] = { selected: setting.selected };
      }
    });
  });

  localStorage.setItem('workspace-setup-progress', JSON.stringify(data));

  // Dispatch event to notify other components (like Sidebar)
  window.dispatchEvent(new Event('workspaceProgressUpdated'));
}

/**
 * Load progress from localStorage
 * @returns {Object|null} Stored progress data or null
 */
function loadProgress() {
  try {
    const stored = localStorage.getItem('workspace-setup-progress');
    if (!stored) return null;

    const data = JSON.parse(stored);
    if (data.version !== "1.0") return null;

    return data;
  } catch (error) {
    console.error('Failed to load progress:', error);
    return null;
  }
}

/**
 * Update a specific setting's status
 * @param {string} itemId - ID of the setup item
 * @param {string} settingKey - Key of the setting
 * @param {string} newStatus - New status value
 */
function updateSettingStatus(itemId, settingKey, newStatus) {
  const data = loadProgress() || { version: "1.0", lastUpdated: new Date().toISOString(), items: {} };

  if (!data.items[itemId]) {
    data.items[itemId] = { settings: {} };
  }

  data.items[itemId].settings[settingKey] = { status: newStatus };
  data.lastUpdated = new Date().toISOString();

  localStorage.setItem('workspace-setup-progress', JSON.stringify(data));
}

function ProgressBar({ value, size = "md" }) {
  const h = size === "sm" ? "3px" : "6px";
  return (
    <div
      style={{
        width: "100%",
        height: h,
        background: "rgba(120,120,110,0.12)",
        borderRadius: "3px",
        overflow: "hidden",
      }}
    >
      <div
        style={{
          width: `${value}%`,
          height: "100%",
          background:
            value === 100
              ? "#3d8c62"
              : value > 0
              ? "#3b6ade"
              : "transparent",
          borderRadius: "3px",
          transition: "width 0.5s cubic-bezier(0.22, 1, 0.36, 1)",
        }}
      />
    </div>
  );
}

function StatusPill({ status }) {
  const map = {
    done: { bg: "#e6f4ec", color: "#276842", text: "Done" },
    pending: { bg: "#f0eeeb", color: "#6b6960", text: "Pending" },
  };
  const s = map[status] || map.pending;
  return (
    <span
      style={{
        fontSize: "11px",
        fontWeight: 500,
        padding: "2px 8px",
        borderRadius: "4px",
        background: s.bg,
        color: s.color,
        letterSpacing: "0.01em",
      }}
    >
      {s.text}
    </span>
  );
}

function SettingRow({ setting, onUpload, onRetry, onReupload }) {
  const [toggled, setToggled] = useState(setting.enabled);
  const [selected, setSelected] = useState(setting.selected);

  const labelColor = "#2c2b28";
  const descColor = "#888780";
  const cardBg = "rgba(0,0,0,0.02)";
  const borderColor = "rgba(0,0,0,0.06)";

  const hasDoneSummary = setting.status === "done" && setting.summary &&
    (setting.type === "checkpoint" || setting.type === "upload");

  return (
    <div
      style={{
        padding: "12px 16px",
        background: cardBg,
        borderRadius: "8px",
        border: `1px solid ${borderColor}`,
        display: "flex",
        alignItems: hasDoneSummary ? "flex-start" : "center",
        justifyContent: "space-between",
        gap: hasDoneSummary ? "8px 12px" : "12px",
        flexWrap: hasDoneSummary ? "wrap" : "nowrap",
      }}
    >
      <div style={{ flex: 1, minWidth: 0 }}>
        <div
          style={{
            fontSize: "13px",
            fontWeight: 500,
            color: labelColor,
            marginBottom: "2px",
          }}
        >
          {setting.label}
        </div>
        {setting.description && (
          <div style={{ fontSize: "12px", color: descColor }}>
            {setting.description}
          </div>
        )}
      </div>

      {setting.type === "toggle" && (
        <button
          onClick={() => setToggled(!toggled)}
          style={{
            width: "36px",
            height: "20px",
            borderRadius: "10px",
            border: "none",
            background: toggled ? "#3b6ade" : "#ccc",
            position: "relative",
            cursor: "pointer",
            flexShrink: 0,
            transition: "background 0.2s",
          }}
        >
          <span
            style={{
              position: "absolute",
              top: "2px",
              left: toggled ? "18px" : "2px",
              width: "16px",
              height: "16px",
              borderRadius: "50%",
              background: "#fff",
              transition: "left 0.2s cubic-bezier(0.22, 1, 0.36, 1)",
              boxShadow: "0 1px 3px rgba(0,0,0,0.15)",
            }}
          />
        </button>
      )}

      {setting.type === "select" && (
        <select
          value={selected}
          onChange={(e) => setSelected(e.target.value)}
          style={{
            fontSize: "12px",
            padding: "4px 8px",
            borderRadius: "6px",
            border: `1px solid ${borderColor}`,
            background: "#fff",
            color: labelColor,
            cursor: "pointer",
            outline: "none",
            flexShrink: 0,
          }}
        >
          {setting.options.map((o) => (
            <option key={o} value={o}>
              {o}
            </option>
          ))}
        </select>
      )}

      {setting.type === "upload" && (
        <>
          {(setting.status === "pending" || setting.status === "uploading" || setting.status === "processing") && (
            <button
              onClick={() => onUpload && onUpload(setting)}
              style={{
                background: "#3b6ade",
                color: "white",
                padding: "6px 14px",
                borderRadius: "6px",
                fontSize: "12px",
                fontWeight: 500,
                border: "none",
                cursor: "pointer",
                flexShrink: 0,
              }}
            >
              Upload
            </button>
          )}

          {setting.status === "done" && (
            <>
              <div style={{
                display: "flex",
                alignItems: "center",
                gap: "8px",
                flexShrink: 0,
              }}>
                {setting.minSuggested ? (
                  <span style={{
                    fontSize: "12px",
                    fontWeight: 600,
                    color: (setting.uploadCount || 0) >= setting.minSuggested ? "#3d8c62" : "#e8a83e",
                  }}>
                    {setting.uploadCount || 0}/{setting.minSuggested}
                  </span>
                ) : (
                  <div style={{
                    width: "16px",
                    height: "16px",
                    borderRadius: "50%",
                    background: "#3d8c62",
                    display: "flex",
                    alignItems: "center",
                    justifyContent: "center",
                  }}>
                    <svg width="10" height="10" viewBox="0 0 10 10" fill="none">
                      <path d="M2 5L4 7L8 3" stroke="#fff" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round"/>
                    </svg>
                  </div>
                )}
                <button
                  onClick={() => onReupload && onReupload(setting)}
                  style={{
                    background: "transparent",
                    color: "#888780",
                    padding: "6px 14px",
                    borderRadius: "6px",
                    fontSize: "12px",
                    fontWeight: 500,
                    border: "1px solid rgba(0,0,0,0.08)",
                    cursor: "pointer",
                  }}
                >
                  {setting.minSuggested ? "Upload more" : "Re-upload"}
                </button>
              </div>
              {setting.summary && (
                <code style={{
                  width: "100%",
                  fontSize: "12px",
                  fontWeight: 600,
                  color: "#3d8c62",
                  fontFamily: "'SF Mono', 'Fira Code', monospace",
                  letterSpacing: "0.03em",
                  background: "rgba(61,140,98,0.06)",
                  padding: "6px 10px",
                  borderRadius: "6px",
                }}>
                  {setting.summary}
                </code>
              )}
            </>
          )}

          {setting.status === "error" && (
            <div style={{
              display: "flex",
              alignItems: "center",
              gap: "8px",
              flexShrink: 0,
            }}>
              <i className="fas fa-exclamation-circle" style={{ color: "#ef4444", fontSize: "14px" }} />
              <span style={{ fontSize: "12px", color: "#ef4444", maxWidth: "200px" }}>
                {setting.error || "Upload failed"}
              </span>
              <button
                onClick={() => onRetry && onRetry(setting)}
                style={{
                  background: "transparent",
                  color: "#ef4444",
                  padding: "6px 14px",
                  borderRadius: "6px",
                  fontSize: "12px",
                  fontWeight: 500,
                  border: "1px solid #ef4444",
                  cursor: "pointer",
                }}
              >
                Retry
              </button>
            </div>
          )}
        </>
      )}

      {setting.type === "checkpoint" && (
        setting.status === "done" ? (
          <>
            <div style={{
              width: "20px", height: "20px", borderRadius: "50%",
              background: "#3d8c62", display: "flex", alignItems: "center", justifyContent: "center", flexShrink: 0,
            }}>
              <svg width="12" height="12" viewBox="0 0 12 12" fill="none">
                <path d="M2.5 6L5 8.5L9.5 3.5" stroke="#fff" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round"/>
              </svg>
            </div>
            {setting.summary && (
              <code style={{
                width: "100%",
                fontSize: "12px",
                fontWeight: 600,
                color: "#3d8c62",
                fontFamily: "'SF Mono', 'Fira Code', monospace",
                letterSpacing: "0.03em",
                background: "rgba(61,140,98,0.06)",
                padding: "6px 10px",
                borderRadius: "6px",
              }}>
                {setting.summary}
              </code>
            )}
          </>
        ) : setting.status === "processing" ? (
          <div style={{
            display: "flex",
            alignItems: "center",
            gap: "8px",
            fontSize: "11px",
            color: descColor,
            flexShrink: 0,
          }}>
            <div style={{
              width: "14px",
              height: "14px",
              border: "2px solid rgba(232, 168, 62, 0.3)",
              borderTopColor: "#e8a83e",
              borderRadius: "50%",
              animation: "spin 0.8s linear infinite",
            }} />
            <span>Detecting...</span>
          </div>
        ) : (
          <div style={{
            width: "20px", height: "20px", borderRadius: "50%",
            background: "#e8a83e", display: "flex", alignItems: "center", justifyContent: "center", flexShrink: 0,
          }}>
            <svg width="12" height="12" viewBox="0 0 12 12" fill="none">
              <circle cx="6" cy="8.5" r="0.8" fill="#fff"/>
              <path d="M6 3V6.5" stroke="#fff" strokeWidth="1.8" strokeLinecap="round"/>
            </svg>
          </div>
        )
      )}

      {setting.type === "preview" && (
        <code
          style={{
            fontSize: "13px",
            fontWeight: 600,
            color: "#3d8c62",
            fontFamily: "'SF Mono', 'Fira Code', monospace",
            letterSpacing: "0.03em",
          }}
        >
          {setting.value}
        </code>
      )}
    </div>
  );
}

function SetupItem({ item, isOpen, onToggle, onUpload, onRetry, onReupload, onReset }) {
  const labelColor = "#2c2b28";
  const descColor = "#888780";
  const zhColor = "#aaa9a0";
  const hoverBg = "rgba(0,0,0,0.02)";
  const borderColor = "rgba(0,0,0,0.08)";

  return (
    <div
      style={{
        borderRadius: "10px",
        border: `1px solid ${isOpen ? "rgba(59,106,222,0.2)" : borderColor}`,
        overflow: "hidden",
        transition: "border-color 0.2s",
      }}
    >
      <button
        onClick={onToggle}
        style={{
          width: "100%",
          padding: "14px 16px",
          display: "flex",
          alignItems: "center",
          gap: "12px",
          border: "none",
          background: isOpen ? "rgba(59,106,222,0.04)" : "transparent",
          cursor: "pointer",
          textAlign: "left",
          transition: "background 0.15s",
        }}
        onMouseEnter={(e) => {
          if (!isOpen) e.currentTarget.style.background = hoverBg;
        }}
        onMouseLeave={(e) => {
          if (!isOpen) e.currentTarget.style.background = "transparent";
        }}
      >
        <div
          style={{
            width: "32px",
            height: "32px",
            borderRadius: "8px",
            background: item.progress === 100
              ? "linear-gradient(135deg, #10b981, #059669)"
              : "linear-gradient(135deg, #8b5cf6, #7c3aed)",
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            flexShrink: 0,
          }}
        >
          <i
            className={item.icon}
            style={{
              fontSize: "14px",
              color: "#fff",
            }}
          />
        </div>

        <div style={{ flex: 1, minWidth: 0 }}>
          <div style={{ display: "flex", alignItems: "baseline", gap: "8px" }}>
            <span
              style={{
                fontSize: "14px",
                fontWeight: 500,
                color: labelColor,
              }}
            >
              {item.label}
            </span>
            <span style={{ fontSize: "12px", color: zhColor }}>
              {item.labelZh}
            </span>
          </div>
          <div
            style={{
              fontSize: "12px",
              color: descColor,
              marginTop: "2px",
            }}
          >
            {item.description}
          </div>
        </div>

        <div
          style={{
            display: "flex",
            alignItems: "center",
            gap: "8px",
            flexShrink: 0,
          }}
        >
          <div style={{ width: "48px" }}>
            <ProgressBar value={item.progress} size="sm" />
          </div>
          <span
            style={{
              fontSize: "11px",
              color: descColor,
              width: "30px",
              textAlign: "right",
            }}
          >
            {item.progress}%
          </span>
          <span
            style={{
              fontSize: "12px",
              color: descColor,
              transform: isOpen ? "rotate(180deg)" : "rotate(0deg)",
              transition: "transform 0.2s",
              lineHeight: 1,
            }}
          >
            ▾
          </span>
        </div>
      </button>

      {isOpen && (
        <div
          style={{
            padding: "4px 16px 16px",
            display: "flex",
            flexDirection: "column",
            gap: "8px",
            borderTop: `1px solid ${borderColor}`,
          }}
        >
          <div
            style={{
              fontSize: "11px",
              fontWeight: 500,
              color: descColor,
              textTransform: "uppercase",
              letterSpacing: "0.06em",
              padding: "8px 0 4px",
            }}
          >
            Settings
          </div>
          {item.settings.map((s, i) => (
            <SettingRow
              key={i}
              setting={s}
              onUpload={onUpload}
              onRetry={onRetry}
              onReupload={onReupload}
            />
          ))}
          <div
            style={{
              display: "flex",
              justifyContent: "flex-end",
              gap: "8px",
              marginTop: "8px",
            }}
          >
            <button
              onClick={onReset}
              style={{
                fontSize: "12px",
                padding: "6px 14px",
                borderRadius: "6px",
                border: `1px solid ${borderColor}`,
                background: "transparent",
                color: labelColor,
                cursor: "pointer",
                fontWeight: 500,
              }}
            >
              Reset
            </button>
            <button
              disabled={item.progress < 100}
              onClick={item.progress === 100 ? onToggle : undefined}
              style={{
                fontSize: "12px",
                padding: "6px 14px",
                borderRadius: "6px",
                border: "none",
                background: item.progress === 100 ? "#3d8c62" : "#d1d1c7",
                color: "#fff",
                cursor: item.progress === 100 ? "pointer" : "not-allowed",
                fontWeight: 500,
              }}
            >
              Done
            </button>
          </div>
        </div>
      )}
    </div>
  );
}

export default function WorkspaceSetupPreview() {
  useFontAwesome();
  const [openItems, setOpenItems] = useState(new Set(["job_registry"]));
  const [isJobUploaderOpen, setIsJobUploaderOpen] = useState(false);
  const [currentUploadContext, setCurrentUploadContext] = useState(null); // Store itemId and setting for upload
  const [showJobConfirmation, setShowJobConfirmation] = useState(false);
  const [jobConfirmationData, setJobConfirmationData] = useState(null);
  const [isUploadingJob, setIsUploadingJob] = useState(false);
  const [uploadProgress, setUploadProgress] = useState(''); // "uploading" | "detecting" | "complete"
  const [showSuccessToast, setShowSuccessToast] = useState(false);
  const [successMessage, setSuccessMessage] = useState('');

  // Template pipeline state
  const { user } = useAuth();
  const [isTemplateUploaderOpen, setIsTemplateUploaderOpen] = useState(false);
  const [pipelineRunning, setPipelineRunning] = useState(null);
  const [templateConfirmationData, setTemplateConfirmationData] = useState(null);
  const [showTemplateConfirmation, setShowTemplateConfirmation] = useState(false);
  const [isLoadingDetection, setIsLoadingDetection] = useState(false);
  const [detectionError, setDetectionError] = useState('');
  const [pipelineDocType, setPipelineDocType] = useState(null);
  const lastConfirmedRef = useRef(null);
  const isSubmittingRef = useRef(false);

  // Load progress from localStorage and merge with SETUP_ITEMS
  const [mergedItems, setMergedItems] = useState(() => {
    const savedProgress = loadProgress();
    if (!savedProgress) return SETUP_ITEMS;

    return SETUP_ITEMS.map(item => {
      const savedItem = savedProgress.items[item.id];
      if (!savedItem) return item;

      const updatedSettings = item.settings.map(setting => {
        const key = setting.label.toLowerCase().replace(/\s+/g, '_');
        const savedSetting = savedItem.settings[key];
        if (!savedSetting) return setting;

        // Clean up stale uploading/processing statuses from previous session
        if (setting.type === 'upload' && (savedSetting.status === 'uploading' || savedSetting.status === 'processing')) {
          return { ...setting, ...savedSetting, status: 'pending', type: setting.type };
        }

        return { ...setting, ...savedSetting, type: setting.type };
      });

      return { ...item, settings: updatedSettings };
    });
  });

  // Check templates on disk: update upload counts and derive checkpoints
  const refreshTemplateStatus = async (showToast = false) => {
    const results = await Promise.allSettled(
      TEMPLATE_DOC_TYPES.map(async (docType) => {
        const res = await fetch(`${FLASK_API_BASE_URL}/api/templates?doc_type=${docType}`);
        if (!res.ok) return { docType, templates: [], schema: null, jsx: null };
        const data = await res.json();
        const templates = data.templates || [];

        let schema = null, jsx = null;
        if (templates.length > 0) {
          try {
            const previewRes = await fetch(
              `${FLASK_API_BASE_URL}/api/templates/${encodeURIComponent(templates[0].name)}/preview?doc_type=${docType}`
            );
            if (previewRes.ok) {
              const preview = await previewRes.json();
              schema = preview.schema?.properties || null;
              jsx = preview.jsx || null;
            }
          } catch { /* non-fatal */ }
        }
        return { docType, templates, schema, jsx };
      })
    );

    setMergedItems(prev => {
      let changed = false;
      const updated = prev.map(item => {
        if (!TEMPLATE_DOC_TYPES.includes(item.id)) return item;

        const result = results.find(
          r => r.status === 'fulfilled' && r.value.docType === item.id
        );
        if (result?.status !== 'fulfilled') return item;
        const { templates, schema, jsx } = result.value;
        if (templates.length === 0) return item;

        let numberingPattern = null;
        if (schema) {
          const entry = Object.entries(schema).find(
            ([k, v]) => (k.endsWith('_number') || k.endsWith('_no')) && typeof v.default === 'string' && v.default.includes('{')
          );
          if (entry) numberingPattern = entry[1].default;
        }

        const hasCurrency = jsx?.includes('formatCurrency') || false;

        const updatedSettings = item.settings.map(setting => {
          if (setting.status === 'done' && setting.type !== 'checkpoint' && setting.type !== 'upload') return setting;

          if (setting.type === 'upload') {
            changed = true;
            const count = templates.length;
            const names = templates.map(t => t.name).join(', ');
            return { ...setting, status: 'done', summary: names, uploadCount: count };
          }
          if (setting.type === 'checkpoint' && setting.label === 'Auto-numbering' && numberingPattern) {
            changed = true;
            return { ...setting, status: 'done', summary: numberingPattern };
          }
          if (setting.type === 'checkpoint' && setting.label === 'Currency' && hasCurrency) {
            changed = true;
            return { ...setting, status: 'done', summary: 'MOP' };
          }
          return setting;
        });

        return { ...item, settings: updatedSettings };
      });

      if (changed) {
        saveProgress(updated);
        if (showToast) {
          setSuccessMessage('Template pipeline completed! Your templates are ready.');
          setShowSuccessToast(true);
        }
      }
      return changed ? updated : prev;
    });
  };

  // Hydrate from backend on mount — single call restores progress from disk
  // even when localStorage is empty (new browser / device).
  // This is the ONLY effect that calls saveProgress() on mount, avoiding the
  // race condition where a synchronous cleanup effect would write 0% before
  // the async fetch completes.
  useEffect(() => {
    let cancelled = false;

    fetchWorkspaceStatus()
      .then((status) => {
        if (cancelled) return;
        setMergedItems((prev) => {
          const { items, changed } = applyWorkspaceStatus(prev, status);
          if (changed) {
            saveProgress(items);
            return items;
          }
          // Even when backend reports nothing new, persist the cleaned
          // initializer state so the sidebar hook gets notified
          saveProgress(prev);
          return prev;
        });
      })
      .catch((err) => {
        if (cancelled) return;
        console.warn('Workspace hydration failed:', err.message);
        // On failure, persist whatever the initializer cleaned up so sidebar gets notified
        setMergedItems((prev) => { saveProgress(prev); return prev; });
      });

    return () => { cancelled = true; };
  }, []);

  // Calculate progress for each item dynamically
  const itemsWithProgress = mergedItems.map(item => ({
    ...item,
    progress: calculateItemProgress(item.settings)
  }));

  // Calculate total progress from calculated values
  const totalProgress = Math.round(
    itemsWithProgress.reduce((s, i) => s + i.progress, 0) / itemsWithProgress.length
  );

  const completedCount = itemsWithProgress.filter((i) => i.progress === 100).length;

  // Use consistent light theme colors
  const bgColor = "#F5F5F7";
  const cardBg = "#ffffff";
  const labelColor = "#2c2b28";
  const descColor = "#888780";
  const borderColor = "rgba(0,0,0,0.08)";

  const getCurrentStep = (progress) => {
    if (progress >= 80) return 4; // Complete
    if (progress >= 60) return 3; // Preferences
    if (progress >= 40) return 2; // Templates
    if (progress >= 20) return 1; // Connect Data
    return 0; // Welcome
  };

  const currentStep = getCurrentStep(totalProgress);

  // Upload handlers
  const updateSettingState = (itemId, settingLabel, updates) => {
    console.log(`🔧 updateSettingState: itemId="${itemId}", label="${settingLabel}"`, updates);

    setMergedItems(prevItems => {
      const updatedItems = prevItems.map(item => {
        if (item.id !== itemId) return item;

        return {
          ...item,
          settings: item.settings.map(setting => {
            if (setting.label !== settingLabel) return setting;

            const updated = { ...setting, ...updates };
            console.log(`  ✅ Updated setting "${settingLabel}":`, updated);
            return updated;
          })
        };
      });

      // Save to localStorage
      saveProgress(updatedItems);

      return updatedItems;
    });
  };

  const handleUploadClick = (itemId, setting) => {
    setCurrentUploadContext({ itemId, setting });
    if (TEMPLATE_DOC_TYPES.includes(itemId)) {
      setIsTemplateUploaderOpen(true);
    } else {
      setIsJobUploaderOpen(true);
    }
  };

  // Upload, detect, and auto-confirm jobs
  const handleJobUploadStart = async (formData) => {
    if (!currentUploadContext) return;

    const { itemId, setting } = currentUploadContext;
    const file = formData.get('file');

    if (!file) return;

    // Show loading state
    setIsUploadingJob(true);
    setUploadProgress('uploading');

    try {
      // Upload file to backend and detect jobs
      setUploadProgress('detecting');
      const uploadResult = await uploadJobList(file);

      console.log('Upload successful:', uploadResult);
      console.log(`Detected ${uploadResult.jobsDetected} jobs with ${uploadResult.totalItems} total items`);
      console.log(`Pattern: ${uploadResult.formatPattern}, Prefix: ${uploadResult.detectedPrefix}`);

      // Use pattern from backend response (includes {job_type} placeholder)
      const pattern = uploadResult.formatPattern;

      // Check if pattern already saved on disk
      const alreadySaved = await checkPatternExists(uploadResult.detectedPrefix);

      // Store results for confirmation modal
      setJobConfirmationData({
        uploadId: uploadResult.uploadId,
        jobs: uploadResult.jobs,
        totalItems: uploadResult.totalItems,
        pattern,
        detectedPrefix: uploadResult.detectedPrefix,
        explanation: uploadResult.explanation,
        segments: uploadResult.segments,
        itemId,
        setting,
        filename: file.name,
        patternSaved: alreadySaved,
      });

      // Show confirmation modal (not auto-confirm)
      setIsJobUploaderOpen(false);
      setShowJobConfirmation(true);

    } catch (error) {
      console.error('Upload failed:', error);

      // Show error state
      updateSettingState(itemId, setting.label, {
        status: 'error',
        error: error.message || 'Upload failed'
      });

      // Close the dialog
      setIsJobUploaderOpen(false);
      setCurrentUploadContext(null);
    } finally {
      setIsUploadingJob(false);
      setUploadProgress('');
    }
  };

  const handleConfirmJobs = async (selectedJobs) => {
    if (!jobConfirmationData) return;

    const { uploadId, pattern, itemId, setting, filename } = jobConfirmationData;

    console.log('🎯 === handleConfirmJobs called ===');
    console.log('  Pattern:', pattern);
    console.log('  ItemId:', itemId);
    console.log('  Setting label:', setting.label);

    try {
      // Confirm with backend
      const confirmResult = await confirmJobs(uploadId);

      console.log('✅ Jobs confirmed:', confirmResult);

      // Save to localStorage
      saveJobs(selectedJobs);

      // Update UI state - Upload job list shows file info
      const uploadSummary = `${confirmResult.jobsCreated} job${confirmResult.jobsCreated > 1 ? 's' : ''}, ${confirmResult.totalItems} item${confirmResult.totalItems > 1 ? 's' : ''}`;
      console.log(`📝 Setting UPLOAD summary to: "${uploadSummary}"`);

      updateSettingState(itemId, setting.label, {
        status: 'done',
        summary: uploadSummary,
        fileInfo: {
          name: filename,
          uploadedAt: new Date().toISOString(),
          detectedPattern: pattern,
          jobsCount: confirmResult.jobsCreated,
          itemsCount: confirmResult.totalItems
        }
      });

      // Auto-detect patterns shows the detected pattern
      if (itemId === 'job_registry') {
        console.log(`📝 Setting AUTO-DETECT pattern to: "${pattern}"`);
        updateSettingState(itemId, 'Auto-detect patterns', {
          status: 'done',
          summary: pattern
        });
      } else {
        console.warn(`⚠️ itemId is "${itemId}", NOT "job_registry" - skipping auto-detect update`);
      }

      // Mark as saved so button transitions to "Done"
      setJobConfirmationData(prev => prev ? { ...prev, patternSaved: true } : null);

      // Auto-close after short delay so user sees the "Done" state
      setTimeout(() => {
        setShowJobConfirmation(false);
        setJobConfirmationData(null);
        setCurrentUploadContext(null);
      }, 600);

      // Show success toast 🎉
      const jobsText = confirmResult.jobsCreated === 1 ? 'job' : 'jobs';
      const itemsText = confirmResult.totalItems === 1 ? 'item' : 'items';
      setSuccessMessage(
        `Job information registered successfully! ${confirmResult.jobsCreated} ${jobsText} with ${confirmResult.totalItems} ${itemsText}.`
      );
      setShowSuccessToast(true);

    } catch (error) {
      console.error('Confirmation failed:', error);
      alert(`Failed to register jobs: ${error.message}`);
    }
  };

  const handleJobConfirmationCancel = () => {
    setShowJobConfirmation(false);
    setJobConfirmationData(null);

    // Reset upload setting to pending if user cancels
    if (jobConfirmationData) {
      updateSettingState(
        jobConfirmationData.itemId,
        jobConfirmationData.setting.label,
        { status: 'pending', error: null }
      );
    }
  };

  // ── Template pipeline handlers (mirrors Library.jsx flow) ──

  const handleTemplatePipelineStart = async (formData) => {
    setIsTemplateUploaderOpen(false);
    setIsLoadingDetection(true);
    setDetectionError('');

    // Extract template source index before sending
    const templateSourceIndex = parseInt(formData.get('template_source_index') || '0', 10) || 0;

    try {
      const response = await fetch(
        `${FLASK_API_BASE_URL}/api/upload/detect`,
        { method: 'POST', body: formData },
      );

      if (!response.ok) {
        const errData = await response.json().catch(() => ({}));
        throw new Error(errData.error || `Detection failed (${response.status})`);
      }

      const data = await response.json();

      const docTypes = [...new Set(data.jobs.map(j => j.detected_doc_type))];
      if (docTypes.length === 1) setPipelineDocType(docTypes[0]);
      setTemplateConfirmationData({ ...data, isBatch: data.jobs.length > 1, templateSourceIndex });
      setShowTemplateConfirmation(true);
    } catch (err) {
      console.error('Detection error:', err);
      setDetectionError(err.message || 'Failed to analyze document. Please try again.');
    } finally {
      setIsLoadingDetection(false);
    }
  };

  const runTemplateStage2 = async ({ batchId, jobs }) => {
    if (isSubmittingRef.current) return;
    isSubmittingRef.current = true;

    try {
      const response = await fetch(
        `${FLASK_API_BASE_URL}/api/upload/complete`,
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ batch_id: batchId, jobs }),
        },
      );

      if (!response.ok) {
        const errData = await response.json().catch(() => ({}));
        throw new Error(errData.error || `Pipeline failed (${response.status})`);
      }

      const data = await response.json();

      if (jobs.length === 1) {
        setPipelineRunning(jobs[0].job_id);
      } else {
        setPipelineRunning(`batch:${data.batch_id}`);
      }
    } catch (err) {
      setDetectionError(err.message || 'Failed to start pipeline');
      setPipelineRunning(null);
    } finally {
      isSubmittingRef.current = false;
      setTemplateConfirmationData(null);
    }
  };

  const handleTemplateConfirmPattern = async (confirmed) => {
    setShowTemplateConfirmation(false);

    const batchId = templateConfirmationData.batch_id;
    const sourceIdx = templateConfirmationData.templateSourceIndex ?? 0;
    const allJobs = templateConfirmationData.jobs || [];

    // Send all jobs to Stage 2; apply user-confirmed name/numbering to the template source
    const jobs = allJobs.map((job, idx) => ({
      job_id: job.job_id,
      template_name: idx === sourceIdx
        ? (confirmed.templateName ?? job.suggested_template_name)
        : job.suggested_template_name,
      numbering: idx === sourceIdx
        ? (confirmed.numbering ?? Object.values(job.detected_numbering || {})[0])
        : Object.values(job.detected_numbering || {})[0],
    }));

    lastConfirmedRef.current = { batchId, jobs };
    await runTemplateStage2({ batchId, jobs });
  };

  const handleRetryPipeline = () => {
    if (lastConfirmedRef.current) {
      setDetectionError('');
      runTemplateStage2(lastConfirmedRef.current);
    }
  };

  const handleTemplateConfirmationCancel = () => {
    setShowTemplateConfirmation(false);
    setTemplateConfirmationData(null);
  };

  const handlePipelineClose = () => {
    setPipelineRunning(null);
    setPipelineDocType(null);
    lastConfirmedRef.current = null;
    refreshTemplateStatus(true);
  };

  const handleReset = () => {
    // Confirm with user before resetting
    const confirmed = window.confirm(
      'This will clear all workspace setup progress and uploaded jobs. Are you sure?'
    );

    if (!confirmed) return;

    // Clear jobs from localStorage
    clearJobs();

    // Clear workspace setup progress from localStorage
    localStorage.removeItem('workspace-setup-progress');

    // Reset state to initial SETUP_ITEMS
    setMergedItems(SETUP_ITEMS);

    // Close any open modals/uploaders
    setIsJobUploaderOpen(false);
    setShowJobConfirmation(false);
    setJobConfirmationData(null);
    setCurrentUploadContext(null);
    setIsTemplateUploaderOpen(false);
    setShowTemplateConfirmation(false);
    setTemplateConfirmationData(null);
    setPipelineRunning(null);
    setIsLoadingDetection(false);
    setDetectionError('');
    setPipelineDocType(null);
    lastConfirmedRef.current = null;
    isSubmittingRef.current = false;

    // Show success message
    setSuccessMessage('Workspace reset successfully!');
    setShowSuccessToast(true);
  };

  const handleRetry = (itemId, setting) => {
    handleUploadClick(itemId, setting);
  };

  const handleReupload = (itemId, setting) => {
    handleUploadClick(itemId, setting);
  };

  return (
    <div
      style={{
        minHeight: "100vh",
        background: bgColor,
        padding: "40px 20px",
        display: "flex",
        justifyContent: "center",
        fontFamily:
          "'Geist', 'SF Pro Display', -apple-system, BlinkMacSystemFont, sans-serif",
      }}
    >
      <div style={{ width: "100%", maxWidth: "560px" }}>
        {/* Page Header */}
        <div style={{ marginBottom: "24px", textAlign: "center" }}>
          <h1 style={{
            fontSize: "20px",
            fontWeight: 600,
            color: labelColor,
            marginBottom: "6px",
          }}>
            Set up your workspace
          </h1>
          <p style={{
            fontSize: "13px",
            color: descColor,
          }}>
            Let's get you started with Omnigence AI
          </p>
        </div>

        {/* Stepper */}
        <div style={{
          background: "#fff",
          borderRadius: "16px",
          padding: "20px",
          marginBottom: "24px",
          boxShadow: "0 2px 8px rgba(0,0,0,0.04)",
        }}>
          <div style={{
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
            marginBottom: "12px",
          }}>
            {[
              { icon: 'fa-check', label: 'Welcome' },
              { icon: 'fa-cloud', label: 'Connect\nData' },
              { icon: 'fa-file-alt', label: 'Templates' },
              { icon: 'fa-cog', label: 'Preferences' },
              { icon: 'fa-check', label: 'Complete' }
            ].map((step, index) => {
              const isActive = index === currentStep;
              const isCompleted = index < currentStep;
              const bgColor = isCompleted ? "#10b981" : isActive ? "#6366f1" : "#e5e7eb";
              const textColor = isCompleted || isActive ? "#fff" : "#9ca3af";

              return (
                <div key={index} style={{ textAlign: "center", flex: 1 }}>
                  <div style={{
                    width: "40px",
                    height: "40px",
                    borderRadius: "50%",
                    background: bgColor,
                    display: "flex",
                    alignItems: "center",
                    justifyContent: "center",
                    margin: "0 auto 4px",
                    transition: "all 0.3s ease",
                  }}>
                    <i className={`fas ${step.icon}`} style={{
                      fontSize: "14px",
                      color: textColor,
                    }} />
                  </div>
                  <div style={{
                    fontSize: "10px",
                    fontWeight: 500,
                    color: isActive ? "#6366f1" : "#6b7280",
                    whiteSpace: "pre-line",
                    lineHeight: 1.3,
                  }}>
                    {step.label}
                  </div>
                </div>
              );
            })}
          </div>

          {/* Progress Bar */}
          <div style={{
            width: "100%",
            height: "6px",
            background: "#e5e7eb",
            borderRadius: "99px",
            overflow: "hidden",
          }}>
            <div style={{
              width: `${totalProgress}%`,
              height: "100%",
              background: "linear-gradient(90deg, #6366f1, #8b5cf6)",
              borderRadius: "99px",
              transition: "width 0.6s ease"
            }} />
          </div>
        </div>

        {/* Setup Items List */}
        <div
          style={{
            display: "flex",
            flexDirection: "column",
            gap: "8px",
            background: cardBg,
            borderRadius: "14px",
            border: `1px solid ${borderColor}`,
            padding: "8px",
            boxShadow: "0 2px 12px rgba(0,0,0,0.04)",
          }}
        >
          {itemsWithProgress.map((item) => (
            <SetupItem
              key={item.id}
              item={item}
              isOpen={openItems.has(item.id)}
              onToggle={() =>
                setOpenItems(prev => {
                  const next = new Set(prev);
                  if (next.has(item.id)) next.delete(item.id);
                  else next.add(item.id);
                  return next;
                })
              }
              onUpload={(setting) => handleUploadClick(item.id, setting)}
              onRetry={(setting) => handleRetry(item.id, setting)}
              onReupload={(setting) => handleReupload(item.id, setting)}
              onReset={handleReset}
            />
          ))}
        </div>
      </div>

      {/* Job Uploader Dialog */}
      {isJobUploaderOpen && (
        <div
          style={{
            position: 'fixed',
            inset: 0,
            background: 'rgba(0, 0, 0, 0.4)',
            backdropFilter: 'blur(4px)',
            zIndex: 9999,
            display: 'flex',
            alignItems: 'flex-start',
            justifyContent: 'center',
            paddingTop: '80px',
            overflow: 'auto'
          }}
          onClick={() => {
            setIsJobUploaderOpen(false);
            setCurrentUploadContext(null);
          }}
        >
          <div
            onClick={(e) => e.stopPropagation()}
            style={{
              maxWidth: '1000px',
              width: '100%',
              margin: '0 20px'
            }}
          >
            <Uploader
              mode="create-template"
              uploadType="job"
              onPipelineStart={handleJobUploadStart}
              onClose={() => {
                setIsJobUploaderOpen(false);
                setCurrentUploadContext(null);
              }}
            />
          </div>
        </div>
      )}

      {/* Loading Progress */}
      {isUploadingJob && <JobUploadProgress stage={uploadProgress} />}

      {/* Job Confirmation Modal */}
      {showJobConfirmation && jobConfirmationData && (
        <NumberingConfirmationModal
          mode="job"
          uploadId={jobConfirmationData.uploadId}
          detectedJobs={jobConfirmationData.jobs}
          totalItems={jobConfirmationData.totalItems}
          detectedNumbering={{
            format_pattern: jobConfirmationData.pattern,
            segments: jobConfirmationData.segments || [],
            explanation: jobConfirmationData.explanation || '',
            example_value: jobConfirmationData.jobs[0]?.job_items?.[0]?.job_no || ''
          }}
          patternSaved={jobConfirmationData.patternSaved || false}
          onConfirm={handleConfirmJobs}
          onCancel={handleJobConfirmationCancel}
          onUploadMore={() => {
            setShowJobConfirmation(false);
            setJobConfirmationData(null);
            setIsTemplateUploaderOpen(true);
          }}
        />
      )}

      {/* Template Uploader Dialog */}
      {isTemplateUploaderOpen && currentUploadContext && (
        <div
          style={{
            position: 'fixed',
            inset: 0,
            background: 'rgba(0, 0, 0, 0.4)',
            backdropFilter: 'blur(4px)',
            zIndex: 9999,
            display: 'flex',
            alignItems: 'flex-start',
            justifyContent: 'center',
            paddingTop: '80px',
            overflow: 'auto'
          }}
          onClick={() => {
            setIsTemplateUploaderOpen(false);
            setCurrentUploadContext(null);
          }}
        >
          <div
            onClick={(e) => e.stopPropagation()}
            style={{
              maxWidth: '1000px',
              width: '100%',
              margin: '0 20px'
            }}
          >
            <Uploader
              mode="create-template"
              uploadType="template"
              docType={currentUploadContext.itemId}
              onPipelineStart={handleTemplatePipelineStart}
              onClose={() => {
                setIsTemplateUploaderOpen(false);
                setCurrentUploadContext(null);
              }}
            />
          </div>
        </div>
      )}

      {/* Template Numbering Confirmation Modal */}
      {showTemplateConfirmation && templateConfirmationData && (() => {
        const sourceIdx = templateConfirmationData.templateSourceIndex ?? 0;
        const sourceJob = templateConfirmationData.jobs?.[sourceIdx] || templateConfirmationData.jobs?.[0];
        return (
          <NumberingConfirmationModal
            mode="template"
            jobId={sourceJob?.job_id}
            detectedNumbering={Object.values(sourceJob?.detected_numbering || {})[0] || null}
            suggestedName={sourceJob?.suggested_template_name}
            detectedDocType={sourceJob?.detected_doc_type}
            expectedDocType={currentUploadContext?.itemId}
            onConfirm={handleTemplateConfirmPattern}
            onCancel={handleTemplateConfirmationCancel}
            onUploadMore={() => {
              setShowTemplateConfirmation(false);
              setTemplateConfirmationData(null);
              setIsTemplateUploaderOpen(true);
            }}
          />
        );
      })()}

      {/* Template Pipeline Overlay */}
      {pipelineRunning && (
        <div style={{ position: 'fixed', inset: 0, zIndex: 9998 }}>
          <TemplatePipelineOverlay
            jobId={pipelineRunning}
            templateName={lastConfirmedRef.current?.jobs?.[0]?.template_name || ''}
            numberingPattern={lastConfirmedRef.current?.jobs?.[0]?.numbering?.pattern || ''}
            onClose={handlePipelineClose}
            onComplete={handlePipelineClose}
            onCancel={() => setPipelineRunning(null)}
            onRetry={handleRetryPipeline}
          />
        </div>
      )}

      {/* Template Detection Loading */}
      {isLoadingDetection && (
        <div style={{
          position: 'fixed', inset: 0, zIndex: 9999,
          display: 'flex', alignItems: 'center', justifyContent: 'center',
        }}>
          <div style={{ position: 'absolute', inset: 0, background: 'rgba(0,0,0,0.4)', backdropFilter: 'blur(4px)' }} />
          <div style={{
            position: 'relative', background: '#fff', borderRadius: '16px',
            padding: '32px', maxWidth: '380px', textAlign: 'center',
            boxShadow: '0 8px 30px rgba(0,0,0,0.15)',
          }}>
            <div style={{
              width: '48px', height: '48px',
              border: '3px solid rgba(139, 92, 246, 0.2)',
              borderTopColor: '#8B5CF6', borderRadius: '50%',
              animation: 'spin 0.8s linear infinite',
              margin: '0 auto 16px',
            }} />
            <div style={{ fontSize: '16px', fontWeight: 600, color: '#2c2b28', marginBottom: '6px' }}>
              Analyzing Document...
            </div>
            <div style={{ fontSize: '13px', color: '#888780' }}>
              Detecting numbering pattern and extracting key fields. This takes about 5-10 seconds.
            </div>
          </div>
        </div>
      )}

      {/* Template Detection Error */}
      {detectionError && !isLoadingDetection && (
        <div style={{
          position: 'fixed', inset: 0, zIndex: 9999,
          display: 'flex', alignItems: 'center', justifyContent: 'center',
          background: 'rgba(0,0,0,0.3)', backdropFilter: 'blur(4px)',
        }}>
          <div style={{
            background: '#fff', borderRadius: '12px', padding: '24px',
            maxWidth: '400px', textAlign: 'center',
            boxShadow: '0 8px 30px rgba(0,0,0,0.15)',
          }}>
            <div style={{
              width: '40px', height: '40px', borderRadius: '50%',
              background: '#fee2e2', display: 'flex',
              alignItems: 'center', justifyContent: 'center',
              margin: '0 auto 12px', fontSize: '18px', color: '#ef4444',
            }}>
              ✕
            </div>
            <div style={{ fontSize: '15px', fontWeight: 600, color: '#991b1b', marginBottom: '4px' }}>
              Detection Failed
            </div>
            <div style={{ fontSize: '13px', color: '#dc2626', marginBottom: '16px' }}>
              {detectionError}
            </div>
            <button
              onClick={() => setDetectionError('')}
              style={{
                padding: '8px 20px', background: '#dc2626', color: '#fff',
                border: 'none', borderRadius: '8px', fontSize: '13px',
                fontWeight: 500, cursor: 'pointer',
              }}
            >
              Close
            </button>
          </div>
        </div>
      )}

      {/* Success Toast */}
      {showSuccessToast && (
        <Toast
          message={successMessage}
          onClose={() => setShowSuccessToast(false)}
          duration={3000}
        />
      )}

    </div>
  );
}
