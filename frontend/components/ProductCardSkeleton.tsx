export default function ProductCardSkeleton({ compact = false }: { compact?: boolean }) {
  return (
    <div aria-hidden="true" className="overflow-hidden rounded-xl border border-slate-800 bg-slate-900 motion-safe:animate-pulse">
      <div className={(compact ? 'h-[clamp(7rem,14vw,11rem)]' : 'h-48') + ' grid place-items-center bg-slate-950'}>
        <div className="h-3/5 w-2/5 rounded-xl bg-slate-800" />
      </div>
      <div className="space-y-3 p-3">
        <div className="h-3 w-4/5 rounded bg-slate-800" />
        <div className="h-3 w-2/5 rounded bg-slate-800" />
        {!compact && <div className="h-8 w-1/2 rounded-lg bg-slate-800" />}
      </div>
    </div>
  );
}
