import type { ReactNode } from "react";

function Icon({ children }: { children: ReactNode }) {
  return (
    <svg className="icon" viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.75"
      strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      {children}
    </svg>
  );
}

export const BackIcon = () => <Icon><path d="M12 4.5 6.5 10l5.500 5.500" /></Icon>;
export const CheckIcon = () => <Icon><path d="m4 10.500 4 4 8-9" /></Icon>;
export const AlertIcon = () => <Icon><path d="M10 3 18 17H2L10 3Zm0 5.500v3.500m0 2.500v.01" /></Icon>;
export const CopyIcon = () => <Icon><path d="M7 7h9v10H7zM13 7V3H4v10h3" /></Icon>;
export const AttentionIcon = () => <Icon><path d="M5 18V3m0 1h11l-2.500 4 2.500 4H5" /></Icon>;
export const CheckFirstIcon = () => <Icon><path d="M10 2.500 16.500 5v5c0 4-3 6.500-6.500 7.500C6.500 16.500 3.500 14 3.500 10V5L10 2.500ZM8 8a2 2 0 1 1 2.500 2v1m-.500 2.500v.01" /></Icon>;
export const QuickIcon = () => <Icon><path d="M11 2.500 4.500 11.500H10l-1 6 6.500-9H10l1-6Z" /></Icon>;
export const RestIcon = () => <Icon><path d="M10 3a7 7 0 1 0 0 14 7 7 0 0 0 0-14ZM7 10h6" /></Icon>;
