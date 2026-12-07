---
name: Atlas Precision AI
colors:
  surface: '#12131a'
  surface-dim: '#12131a'
  surface-bright: '#383941'
  surface-container-lowest: '#0d0e15'
  surface-container-low: '#1a1b22'
  surface-container: '#1e1f26'
  surface-container-high: '#292931'
  surface-container-highest: '#33343c'
  on-surface: '#e3e1ec'
  on-surface-variant: '#c7c4d7'
  inverse-surface: '#e3e1ec'
  inverse-on-surface: '#2f3038'
  outline: '#908fa0'
  outline-variant: '#464554'
  surface-tint: '#c0c1ff'
  primary: '#c0c1ff'
  on-primary: '#1000a9'
  primary-container: '#8083ff'
  on-primary-container: '#0d0096'
  inverse-primary: '#494bd6'
  secondary: '#b8c4ff'
  on-secondary: '#1a2b6a'
  secondary-container: '#334282'
  on-secondary-container: '#a2b1f9'
  tertiary: '#7bd0ff'
  on-tertiary: '#00354a'
  tertiary-container: '#009bd1'
  on-tertiary-container: '#002d40'
  error: '#ffb4ab'
  on-error: '#690005'
  error-container: '#93000a'
  on-error-container: '#ffdad6'
  primary-fixed: '#e1e0ff'
  primary-fixed-dim: '#c0c1ff'
  on-primary-fixed: '#07006c'
  on-primary-fixed-variant: '#2f2ebe'
  secondary-fixed: '#dde1ff'
  secondary-fixed-dim: '#b8c4ff'
  on-secondary-fixed: '#001354'
  on-secondary-fixed-variant: '#334282'
  tertiary-fixed: '#c4e7ff'
  tertiary-fixed-dim: '#7bd0ff'
  on-tertiary-fixed: '#001e2c'
  on-tertiary-fixed-variant: '#004c69'
  background: '#12131a'
  on-background: '#e3e1ec'
  surface-variant: '#33343c'
typography:
  headline-xl:
    fontFamily: Geist
    fontSize: 36px
    fontWeight: '600'
    lineHeight: 44px
    letterSpacing: -0.03em
  headline-xl-mobile:
    fontFamily: Geist
    fontSize: 28px
    fontWeight: '600'
    lineHeight: 36px
    letterSpacing: -0.025em
  headline-lg:
    fontFamily: Geist
    fontSize: 24px
    fontWeight: '600'
    lineHeight: 32px
    letterSpacing: -0.02em
  headline-md:
    fontFamily: Geist
    fontSize: 18px
    fontWeight: '500'
    lineHeight: 26px
    letterSpacing: -0.015em
  headline-sm:
    fontFamily: Geist
    fontSize: 15px
    fontWeight: '500'
    lineHeight: 22px
    letterSpacing: -0.01em
  body-lg:
    fontFamily: Geist
    fontSize: 15px
    fontWeight: '400'
    lineHeight: 24px
    letterSpacing: -0.005em
  body-md:
    fontFamily: Geist
    fontSize: 13px
    fontWeight: '400'
    lineHeight: 20px
    letterSpacing: 0em
  body-sm:
    fontFamily: Geist
    fontSize: 12px
    fontWeight: '400'
    lineHeight: 18px
    letterSpacing: 0.005em
  label-md:
    fontFamily: JetBrains Mono
    fontSize: 12px
    fontWeight: '500'
    lineHeight: 16px
    letterSpacing: 0.02em
  label-sm:
    fontFamily: JetBrains Mono
    fontSize: 11px
    fontWeight: '400'
    lineHeight: 14px
    letterSpacing: 0.03em
  code-block:
    fontFamily: JetBrains Mono
    fontSize: 12px
    fontWeight: '400'
    lineHeight: 20px
    letterSpacing: 0em
rounded:
  sm: 0.125rem
  DEFAULT: 0.25rem
  md: 0.375rem
  lg: 0.5rem
  xl: 0.75rem
  full: 9999px
spacing:
  gutter: 1rem
  gutter-desktop: 1.5rem
  margin: 1rem
  margin-desktop: 2rem
  space-xs: 0.25rem
  space-sm: 0.5rem
  space-md: 0.75rem
  space-lg: 1.25rem
  space-xl: 2rem
---

## Brand & Style

This design system delivers a quiet, utilitarian, and exceptionally disciplined environment tailored for engineers, system architects, and technical operators managing autonomous AI agent pipelines. Influenced by tools like Linear and Raycast, the aesthetic strips away ornamental fluff—avoiding superfluous status badges, nested container cards, and noisy telemetry widgets—in favor of structural clarity, deep spatial contrast, and meticulous optical alignment.

The aesthetic fuses Minimalist Precision with Monastic Functionalism:
- Deep obsidian and charcoal layers anchor the viewport to minimize cognitive fatigue during prolonged operational sessions.
- Sharp, hairline dividers (1px) define structural regions, treating layout grids as technical drafting boards.
- Single-point focus philosophy: a deliberate electric indigo accent punctuates primary actions, state changes, and live agent run loops, preventing ambient distraction.
- Atmospheric restraint over decorative noise: interactions rely on subtle background luminescence and crisp contrast switches rather than aggressive animations or heavy drop shadows.

## Colors

The color palette relies on calibrated obsidian neutrals that provide optical depth without muddiness. Color is treated as information density; saturated hues are strictly functional.

### Surface Architecture
- **Base Canvas (`#09090b`):** The foundational application backdrop, pure and non-distracting.
- **Surface Elevation 1 (`#121214`):** Side navigation, command palettes, and primary panel surfaces.
- **Surface Elevation 2 (`#18181b`):** Interactive inputs, terminal/log views, contextual popovers, and selected list rows.
- **Hairline Structural Borders (`#27272a` / `rgba(255, 255, 255, 0.08)`): Used strictly at 1px width to define clear spatial separation.

### Text Contrast Hierarchy
- **Primary Text (`#fafafa`):** Used for headlines, active execution logs, and dominant inputs.
- **Secondary Text (`#a1a1aa`):** Explanatory subtext, parameter names, and system metrics.
- **Muted Text (`#71717a`):** Timestamps, metadata keys, and inactive affordances.

### Accent & Feedback
- **Electric Indigo (`#6366f1`):** Reserved strictly for high-intent primary executions (e.g., Deploy Agent, Run Pipeline, Commit Changes) and focused input borders.
- **Secondary Violet (`#a5b4fc`):** Subtle text accents, keyboard shortcut badges, and selected item indicators.
- **Status Cyan (`#38bdf8`):** Agent streaming states and network socket connectivity indicators.
- **Semantic Signals:** Errors (`#f43f5e`), Warnings (`#f59e0b`), Success (`#10b981`), rendered with low-saturation backgrounds (`10%` fill) paired with crisp foreground indicators.

## Typography

Typography functions as the primary visual skeleton of the interface. Geist provides a clean, neutral grotesque canvas for dense administrative interfaces, while JetBrains Mono injects mechanical cadence for agent logs, runtime configurations, prompts, and tokens.

- **Tracking:** Headlines use tight negative tracking (`-0.02em` to `-0.03em`) to create a solid, authoritative editorial tone.
- **Monospace Deployment:** JetBrains Mono is not just for code blocks; it handles status keys, runtime counters, parameter labels, latency numbers, and keyboard shortcuts (`⌘K`, `⇧P`).
- **Tabular Figures:** All numeric data points (tokens/sec, execution cost, elapsed runtime) must render with tabular numbers (`font-variant-numeric: tabular-nums`) to prevent optical shift during live updates.

## Layout & Spacing

The layout model is constructed around structural panes rather than floating card elements. The platform adopts a workbench architecture with fixed navigation sidebars, fluid workspace centers, and collapsible inspector panels.

### Layout Philosophy
- **Fixed Workbench & Dividers:** Main workspace partitions adapt via rigid flex panes separated by 1px borders. Outer canvases avoid redundant card padding.
- **Rhythm:** Spacing follows an 8-point base scale refined by 4px sub-increments for compact data tables and multi-parameter configurations.
- **No Floating Nesting:** Secondary information is displayed inline via alternating row fills or subtle divider rules rather than placing cards within cards.

### Breakpoints & Adaptability
- **Desktop (≥ 1280px):** Multi-pane layout: 240px fixed rail nav, fluid agent canvas/editor, 360px collapsible inspect/telemetry drawer.
- **Tablet (768px - 1279px):** Collapsible rail nav to icon-only (56px), main canvas fluid, inspector panel opens as an overlay drawer.
- **Mobile (< 768px):** Single-column stacked stream. Side navigation tucks behind a bottom sheet or modal command overlay. Gutter drops to `1rem` and section margins compress to `1rem`.

## Elevation & Depth

This design system rejects heavy, colored drop shadows in favor of low-contrast outlines, atmospheric backdrops, and surface luminance stepping.

- **Low-Contrast Outlines (Ghost Borders):** Spatial boundaries are strictly established via `1px solid rgba(255, 255, 255, 0.08)` or `#27272a`.
- **Tonal Stepping:** Hierarchy ascends from base canvas (`#09090b`) to interactive workspace items (`#121214`) to active flyouts, menus, and modals (`#18181b`).
- **Glassmorphic Overlays:** Global command bars (`⌘K`), quick-action pallets, and sticky column headers utilize translucent materials: `background: rgba(18, 18, 20, 0.8)` paired with `backdrop-filter: blur(12px)`.
- **Ambient Shadow Character:** In instances where modals or contextual popovers detach from the grid, elevation is applied via an imperceptible, highly diffused black shadow: `0 16px 40px -8px rgba(0, 0, 0, 0.6)`. Shadows are never tinted with saturated colors.

## Shapes

The shape system adopts a tight, high-precision radius (`roundedness: 1`). Rounding is treated as a subtle edge de-harshing mechanism rather than a visual design feature.

- **Buttons, Inputs, Row Selectors:** Standard `0.25rem` (4px) corner radius to ensure crisp alignment with adjacent 1px borders.
- **Panels, Flyouts, Command Palette:** `rounded-lg` (`0.5rem` / 8px) radius to delineate isolated floating context from structural layout panes.
- **Pill Shapes:** Strictly prohibited. Badges, tags, and status dots utilize 4px corners or strict square geometric indicators to maintain an architectural, developer-first silhouette.

## Components

### Buttons
- **Primary:** Background `#6366f1`, text `#ffffff`, font Geist Medium 13px, padding `6px 12px`, radius 4px. Subtle hover brightness (`#4f46e5`). Zero drop shadow. Focus state: `1px solid #a5b4fc` with `2px` offset.
- **Secondary / Ghost:** Background `transparent`, border `1px solid #27272a`, text `#fafafa`. Hover: background `#18181b`, border `rgba(255, 255, 255, 0.15)`.
- **Destructive:** Background `transparent`, border `1px solid rgba(244, 63, 94, 0.2)`, text `#f43f5e`. Hover: background `rgba(244, 63, 94, 0.08)`.

### Inputs & Parameter Fields
- Surface `#121214`, border `1px solid #27272a`, radius 4px. Text 13px Geist, placeholder `#71717a`.
- Focus state: border color `#6366f1`, no glow or outer spread rings.
- Inline labels use JetBrains Mono 11px uppercase in secondary text color (`#a1a1aa`).

### List & Data Grids (Anti-Card Pattern)
- Reject wrapping every item in a bordered card. Items render in edge-to-edge tabular list rows separated by 1px horizontal borders (`#1c1c1f`).
- Row hover: subtle background transition to `#121214`.
- Selected state: background `#18181b` with a 2px left border accent in `#6366f1`.

### Status Indicators & Chips
- Forbid heavy rounded badge pills with loud fills.
- Use a 6px geometric dot (green, yellow, or indigo) paired with an 11px JetBrains Mono text label (`RUNNING`, `IDLE`, `TERMINATED`).
- Micro-badges (e.g., token counts or model versions) use `#18181b` background, `1px solid #27272a`, and muted text `#a1a1aa`.

### Command Palette (`⌘K`)
- Centered modal width 640px. Surface `rgba(18, 18, 20, 0.95)`, `backdrop-filter: blur(16px)`, border `1px solid rgba(255, 255, 255, 0.12)`, radius 8px.
- Integrated search input without outer borders; separates from results via a clean 1px divider.
- Keyboard hints displayed as compact keycaps (`1px solid #27272a`, background `#121214`, font JetBrains Mono 10px).

### Terminal & Agent Stream Console
- Solid `#09090b` canvas with an inset 1px border. Continuous stream logs using `code-block` typography (JetBrains Mono 12px).
- Auto-scroll lock toggles and latency indicators pinned to a minimal top header bar.