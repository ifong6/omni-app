const SKELETON_ROWS = 8;

function SkeletonBar({ className, delay }: { className: string; delay: number }) {
  return (
    <span
      className={`block animate-pulse rounded bg-gray-200 ${className}`}
      style={{ animationDelay: `${delay}ms` }}
    />
  );
}

/** Pulsing placeholder shown in place of the Step-3 board while the agent is
 * still reconciling / narrating — same frame, no data. */
export function ReconciledBoardSkeleton() {
  return (
    <div className="flex min-h-0 flex-1 flex-col gap-4">
      <div className="flex items-start justify-between">
        <div>
          <p className="text-xs font-semibold uppercase tracking-wide text-gray-400">
            Step 3 · Reconciled 對賬結果
          </p>
          <div className="mt-2 h-6 w-64 animate-pulse rounded bg-gray-200" />
        </div>
        <div className="h-4 w-72 animate-pulse rounded bg-gray-200" />
      </div>

      <div className="flex min-h-0 flex-1 flex-col overflow-hidden rounded-2xl border border-gray-200 bg-white shadow-sm">
        <div className="grid grid-cols-[130px_100px_1fr_130px_130px] gap-2 border-b border-gray-100 px-4 py-2.5 text-[11px] font-semibold uppercase tracking-wide text-gray-400">
          <span>Status 狀態</span>
          <span>Date</span>
          <span>Counterparty · Category</span>
          <span className="text-right">Out 支出</span>
          <span className="text-right">In 存入</span>
        </div>

        <div className="min-h-0 flex-1 overflow-y-auto">
          {Array.from({ length: SKELETON_ROWS }).map((_, i) => {
            const delay = i * 120;
            return (
              <div
                key={i}
                className="grid grid-cols-[130px_100px_1fr_130px_130px] items-center gap-2 border-b border-gray-50 px-4 py-3"
              >
                <span className="flex items-center gap-1.5">
                  <span
                    className="h-2 w-2 animate-pulse rounded-full bg-gray-200"
                    style={{ animationDelay: `${delay}ms` }}
                  />
                  <SkeletonBar className="h-3 w-16" delay={delay} />
                </span>
                <SkeletonBar className="h-3 w-16" delay={delay} />
                <div className="flex min-w-0 flex-col gap-1.5">
                  <SkeletonBar className="h-3 w-36" delay={delay} />
                  <SkeletonBar className="h-2.5 w-52" delay={delay} />
                </div>
                <SkeletonBar className="ml-auto h-3 w-16" delay={delay} />
                <SkeletonBar className="ml-auto h-3 w-16" delay={delay} />
              </div>
            );
          })}
        </div>

        <div className="flex items-center justify-between border-t border-gray-100 bg-white px-4 py-3">
          <div className="h-9 w-24 animate-pulse rounded-lg bg-gray-200" />
          <div className="h-9 w-40 animate-pulse rounded-lg bg-gray-200" />
        </div>
      </div>
    </div>
  );
}
