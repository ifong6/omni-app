import {
  BarChart3,
  CheckCircle2,
  AlertTriangle,
  Sparkles,
  TrendingUp,
  DollarSign,
} from "lucide-react";
import type { DashboardSummary } from "../../types/reconciliationDashboard";

interface SummaryCardsProps {
  summary: DashboardSummary;
}

export function SummaryCards({ summary }: SummaryCardsProps) {
  const cards: CardDef[] = [
    {
      label: "Total Records",
      value: summary.total_records.toLocaleString(),
      icon: BarChart3,
      color: "blue",
    },
    {
      label: "Match Rate",
      value: `${summary.match_rate.toFixed(1)}%`,
      icon: CheckCircle2,
      color: "green",
    },
    {
      label: "Open Exceptions",
      value: summary.open_exceptions.toLocaleString(),
      icon: AlertTriangle,
      color: "orange",
    },
    {
      label: "AI-Fixable",
      value: summary.ai_fixable_count.toLocaleString(),
      icon: Sparkles,
      color: "purple",
    },
    {
      label: "Resolution Rate",
      value: `${summary.resolution_rate.toFixed(1)}%`,
      icon: TrendingUp,
      color: "emerald",
    },
    {
      label: "Amount Diffs",
      value: summary.amount_diff_count.toLocaleString(),
      icon: DollarSign,
      color: "red",
    },
  ];

  return (
    <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
      {cards.map((c) => (
        <KpiCard key={c.label} {...c} />
      ))}
    </div>
  );
}

// ── helpers ──

type ColorKey = "blue" | "green" | "orange" | "purple" | "emerald" | "red";

interface CardDef {
  label: string;
  value: string;
  icon: React.ComponentType<{ className?: string }>;
  color: ColorKey;
}

const COLOR_MAP: Record<ColorKey, { bg: string; text: string; icon: string }> = {
  blue:    { bg: "bg-blue-50",    text: "text-blue-700",    icon: "text-blue-500" },
  green:   { bg: "bg-green-50",   text: "text-green-700",   icon: "text-green-500" },
  orange:  { bg: "bg-orange-50",  text: "text-orange-700",  icon: "text-orange-500" },
  purple:  { bg: "bg-purple-50",  text: "text-purple-700",  icon: "text-purple-500" },
  emerald: { bg: "bg-emerald-50", text: "text-emerald-700", icon: "text-emerald-500" },
  red:     { bg: "bg-red-50",     text: "text-red-700",     icon: "text-red-500" },
};

function KpiCard({ label, value, icon: Icon, color }: CardDef) {
  const c = COLOR_MAP[color];
  return (
    <div className={`rounded-lg border p-3 ${c.bg}`}>
      <div className="flex items-center gap-2">
        <Icon className={`h-4 w-4 ${c.icon}`} />
        <span className="text-xs font-medium text-gray-500">{label}</span>
      </div>
      <p className={`mt-1 text-xl font-semibold ${c.text}`}>{value}</p>
    </div>
  );
}
