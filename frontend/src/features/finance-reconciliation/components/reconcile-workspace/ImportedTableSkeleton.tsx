const SKELETON_ROWS = 8;

function SkeletonBar({ className, delay }: { className: string; delay: number }) {
  return (
    <span
      className={`block animate-pulse rounded bg-gray-200 ${className}`}
      style={{ animationDelay: `${delay}ms` }}
    />
  );
}

/** Pulsing placeholder shown in place of the imported transactions table while
 * the statement is still being parsed. Mirrors ImportedTransactionsTable's frame. */
export function ImportedTableSkeleton() {
  return (
    <div className="flex flex-1 flex-col overflow-hidden rounded-2xl border border-gray-200 bg-white shadow-sm">
      <div className="grid grid-cols-[110px_1fr_140px_140px] gap-2 border-b border-gray-100 px-4 py-2.5 text-[11px] font-semibold uppercase tracking-wide text-gray-400">
        <span>Date</span>
        <span>Counterparty 對方</span>
        <span className="text-right">Out 支出</span>
        <span className="text-right">In 存入</span>
      </div>

      <div className="flex-1 overflow-y-auto">
        {Array.from({ length: SKELETON_ROWS }).map((_, i) => {
          const delay = i * 120;
          return (
            <div
              key={i}
              className="grid grid-cols-[110px_1fr_140px_140px] items-center gap-2 border-b border-gray-50 px-4 py-3"
            >
              <SkeletonBar className="h-3 w-16" delay={delay} />
              <SkeletonBar className="h-3 w-40" delay={delay} />
              <SkeletonBar className="ml-auto h-3 w-16" delay={delay} />
              <SkeletonBar className="ml-auto h-3 w-16" delay={delay} />
            </div>
          );
        })}
      </div>

      <div className="flex items-center gap-2 border-t border-gray-100 bg-gray-50 px-4 py-2.5 text-sm text-gray-500">
        <span className="h-2 w-2 animate-pulse rounded-full bg-[#7B52AE]" />
        Reading statement… 正在讀取結單
      </div>
    </div>
  );
}
