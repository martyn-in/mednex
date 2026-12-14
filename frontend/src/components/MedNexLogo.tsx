import React from "react";

interface MedNexLogoProps {
  collapsed?: boolean;
  size?: "sm" | "md";
}

export const MedNexLogo: React.FC<MedNexLogoProps> = ({ collapsed = false, size = "md" }) => {
  const px = size === "sm" ? 28 : 32;
  return (
    <span className="inline-flex items-center gap-2.5 select-none">
      {/* Precision Liquid Glass cross aperture emblem */}
      <svg
        width={px}
        height={px}
        viewBox="0 0 32 32"
        fill="none"
        xmlns="http://www.w3.org/2000/svg"
        aria-hidden="true"
        className="shrink-0"
      >
        <rect width="32" height="32" rx="9" fill="#091C26" />
        <rect x="13.5" y="6.5" width="5" height="19" rx="1.4" fill="#F8FAFC" />
        <rect x="6.5" y="13.5" width="19" height="5" rx="1.4" fill="#F8FAFC" />
        <rect x="13.5" y="13.5" width="5" height="5" fill="#80DDD5" />
      </svg>

      {!collapsed && (
        <span className="font-display font-bold tracking-tight text-[18px] text-[#091C26]">
          Med<span className="text-[#075E63]">Nex</span>
        </span>
      )}
    </span>
  );
};
