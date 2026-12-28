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
