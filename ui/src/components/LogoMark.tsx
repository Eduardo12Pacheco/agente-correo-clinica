export interface LogoMarkProps {
  size?: number;
  className?: string;
}

/** Simple ceibo leaf in currentColor (DESIGN §3). */
export function LogoMark({ size = 28, className }: LogoMarkProps) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 32 32"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      className={className}
      aria-hidden
      focusable="false"
    >
      <path
        d="M25.5 5.5c-8.4.3-14.6 3.5-17 8.9-1.6 3.7-.5 7.3 1.9 9.6 2.4 2.4 6 2.5 9.2.7 4.8-2.7 6.2-9.3 5.9-19.2Z"
        fill="currentColor"
        opacity="0.9"
      />
      <path
        d="M8 27c2.6-6.1 6.6-10.4 12-13.2"
        stroke="currentColor"
        strokeWidth="1.8"
        strokeLinecap="round"
      />
    </svg>
  );
}
