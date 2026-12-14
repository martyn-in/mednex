import React from "react";

export const CardSkeleton: React.FC<{ count?: number }> = ({ count = 4 }) => (
  <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
    {Array.from({ length: count }).map((_, i) => (
      <div key={i} className="rounded-2xl bg-white/85 border border-[#D5DFE5] p-4 animate-pulse">
        <div className="h-3 w-24 bg-[#D5DFE5] rounded mb-3" />
        <div className="h-7 w-16 bg-[#D5DFE5] rounded mb-2" />
        <div className="h-3 w-32 bg-[#EAF6FA] rounded" />
      </div>
    ))}
  </div>
);

export const TableSkeleton: React.FC<{ rows?: number }> = ({ rows = 6 }) => (
  <div className="rounded-2xl bg-white/85 border border-[#D5DFE5] p-4 animate-pulse space-y-3">
    <div className="h-5 w-48 bg-[#D5DFE5] rounded mb-4" />
    {Array.from({ length: rows }).map((_, i) => (
      <div key={i} className="h-10 w-full bg-[#F8FAFC] rounded-xl" />
    ))}
  </div>
);
