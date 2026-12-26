// Line icons from the design spec: 24x24 view box, stroke 1.2, round caps and joins.
const PATHS: Record<string, import("react").ReactElement> = {
  menu: <path d="M4 7h16M4 12h16M4 17h16" />,
  layers: <path d="M3 8h18v12H3zM8 8V4h8v4M3 12h18M10 12v2h4v-2" />,
  dashboard: <><rect x="3" y="3" width="7.5" height="7.5" rx="1" /><rect x="13.5" y="3" width="7.5" height="7.5" rx="1" /><rect x="3" y="13.5" width="7.5" height="7.5" rx="1" /><rect x="13.5" y="13.5" width="7.5" height="7.5" rx="1" /></>,
  new: <><circle cx="12" cy="12" r="9" /><path d="M10 8.5v7l5.5-3.5z" /></>,
  builder: <><path d="M4 7h10M18 7h2M4 17h2M10 17h10" /><circle cx="16" cy="7" r="2" /><circle cx="8" cy="17" r="2" /></>,
  library: <path d="M5 4h4v16H5zM11 4h4v16h-4zM17.5 5l3 .8-3.5 14-3-.8z" />,
  results: <><path d="M4 20V4M4 20h16" /><path d="M8 15l3.5-4 3 2.5L19 8" /></>,
  compare: <><path d="M4 20V4M4 20h16" /><path d="M8 16l4-5 3 2 4-6" /><path d="M8 12l4-2 3 3 4-1" strokeDasharray="2 2" /></>,
  saved: <path d="M6 3h12v18l-6-4-6 4z" />,
  settings: <><circle cx="12" cy="12" r="3.2" /><path d="M12 2.8l1.6 2.3 2.7-.6.9 2.6 2.6.9-.6 2.7 2.3 1.6-2.3 1.6.6 2.7-2.6.9-.9 2.6-2.7-.6L12 21.2l-1.6-2.3-2.7.6-.9-2.6-2.6-.9.6-2.7L2.5 12l2.3-1.6-.6-2.7 2.6-.9.9-2.6 2.7.6z" /></>,
  help: <><circle cx="12" cy="12" r="9" /><path d="M9.2 9.5a2.8 2.8 0 1 1 4.3 2.3c-1 .6-1.5 1.1-1.5 2.2M12 17v.2" /></>,
  account: <><circle cx="12" cy="12" r="9" /><circle cx="12" cy="10" r="3" /><path d="M6 18.5c1.2-2.4 3.4-3.5 6-3.5s4.8 1.1 6 3.5" /></>,
  // utility icons in the same style
  trash: <path d="M5 7h14M10 7V4h4v3M7 7l1 13h8l1-13M10 11v6M14 11v6" />,
  copy: <><rect x="8" y="8" width="12" height="12" rx="1.5" /><path d="M16 8V5a1 1 0 0 0-1-1H5a1 1 0 0 0-1 1v10a1 1 0 0 0 1 1h3" /></>,
  grip: <path d="M9 6h.01M15 6h.01M9 12h.01M15 12h.01M9 18h.01M15 18h.01" strokeWidth="2.4" />,
  up: <path d="M6 14l6-6 6 6" />, down: <path d="M6 10l6 6 6-6" />,
  check: <path d="M5 12.5l4.5 4.5L19 7.5" />, warn: <><path d="M12 3.5l9.5 16.5h-19z" /><path d="M12 10v4.5M12 17.4v.1" /></>,
  cross: <path d="M6 6l12 12M18 6L6 18" />, lock: <><rect x="5" y="11" width="14" height="9" rx="1.5" /><path d="M8 11V8a4 4 0 0 1 8 0v3" /></>,
  star: <path d="M12 3.5l2.6 5.4 5.9.8-4.3 4.1 1 5.9-5.2-2.8-5.2 2.8 1-5.9-4.3-4.1 5.9-.8z" />,
  download: <path d="M12 4v11M7.5 10.5L12 15l4.5-4.5M5 20h14" />,
  pulse: <path d="M3 12h4l2.5-6 4 12 2.5-6H21" />,
  eye: <><path d="M2.5 12S6 5.5 12 5.5 21.5 12 21.5 12 18 18.5 12 18.5 2.5 12 2.5 12z" /><circle cx="12" cy="12" r="3" /></>,
  list: <path d="M8 6.5h12M8 12h12M8 17.5h12M4 6.5h.01M4 12h.01M4 17.5h.01" strokeWidth="1.4" />,
  bell: <><path d="M6 16.5V11a6 6 0 0 1 12 0v5.5l1.5 2h-15z" /><path d="M10 20.5a2 2 0 0 0 4 0" /></>,
  archive: <><rect x="3.5" y="4" width="17" height="4.5" rx="1" /><path d="M5 8.5v11h14v-11M10 12.5h4" /></>,
  scan: <><path d="M4 8V5a1 1 0 0 1 1-1h3M16 4h3a1 1 0 0 1 1 1v3M20 16v3a1 1 0 0 1-1 1h-3M8 20H5a1 1 0 0 1-1-1v-3" /><path d="M7 15l3-4 3 2 4-5" /></>,
  chevron: <path d="M9 6l6 6-6 6" />,
  refresh: <><path d="M20 11a8 8 0 0 0-14.5-4.5L4 8" /><path d="M4 4v4h4M4 13a8 8 0 0 0 14.5 4.5L20 16" /><path d="M20 20v-4h-4" /></>,
  grid: <><rect x="4" y="4" width="7" height="7" rx="1" /><rect x="13" y="4" width="7" height="7" rx="1" /><rect x="4" y="13" width="7" height="7" rx="1" /><rect x="13" y="13" width="7" height="7" rx="1" /></>,
};
export type IconName = keyof typeof PATHS;
export function Icon({ name, size = 18, className = '', stroke }: { name: IconName; size?: number; className?: string; stroke?: string }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke={stroke ?? 'currentColor'} strokeWidth={1.2} strokeLinecap="round" strokeLinejoin="round" className={className} aria-hidden="true">
      {PATHS[name]}
    </svg>
  );
}
export function Logo() {
  return (
    <svg width="29" height="29" viewBox="0 0 29 29" role="img" aria-label="Backtesting Studio">
      <circle cx="14.5" cy="14.5" r="14.5" fill="#000" /><circle cx="10.5" cy="14.5" r="4.6" fill="none" stroke="#fff" strokeWidth="2.3" /><circle cx="18.5" cy="14.5" r="4.6" fill="none" stroke="#fff" strokeWidth="2.3" />
    </svg>
  );
}
export function CalendarIcon() {
  return <svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="var(--muted)" strokeWidth="1.1" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><rect x="1.5" y="2.5" width="13" height="12" rx="1.5" /><path d="M1.5 6h13M5 1v3M11 1v3M4.5 9h1.5M7.3 9h1.5M10 9h1.5M4.5 11.7h1.5M7.3 11.7h1.5" /></svg>;
}
