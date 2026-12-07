import type { SVGProps } from "react";

export type LogoVariant = "chip" | "hex" | "speed" | "circuit";

interface BrandMarkProps extends SVGProps<SVGSVGElement> {
  size?: number;
  variant?: LogoVariant;
}

/**
 * Concept 1 (Default): Quantum Silicon Chip
 * Vi mạch bán dẫn đối xứng với chân chip và lõi số 22 phát sáng
 */
export function QuantumChipMark({ size = 32, ...props }: BrandMarkProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 48 48" fill="none" xmlns="http://www.w3.org/2000/svg" aria-hidden {...props}>
      <defs>
        <linearGradient id="c1-grad" x1="0" y1="0" x2="48" y2="48" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor="#2563EB" />
          <stop offset="50%" stopColor="#3B82F6" />
          <stop offset="100%" stopColor="#06B6D4" />
        </linearGradient>
      </defs>
      {/* Pins */}
      <rect x="2" y="14" width="3" height="4" rx="1" fill="#60A5FA" opacity="0.85" />
      <rect x="2" y="22" width="3" height="4" rx="1" fill="#60A5FA" opacity="0.85" />
      <rect x="2" y="30" width="3" height="4" rx="1" fill="#60A5FA" opacity="0.85" />
      <rect x="43" y="14" width="3" height="4" rx="1" fill="#60A5FA" opacity="0.85" />
      <rect x="43" y="22" width="3" height="4" rx="1" fill="#60A5FA" opacity="0.85" />
      <rect x="43" y="30" width="3" height="4" rx="1" fill="#60A5FA" opacity="0.85" />
      {/* Body */}
      <rect x="6" y="6" width="36" height="36" rx="10" fill="url(#c1-grad)" />
      <rect x="10" y="10" width="28" height="28" rx="7" fill="#0F172A" fillOpacity="0.25" stroke="#FFFFFF" strokeOpacity="0.2" strokeWidth="1" />
      {/* Dynamic 22 */}
      <path d="M15 17C15 15.3431 16.3431 14 18 14H20.5C21.8807 14 23 15.1193 23 16.5C23 17.5 22.2 18.5 21 19.3L16 23H23V25H15V23.5L20.2 19.2C20.8 18.7 21.2 18.1 21.2 17.2C21.2 16.6 20.7 15.9 20 15.9H17.8C17 15.9 16.5 16.4 16.5 17H15Z" fill="#FFFFFF" />
      <path d="M25 17C25 15.3431 26.3431 14 28 14H30.5C31.8807 14 33 15.1193 33 16.5C33 17.5 32.2 18.5 31 19.3L26 23H33V25H25V23.5L30.2 19.2C30.8 18.7 31.2 18.1 31.2 17.2C31.2 16.6 30.7 15.9 30 15.9H27.8C27 15.9 26.5 16.4 26.5 17H25Z" fill="#38BDF8" />
      {/* Circuit lines */}
      <circle cx="24" cy="31" r="1.5" fill="#38BDF8" />
      <line x1="17" y1="31" x2="22.5" y2="31" stroke="#38BDF8" strokeWidth="1.2" strokeLinecap="round" />
      <line x1="25.5" y1="31" x2="31" y2="31" stroke="#38BDF8" strokeWidth="1.2" strokeLinecap="round" />
    </svg>
  );
}

/**
 * Concept 2: Hexa-Core Velocity
 * Hình lục giác bảo vệ, phong cách phần cứng cao cấp & gaming
 */
export function HexaCoreMark({ size = 32, ...props }: BrandMarkProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 48 48" fill="none" xmlns="http://www.w3.org/2000/svg" aria-hidden {...props}>
      <defs>
        <linearGradient id="c2-hex" x1="0" y1="0" x2="48" y2="48" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor="#4F46E5" />
          <stop offset="100%" stopColor="#2563EB" />
        </linearGradient>
      </defs>
      <polygon points="24,3 43,14 43,34 24,45 5,34 5,14" fill="url(#c2-hex)" />
      <polygon points="24,6 40,15.5 40,32.5 24,42 8,32.5 8,15.5" stroke="#FFFFFF" strokeOpacity="0.25" strokeWidth="1.5" fill="none" />
      <path d="M15 18C15 15.5 17 14 20 14C22.5 14 24 15.2 24 17C24 18.5 22.8 19.8 21.2 21L17.5 24.5H24V27H14.5V25L19.5 20.5C20.5 19.6 21 18.8 21 17.5C21 16.5 20.3 16 19.5 16C18.2 16 17.5 16.8 17.5 18H15Z" fill="#FFFFFF" />
      <path d="M26 18C26 15.5 28 14 31 14C33.5 14 35 15.2 35 17C35 18.5 33.8 19.8 32.2 21L28.5 24.5H35V27H25.5V25L30.5 20.5C31.5 19.6 32 18.8 32 17.5C32 16.5 31.3 16 30.5 16C29.2 16 28.5 16.8 28.5 18H26Z" fill="#38BDF8" />
      <polygon points="24,38 27,33 21,33" fill="#38BDF8" />
    </svg>
  );
}

/**
 * Concept 3: FastForward Monogram
 * Mũi tên kép tốc độ >> kết hợp số 22 tối giản
 */
export function FastForwardMark({ size = 32, ...props }: BrandMarkProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 48 48" fill="none" xmlns="http://www.w3.org/2000/svg" aria-hidden {...props}>
      <defs>
        <linearGradient id="c3-g1" x1="8" y1="8" x2="32" y2="40" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor="#0284C7" />
          <stop offset="100%" stopColor="#2563EB" />
        </linearGradient>
        <linearGradient id="c3-g2" x1="16" y1="8" x2="44" y2="40" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor="#38BDF8" />
          <stop offset="100%" stopColor="#06B6D4" />
        </linearGradient>
      </defs>
      <rect x="3" y="3" width="42" height="42" rx="12" fill="#0F172A" stroke="#1E293B" strokeWidth="2" />
      <path d="M12 16C12 13 14 11 17.5 11C21 11 23 13 23 15.5C23 18 20.5 20.5 18 22.5L13 26.5H23V29.5H11V27L17 22C19.5 20 20 18.5 20 16.5C20 15 19 13.8 17.5 13.8C15.8 13.8 15 14.8 15 16H12Z" fill="url(#c3-g1)" />
      <path d="M24 16C24 13 26 11 29.5 11C33 11 35 13 35 15.5C35 18 32.5 20.5 30 22.5L25 26.5H35V29.5H23V27L29 22C31.5 20 32 18.5 32 16.5C32 15 31 13.8 29.5 13.8C27.8 13.8 27 14.8 27 16H24Z" fill="url(#c3-g2)" />
      <circle cx="15" cy="34" r="1.5" fill="#38BDF8" />
      <circle cx="24" cy="34" r="1.5" fill="#38BDF8" />
      <circle cx="33" cy="34" r="1.5" fill="#38BDF8" />
    </svg>
  );
}

/**
 * Concept 4: Infinite Circuit Matrix
 * Vòng tuần hoàn liên tục kết nối chuỗi cung ứng linh kiện và bán hàng đa kênh
 */
export function InfiniteCircuitMark({ size = 32, ...props }: BrandMarkProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 48 48" fill="none" xmlns="http://www.w3.org/2000/svg" aria-hidden {...props}>
      <defs>
        <linearGradient id="c4-loop" x1="4" y1="24" x2="44" y2="24" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor="#10B981" />
          <stop offset="50%" stopColor="#06B6D4" />
          <stop offset="100%" stopColor="#3B82F6" />
        </linearGradient>
      </defs>
      <circle cx="24" cy="24" r="21" fill="#04121E" stroke="url(#c4-loop)" strokeWidth="2" />
      <path d="M14 28C14 28 12 25 12 21C12 16.5 15.5 14 19 14C23.5 14 26 19 28 22C30 25 32 28 35.5 28C39 28 41 25.5 41 22C41 18 38 15 35 15" stroke="url(#c4-loop)" strokeWidth="3" strokeLinecap="round" />
      <circle cx="12" cy="21" r="3" fill="#10B981" />
      <circle cx="35" cy="15" r="3" fill="#3B82F6" />
      <circle cx="24" cy="21" r="2" fill="#06B6D4" />
      <text x="24" y="36" textAnchor="middle" fill="#FFFFFF" fontSize="10" fontWeight="900" letterSpacing="1">22</text>
    </svg>
  );
}

/**
 * Unified Component: cho phép chuyển đổi logo dễ dàng qua prop variant
 */
export function BrandMark({ size = 30, variant = "chip", ...props }: BrandMarkProps) {
  switch (variant) {
    case "hex":
      return <HexaCoreMark size={size} {...props} />;
    case "speed":
      return <FastForwardMark size={size} {...props} />;
    case "circuit":
      return <InfiniteCircuitMark size={size} {...props} />;
    case "chip":
    default:
      return <QuantumChipMark size={size} {...props} />;
  }
}
