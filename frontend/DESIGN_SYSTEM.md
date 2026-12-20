# SentinelForge X interface system

## Direction

The interface uses a restrained security-operations visual language: graphite surfaces, clear typographic hierarchy, and signal colors reserved for verified status and actionable findings. Real assessment output remains the source of every dashboard metric. Decorative visuals never imply a scan result or security score.

## Tokens and type

- Dark foundation: `#0b0f14` background, `#121922` surface, `#e9f1f5` primary text.
- Signal accent: `#7adfc8`; amber and coral are reserved for warnings and findings.
- Light mode uses the existing neutral surface palette; high-contrast mode uses black surfaces, white text, and yellow focus/action accents.
- Use the system UI sans-serif stack for product text and a system monospace stack for technical identifiers and event output. No remote font requests.
- Use the existing spacing rhythm and compact panel layout; reserve larger display type for page titles and the sign-in statement.

## Interaction and accessibility

- Navigation, search, assessment, history, and account features remain connected to existing application state and APIs.
- Appearance cycles through system, light, dark, and high-contrast modes and persists in local storage.
- Keyboard focus is visible, a skip-to-content link is available, and reduced-motion preferences are respected by existing transitions.
- Status is communicated with text as well as color. Upload limitations and unsupported capabilities remain explicit.
- The custom SVG mark is decorative where adjacent brand text provides the name; `app/icon.svg` supplies the browser icon.

## Responsive and performance rules

- The existing sidebar collapses into the responsive navigation on smaller screens; assessment findings and forms reflow without horizontal scrolling.
- Keep ambient visuals static and CSS-based. Avoid loading WebGL solely for branding or dashboard decoration.
- Existing live metrics, scan stages, findings, and history continue to come from the backend. Empty states remain honest and actionable.
- Do not add a UI framework or animation package for the redesign; the project already contains the required runtime dependencies.
