export function SkeletonCard() {
  return (
    <div className="flex items-center px-4 py-3 gap-2.5 animate-pulse">
      {/* badge placeholder */}
      <div className="w-11 h-11 bg-yf-raised shrink-0" style={{ borderRadius: 10 }} />
      {/* headshot placeholder */}
      <div className="w-11 h-11 bg-yf-raised shrink-0" style={{ borderRadius: 10 }} />
      {/* info */}
      <div className="flex-1 space-y-2">
        <div className="h-3.5 bg-yf-raised rounded w-3/4" />
        <div className="h-2.5 bg-yf-raised/60 rounded w-1/2" />
      </div>
      {/* score */}
      <div className="shrink-0 space-y-1 text-right">
        <div className="h-5 w-10 bg-yf-raised rounded ml-auto" />
        <div className="h-2 w-6 bg-yf-raised/60 rounded ml-auto" />
      </div>
    </div>
  )
}
