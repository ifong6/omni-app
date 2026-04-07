import { useState } from "react";

const SETUP_ITEMS = [
  {
    id: "job_registry",
    icon: "fas fa-clipboard-list",
    label: "Job / Project Registry",
    labelZh: "工程編號登記",
    description: "Upload examples and we'll learn your numbering system",
    progress: 100,
    settings: [
      {
        type: "upload",
        label: "Upload job list",
        description: "xlsx, pdf, or image of your job list",
        status: "done",
      },
      {
        type: "checkpoint",
        label: "Auto-detect patterns",
        description: "Required before AI can generate documents",
        status: "done",
      },
      {
        type: "select",
        label: "Sequence reset",
        description: "When does the job number sequence restart?",
        options: ["Monthly", "Yearly", "Per parent project"],
        selected: "Monthly",
      },
      {
        type: "preview",
        label: "Next number preview",
        value: "JICP-25-03-4",
      },
    ],
  },
  {
    id: "quotation",
    icon: "fas fa-file-invoice",
    label: "Quotation",
    labelZh: "報價單",
    description: "Teach us your quotation format so we can generate them",
    progress: 60,
    settings: [
      {
        type: "upload",
        label: "Upload quotation template",
        description: "Your existing quotation PDF or Word doc",
        status: "pending",
      },
      {
        type: "toggle",
        label: "Auto-numbering",
        description: "Generate quotation numbers automatically",
        enabled: true,
      },
      {
        type: "select",
        label: "Currency",
        description: "Default currency for quotations",
        options: ["MOP", "HKD", "USD", "RMB"],
        selected: "MOP",
      },
      {
        type: "toggle",
        label: "Requires approval",
        description: "Route quotations for manager sign-off",
        enabled: false,
      },
    ],
  },
  {
    id: "invoice",
    icon: "fas fa-file-invoice-dollar",
    label: "Invoice",
    labelZh: "發票",
    description: "Set up your invoice template and payment workflow",
    progress: 30,
    settings: [
      {
        type: "upload",
        label: "Upload invoice template",
        description: "Your existing invoice format",
        status: "pending",
      },
      {
        type: "select",
        label: "Payment terms",
        description: "Default payment period",
        options: ["Net 15", "Net 30", "Net 60", "Upon receipt"],
        selected: "Net 30",
      },
      {
        type: "toggle",
        label: "Auto-reminder",
        description: "Send reminders for overdue invoices",
        enabled: false,
      },
    ],
  },
  {
    id: "receipt",
    icon: "fas fa-receipt",
    label: "Receipt",
    labelZh: "收據",
    description: "Configure how receipts are issued and recorded",
    progress: 0,
    settings: [
      {
        type: "upload",
        label: "Upload receipt template",
        description: "Your existing receipt format",
        status: "pending",
      },
      {
        type: "toggle",
        label: "Auto-generate on payment",
        description: "Create receipt when payment is recorded",
        enabled: true,
      },
    ],
  },
  {
    id: "bankbook",
    icon: "fas fa-university",
    label: "Bankbook",
    labelZh: "銀行簿",
    description: "Connect your bank format for automatic matching",
    progress: 0,
    settings: [
      {
        type: "select",
        label: "Bank",
        description: "Primary bank account",
        options: ["BNU", "ICBC", "BOC", "BCA", "Other"],
        selected: "BNU",
      },
      {
        type: "toggle",
        label: "Auto-match transactions",
        description: "Match bank entries to invoices/receipts",
        enabled: false,
      },
      {
        type: "upload",
        label: "Upload bankbook sample",
        description: "A recent bank statement for format detection",
        status: "pending",
      },
    ],
  },
  {
    id: "expenditure_revenue",
    icon: "fas fa-balance-scale",
    label: "Expenditure & Revenue",
    labelZh: "收支記錄",
    description: "Define your categories and how you track money in/out",
    progress: 0,
    settings: [
      {
        type: "select",
        label: "Fiscal year start",
        description: "When does your financial year begin?",
        options: ["January", "April", "July"],
        selected: "January",
      },
      {
        type: "toggle",
        label: "Auto-categorize",
        description: "LLM categorizes transactions automatically",
        enabled: true,
      },
      {
        type: "upload",
        label: "Upload chart of accounts",
        description: "Your existing account categories (optional)",
        status: "pending",
      },
    ],
  },
];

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

function SettingRow({ setting, darkMode }) {
  const [toggled, setToggled] = useState(setting.enabled);
  const [selected, setSelected] = useState(setting.selected);

  const labelColor = darkMode ? "#e0dfd8" : "#2c2b28";
  const descColor = darkMode ? "#9c9a90" : "#888780";
  const cardBg = darkMode ? "rgba(255,255,255,0.03)" : "rgba(0,0,0,0.02)";
  const borderColor = darkMode
    ? "rgba(255,255,255,0.06)"
    : "rgba(0,0,0,0.06)";

  return (
    <div
      style={{
        padding: "12px 16px",
        background: cardBg,
        borderRadius: "8px",
        border: `1px solid ${borderColor}`,
        display: "flex",
        alignItems: "center",
        justifyContent: "space-between",
        gap: "12px",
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
            background: toggled ? "#3b6ade" : darkMode ? "#555" : "#ccc",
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
            background: darkMode ? "#2a2a28" : "#fff",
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

      {setting.type === "upload" && <StatusPill status={setting.status} />}

      {setting.type === "checkpoint" && (
        setting.status === "done" ? (
          <div style={{
            width: "20px", height: "20px", borderRadius: "50%",
            background: "#3d8c62", display: "flex", alignItems: "center", justifyContent: "center", flexShrink: 0,
          }}>
            <svg width="12" height="12" viewBox="0 0 12 12" fill="none">
              <path d="M2.5 6L5 8.5L9.5 3.5" stroke="#fff" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round"/>
            </svg>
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

function SetupItem({ item, isOpen, onToggle, darkMode }) {
  const labelColor = darkMode ? "#e0dfd8" : "#2c2b28";
  const descColor = darkMode ? "#9c9a90" : "#888780";
  const zhColor = darkMode ? "#7a7870" : "#aaa9a0";
  const hoverBg = darkMode ? "rgba(255,255,255,0.04)" : "rgba(0,0,0,0.02)";
  const borderColor = darkMode
    ? "rgba(255,255,255,0.08)"
    : "rgba(0,0,0,0.08)";

  return (
    <div
      style={{
        borderRadius: "10px",
        border: `1px solid ${isOpen ? (darkMode ? "rgba(59,106,222,0.3)" : "rgba(59,106,222,0.2)") : borderColor}`,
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
          background: isOpen ? (darkMode ? "rgba(59,106,222,0.08)" : "rgba(59,106,222,0.04)") : "transparent",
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
        <i
          className={item.icon}
          style={{
            fontSize: "16px",
            color: item.progress === 100 ? "#3d8c62" : darkMode ? "#6b8bde" : "#3b6ade",
            width: "20px",
            textAlign: "center",
            flexShrink: 0,
          }}
        />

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
            <SettingRow key={i} setting={s} darkMode={darkMode} />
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
              style={{
                fontSize: "12px",
                padding: "6px 14px",
                borderRadius: "6px",
                border: "none",
                background: "#3b6ade",
                color: "#fff",
                cursor: "pointer",
                fontWeight: 500,
              }}
            >
              Save
            </button>
          </div>
        </div>
      )}
    </div>
  );
}

export default function WorkspaceSetup() {
  const [isExpanded, setIsExpanded] = useState(false);
  const [openItem, setOpenItem] = useState(null);

  const darkMode =
    typeof window !== "undefined" &&
    window.matchMedia("(prefers-color-scheme: dark)").matches;

  const totalProgress = Math.round(
    SETUP_ITEMS.reduce((sum, item) => sum + item.progress, 0) /
      SETUP_ITEMS.length
  );

  const completedCount = SETUP_ITEMS.filter(
    (item) => item.progress === 100
  ).length;

  const bgColor = darkMode ? "#1a1a18" : "#fafaf7";
  const cardBg = darkMode ? "#242422" : "#ffffff";
  const labelColor = darkMode ? "#e0dfd8" : "#2c2b28";
  const descColor = darkMode ? "#9c9a90" : "#888780";
  const borderColor = darkMode
    ? "rgba(255,255,255,0.08)"
    : "rgba(0,0,0,0.08)";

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
        {/* Header card */}
        <button
          onClick={() => setIsExpanded(!isExpanded)}
          style={{
            width: "100%",
            padding: "20px 24px",
            background: cardBg,
            borderRadius: "14px",
            border: `1px solid ${borderColor}`,
            cursor: "pointer",
            textAlign: "left",
            boxShadow: darkMode
              ? "0 2px 12px rgba(0,0,0,0.3)"
              : "0 2px 12px rgba(0,0,0,0.04)",
            transition: "box-shadow 0.2s",
          }}
          onMouseEnter={(e) => {
            e.currentTarget.style.boxShadow = darkMode
              ? "0 4px 20px rgba(0,0,0,0.4)"
              : "0 4px 20px rgba(0,0,0,0.08)";
          }}
          onMouseLeave={(e) => {
            e.currentTarget.style.boxShadow = darkMode
              ? "0 2px 12px rgba(0,0,0,0.3)"
              : "0 2px 12px rgba(0,0,0,0.04)";
          }}
        >
          <div
            style={{
              display: "flex",
              alignItems: "center",
              justifyContent: "space-between",
              marginBottom: "12px",
            }}
          >
            <div>
              <div
                style={{
                  fontSize: "16px",
                  fontWeight: 600,
                  color: labelColor,
                }}
              >
                Set up your workspace
              </div>
              <div
                style={{
                  fontSize: "13px",
                  color: descColor,
                  marginTop: "2px",
                }}
              >
                {completedCount} of {SETUP_ITEMS.length} completed
              </div>
            </div>
            <div
              style={{
                display: "flex",
                alignItems: "center",
                gap: "8px",
              }}
            >
              <span
                style={{
                  fontSize: "13px",
                  fontWeight: 500,
                  color: labelColor,
                }}
              >
                {totalProgress}%
              </span>
              <span
                style={{
                  fontSize: "14px",
                  color: descColor,
                  transform: isExpanded ? "rotate(180deg)" : "rotate(0deg)",
                  transition: "transform 0.25s cubic-bezier(0.22, 1, 0.36, 1)",
                  lineHeight: 1,
                }}
              >
                ▾
              </span>
            </div>
          </div>
          <ProgressBar value={totalProgress} />
        </button>

        {/* Expanded list */}
        {isExpanded && (
          <div
            style={{
              marginTop: "12px",
              display: "flex",
              flexDirection: "column",
              gap: "8px",
              background: cardBg,
              borderRadius: "14px",
              border: `1px solid ${borderColor}`,
              padding: "8px",
              boxShadow: darkMode
                ? "0 2px 12px rgba(0,0,0,0.3)"
                : "0 2px 12px rgba(0,0,0,0.04)",
            }}
          >
            {SETUP_ITEMS.map((item) => (
              <SetupItem
                key={item.id}
                item={item}
                isOpen={openItem === item.id}
                onToggle={() =>
                  setOpenItem(openItem === item.id ? null : item.id)
                }
                darkMode={darkMode}
              />
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
