export default function NavIcon({ name, className = '', size = 16 }) {
  const props = {
    width: size,
    height: size,
    viewBox: '0 0 20 20',
    fill: 'none',
    stroke: 'currentColor',
    strokeWidth: '1.6',
    strokeLinecap: 'round',
    strokeLinejoin: 'round',
    className,
    'aria-hidden': 'true',
    focusable: 'false',
  };

  switch (name) {
    case 'overview':
      return (
        <svg {...props}>
          <rect x="2.5" y="2.5" width="6.25" height="6.25" rx="1.5" />
          <rect x="11.25" y="2.5" width="6.25" height="6.25" rx="1.5" />
          <rect x="2.5" y="11.25" width="6.25" height="6.25" rx="1.5" />
          <rect x="11.25" y="11.25" width="6.25" height="6.25" rx="1.5" />
        </svg>
      );
    case 'assessment':
      return (
        <svg {...props}>
          <path d="M10 2.5L16.25 4.8V9.6C16.25 13.5 13.55 16.25 10 17.5C6.45 16.25 3.75 13.5 3.75 9.6V4.8L10 2.5Z" />
          <path d="M10 7.25V12.75" />
          <path d="M7.25 10H12.75" />
        </svg>
      );
    case 'history':
      return (
        <svg {...props}>
          <path d="M3.5 10A6.5 6.5 0 1 0 5.4 5.4L3.5 7.25" />
          <path d="M3.5 3.75V7.25H7" />
          <path d="M10 6.5V10L12.5 11.5" />
        </svg>
      );
    case 'inventory':
      return (
        <svg {...props}>
          <path d="M10 2.5L17 6.25L10 10L3 6.25L10 2.5Z" />
          <path d="M3 10L10 13.75L17 10" />
          <path d="M3 13.75L10 17.5L17 13.75" />
        </svg>
      );
    case 'website':
      return (
        <svg {...props}>
          <circle cx="10" cy="10" r="7.25" />
          <path d="M2.9 10H17.1" />
          <path d="M10 2.75C12.1 4.95 13.15 7.38 13.15 10C13.15 12.62 12.1 15.05 10 17.25C7.9 15.05 6.85 12.62 6.85 10C6.85 7.38 7.9 4.95 10 2.75Z" />
        </svg>
      );
    case 'vulnerabilities':
      return (
        <svg {...props}>
          <path d="M10 3.2L17.1 15.8H2.9L10 3.2Z" />
          <path d="M10 8V11.4" />
          <circle cx="10" cy="13.8" r="0.6" fill="currentColor" stroke="none" />
        </svg>
      );
    case 'intel':
      return (
        <svg {...props}>
          <circle cx="9" cy="9" r="5.5" />
          <path d="M13.2 13.2L17 17" />
          <path d="M7.2 9H10.8" />
          <path d="M9 7.2V10.8" />
        </svg>
      );
    case 'remediation':
      return (
        <svg {...props}>
          <path d="M12.2 3.2A4 4 0 0 0 8.8 8.9L3.6 14.1A1.6 1.6 0 0 0 5.9 16.4L11.1 11.2A4 4 0 0 0 16.8 7.8L14.2 10.4L11.6 9.8L11 7.2L13.6 4.6" />
        </svg>
      );
    case 'assistant':
      return (
        <svg {...props}>
          <path d="M10 2.75L11.65 7.35L16.25 9L11.65 10.65L10 15.25L8.35 10.65L3.75 9L8.35 7.35L10 2.75Z" />
          <path d="M15.25 14L15.85 15.4L17.25 16L15.85 16.6L15.25 18L14.65 16.6L13.25 16L14.65 15.4L15.25 14Z" />
        </svg>
      );
    case 'reports':
      return (
        <svg {...props}>
          <path d="M5.25 2.75H11.5L15.25 6.5V17.25H5.25V2.75Z" />
          <path d="M11.25 2.75V6.75H15.25" />
          <path d="M7.75 10.5H12.75" />
          <path d="M7.75 13.75H11.25" />
        </svg>
      );
    case 'notifications':
      return (
        <svg {...props}>
          <path d="M10 2.75C7.4 2.75 5.5 4.7 5.5 7.3V10.6L3.9 13.5H16.1L14.5 10.6V7.3C14.5 4.7 12.6 2.75 10 2.75Z" />
          <path d="M8.3 15.8A1.9 1.9 0 0 0 11.7 15.8" />
        </svg>
      );
    case 'settings':
      return (
        <svg {...props}>
          <line x1="3.5" y1="6" x2="16.5" y2="6" />
          <line x1="3.5" y1="10" x2="16.5" y2="10" />
          <line x1="3.5" y1="14" x2="16.5" y2="14" />
          <circle cx="7" cy="6" r="1.75" fill="var(--surface)" />
          <circle cx="13" cy="10" r="1.75" fill="var(--surface)" />
          <circle cx="8.5" cy="14" r="1.75" fill="var(--surface)" />
        </svg>
      );
    case 'admin':
      return (
        <svg {...props}>
          <path d="M10 2.5L16.25 4.8V9.6C16.25 13.5 13.55 16.25 10 17.5C6.45 16.25 3.75 13.5 3.75 9.6V4.8L10 2.5Z" />
          <path d="M7.5 10L9.2 11.7L12.75 8.1" />
        </svg>
      );
    case 'profile':
      return (
        <svg {...props}>
          <circle cx="10" cy="6.8" r="3.1" />
          <path d="M3.75 16.75C4.5 13.6 7 11.9 10 11.9C13 11.9 15.5 13.6 16.25 16.75" />
        </svg>
      );
    case 'menu':
      return (
        <svg {...props}>
          <line x1="3.25" y1="5.5" x2="16.75" y2="5.5" />
          <line x1="3.25" y1="10" x2="16.75" y2="10" />
          <line x1="3.25" y1="14.5" x2="16.75" y2="14.5" />
        </svg>
      );
    case 'close':
      return (
        <svg {...props}>
          <path d="M5 5L15 15" />
          <path d="M15 5L5 15" />
        </svg>
      );
    case 'search':
      return (
        <svg {...props}>
          <circle cx="9" cy="9" r="5.5" />
          <path d="M13.2 13.2L17 17" />
        </svg>
      );
    case 'sun':
      return (
        <svg {...props}>
          <circle cx="10" cy="10" r="3.25" />
          <path d="M10 2.5V4.2M10 15.8V17.5M2.5 10H4.2M15.8 10H17.5M4.7 4.7L5.9 5.9M14.1 14.1L15.3 15.3M15.3 4.7L14.1 5.9M5.9 14.1L4.7 15.3" />
        </svg>
      );
    case 'moon':
      return (
        <svg {...props}>
          <path d="M15.6 11.8A6 6 0 1 1 8.2 4.4A4.75 4.75 0 0 0 15.6 11.8Z" />
        </svg>
      );
    case 'contrast':
      return (
        <svg {...props}>
          <circle cx="10" cy="10" r="7" />
          <path d="M10 3A7 7 0 0 1 10 17V3Z" fill="currentColor" stroke="none" />
        </svg>
      );
    case 'system':
      return (
        <svg {...props}>
          <rect x="2.75" y="3.5" width="14.5" height="9.75" rx="1.6" />
          <path d="M7 16.5H13" />
          <path d="M10 13.25V16.5" />
        </svg>
      );
    case 'logout':
      return (
        <svg {...props}>
          <path d="M7.5 3.5H4.5A1.5 1.5 0 0 0 3 5V15A1.5 1.5 0 0 0 4.5 16.5H7.5" />
          <path d="M12.75 6.5L16.5 10L12.75 13.5" />
          <path d="M7.25 10H16.25" />
        </svg>
      );
    case 'upload':
      return (
        <svg {...props}>
          <path d="M10 12.75V3.5" />
          <path d="M6.25 7.25L10 3.5L13.75 7.25" />
          <path d="M3.25 12.75V15A1.75 1.75 0 0 0 5 16.75H15A1.75 1.75 0 0 0 16.75 15V12.75" />
        </svg>
      );
    case 'folder':
      return (
        <svg {...props}>
          <path d="M2.75 5.25A1.5 1.5 0 0 1 4.25 3.75H7.75L9.5 5.75H15.75A1.5 1.5 0 0 1 17.25 7.25V14.75A1.5 1.75 0 0 1 15.75 16.25H4.25A1.5 1.5 0 0 1 2.75 14.75V5.25Z" />
        </svg>
      );
    case 'file':
      return (
        <svg {...props}>
          <path d="M5.25 2.75H11.5L15.25 6.5V17.25H5.25V2.75Z" />
          <path d="M11.25 2.75V6.75H15.25" />
        </svg>
      );
    case 'clock':
      return (
        <svg {...props}>
          <circle cx="10" cy="10" r="7" />
          <path d="M10 6V10L12.75 11.75" />
        </svg>
      );
    case 'lock':
      return (
        <svg {...props}>
          <rect x="4" y="9" width="12" height="8" rx="1.8" />
          <path d="M6.75 9V6.5A3.25 3.25 0 0 1 13.25 6.5V9" />
        </svg>
      );
    case 'eye':
      return (
        <svg {...props}>
          <path d="M2.25 10C3.9 6.75 6.75 5 10 5C13.25 5 16.1 6.75 17.75 10C16.1 13.25 13.25 15 10 15C6.75 15 3.9 13.25 2.25 10Z" />
          <circle cx="10" cy="10" r="2.5" />
        </svg>
      );
    case 'eyeOff':
      return (
        <svg {...props}>
          <path d="M3 3L17 17" />
          <path d="M8.1 5.3A7.8 7.8 0 0 1 10 5C13.25 5 16.1 6.75 17.75 10A11.8 11.8 0 0 1 14.8 13.4" />
          <path d="M11.9 14.7A7.8 7.8 0 0 1 10 15C6.75 15 3.9 13.25 2.25 10A12 12 0 0 1 5.3 6.5" />
        </svg>
      );
    case 'arrowRight':
      return (
        <svg {...props}>
          <path d="M4 10H16" />
          <path d="M11.25 5.25L16 10L11.25 14.75" />
        </svg>
      );
    case 'chevronDown':
      return (
        <svg {...props}>
          <path d="M5.25 7.75L10 12.5L14.75 7.75" />
        </svg>
      );
    case 'external':
      return (
        <svg {...props}>
          <path d="M11 3.5H16.5V9" />
          <path d="M16.25 3.75L9.5 10.5" />
          <path d="M14.5 11.5V15A1.5 1.5 0 0 1 13 16.5H5A1.5 1.5 0 0 1 3.5 15V7A1.5 1.5 0 0 1 5 5.5H8.5" />
        </svg>
      );
    case 'shield':
      return (
        <svg {...props}>
          <path d="M10 2.5L16.25 4.8V9.6C16.25 13.5 13.55 16.25 10 17.5C6.45 16.25 3.75 13.5 3.75 9.6V4.8L10 2.5Z" />
        </svg>
      );
    case 'check':
      return (
        <svg {...props}>
          <path d="M4.25 10.5L8.25 14.5L15.75 6" />
        </svg>
      );
    case 'sidebar':
      return (
        <svg {...props}>
          <rect x="2.75" y="3.5" width="14.5" height="13" rx="1.8" />
          <line x1="7.25" y1="3.5" x2="7.25" y2="16.5" />
        </svg>
      );
    case 'case':
      return (
        <svg {...props}>
          <path d="M4.75 3.25H15.25V16.75H4.75V3.25Z" />
          <path d="M7.5 7.25H12.5" />
          <path d="M7.5 10.25H12.5" />
          <path d="M7.5 13.25H10.5" />
        </svg>
      );
    case 'package':
      return (
        <svg {...props}>
          <path d="M10 2.5L16.5 6.1V13.9L10 17.5L3.5 13.9V6.1L10 2.5Z" />
          <path d="M3.5 6.1L10 9.75L16.5 6.1" />
          <path d="M10 9.75V17.5" />
        </svg>
      );
    case 'alert':
      return (
        <svg {...props}>
          <circle cx="10" cy="10" r="7.25" />
          <path d="M10 6.5V10.5" />
          <circle cx="10" cy="13.5" r="0.6" fill="currentColor" stroke="none" />
        </svg>
      );
    case 'activity':
      return (
        <svg {...props}>
          <path d="M2.5 10H5.6L7.9 4.5L11.7 15.5L14.2 10H17.5" />
        </svg>
      );
    case 'cpu':
      return (
        <svg {...props}>
          <rect x="5.5" y="5.5" width="9" height="9" rx="1.5" />
          <path d="M8 2.75V5.5M12 2.75V5.5M8 14.5V17.25M12 14.5V17.25M2.75 8H5.5M2.75 12H5.5M14.5 8H17.25M14.5 12H17.25" />
        </svg>
      );
    case 'server':
      return (
        <svg {...props}>
          <rect x="3" y="3.25" width="14" height="5.5" rx="1.5" />
          <rect x="3" y="11.25" width="14" height="5.5" rx="1.5" />
          <circle cx="6.25" cy="6" r="0.7" fill="currentColor" stroke="none" />
          <circle cx="6.25" cy="14" r="0.7" fill="currentColor" stroke="none" />
        </svg>
      );
    case 'database':
      return (
        <svg {...props}>
          <ellipse cx="10" cy="5" rx="6.5" ry="2.25" />
          <path d="M3.5 5V15C3.5 16.24 6.41 17.25 10 17.25C13.59 17.25 16.5 16.24 16.5 15V5" />
          <path d="M3.5 10C3.5 11.24 6.41 12.25 10 12.25C13.59 12.25 16.5 11.24 16.5 10" />
        </svg>
      );
    case 'users':
      return (
        <svg {...props}>
          <circle cx="7.75" cy="7.25" r="2.75" />
          <path d="M2.75 16.25C3.4 13.7 5.35 12.1 7.75 12.1C10.15 12.1 12.1 13.7 12.75 16.25" />
          <path d="M13.25 5.1A2.4 2.4 0 0 1 13.25 9.6" />
          <path d="M14.6 12.5A4.2 4.2 0 0 1 17.25 16.25" />
        </svg>
      );
    case 'terminal':
      return (
        <svg {...props}>
          <rect x="2.75" y="3.5" width="14.5" height="13" rx="1.8" />
          <path d="M6.25 8L8.75 10.25L6.25 12.5" />
          <path d="M10.5 12.5H13.75" />
        </svg>
      );
    case 'key':
      return (
        <svg {...props}>
          <circle cx="7" cy="11" r="3.25" />
          <path d="M9.4 8.7L15.75 2.75" />
          <path d="M13.5 5L15.5 7" />
        </svg>
      );
    default:
      return null;
  }
}
