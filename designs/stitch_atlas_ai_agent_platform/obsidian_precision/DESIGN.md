---
name: Obsidian Precision
colors:
  surface: '#131315'
  surface-dim: '#131315'
  surface-bright: '#39393b'
  surface-container-lowest: '#0e0e10'
  surface-container-low: '#1c1b1d'
  surface-container: '#201f22'
  surface-container-high: '#2a2a2c'
  surface-container-highest: '#353437'
  on-surface: '#e5e1e4'
  on-surface-variant: '#c7c4d7'
  inverse-surface: '#e5e1e4'
  inverse-on-surface: '#313032'
  outline: '#908fa0'
  outline-variant: '#464554'
  surface-tint: '#c0c1ff'
  primary: '#c0c1ff'
  on-primary: '#1000a9'
  primary-container: '#8083ff'
  on-primary-container: '#0d0096'
  inverse-primary: '#494bd6'
  secondary: '#4cd7f6'
  on-secondary: '#003640'
  secondary-container: '#03b5d3'
  on-secondary-container: '#00424e'
  tertiary: '#4edea3'
  on-tertiary: '#003824'
  tertiary-container: '#00885d'
  on-tertiary-container: '#000703'
  error: '#ffb4ab'
  on-error: '#690005'
  error-container: '#93000a'
  on-error-container: '#ffdad6'
  primary-fixed: '#e1e0ff'
  primary-fixed-dim: '#c0c1ff'
  on-primary-fixed: '#07006c'
  on-primary-fixed-variant: '#2f2ebe'
  secondary-fixed: '#acedff'
  secondary-fixed-dim: '#4cd7f6'
  on-secondary-fixed: '#001f26'
  on-secondary-fixed-variant: '#004e5c'
  tertiary-fixed: '#6ffbbe'
  tertiary-fixed-dim: '#4edea3'
  on-tertiary-fixed: '#002113'
  on-tertiary-fixed-variant: '#005236'
  background: '#131315'
  on-background: '#e5e1e4'
  surface-variant: '#353437'
typography:
  headline-xl:
    fontFamily: Geist
    fontSize: 32px
    fontWeight: '600'
    lineHeight: 40px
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
    lineHeight: 24px
    letterSpacing: -0.015em
  headline-sm:
    fontFamily: Geist
    fontSize: 15px
    fontWeight: '500'
    lineHeight: 20px
    letterSpacing: -0.01em
  body-lg:
    fontFamily: Geist
    fontSize: 15px
    fontWeight: '400'
    lineHeight: 22px
    letterSpacing: -0.005em
  body-md:
    fontFamily: Geist
    fontSize: 13px
    fontWeight: '400'
    lineHeight: 19px
    letterSpacing: 0em
  body-sm:
    fontFamily: Geist
    fontSize: 12px
    fontWeight: '400'
    lineHeight: 16px
    letterSpacing: 0em
  label-code-md:
    fontFamily: JetBrains Mono
    fontSize: 12px
    fontWeight: '500'
    lineHeight: 16px
    letterSpacing: -0.01em
  label-code-sm:
    fontFamily: JetBrains Mono
    fontSize: 11px
    fontWeight: '400'
    lineHeight: 14px
    letterSpacing: 0em
  label-caps:
    fontFamily: JetBrains Mono
    fontSize: 10px
    fontWeight: '600'
    lineHeight: 12px
    letterSpacing: 0.06em
rounded:
  sm: 0.125rem
  DEFAULT: 0.25rem
  md: 0.375rem
  lg: 0.5rem
  xl: 0.75rem
  full: 9999px
spacing:
  gutter: 0.75rem
  gutter-desktop: 1rem
  margin: 0.75rem
  margin-desktop: 1.5rem
  space-xs: 0.25rem
  space-sm: 0.5rem
  space-md: 0.75rem
  space-lg: 1rem
  space-xl: 1.5rem
---

## Brand & Style
This design system defines a high-density, utilitarian luxury aesthetic tailored for power users, developers, and autonomous agent orchestration teams. It bridges the quiet, refined focus of Linear with the conversational depth of modern frontier AI interfaces. 

The visual identity rejects artificial ornament, theatrical gradients, and distracting skeuomorphism in favor of crystalline structure, hyper-legible typographic hierarchy, and tactile operational precision. It delivers an immediate feeling of low-latency control, structural permanence, and telemetry clarity. Surfaces are treated like precision instruments—cool dark minerals framed by sharp micro-borders, with purposeful neon status indicators illuminating agent execution states.

## Colors
The palette is built strictly on deep zinc foundations (`#09090B` surface base with `#18181B` and `#27272A` structural tiers), illuminated with purposeful, high-contrast functional signals.

- **Primary (`#6366F1` - Electric Indigo)**: Primary interaction states, active agent focus, reasoning streams, and decisive system commands.
- **Secondary (`#06B6D4` - Cyan Telemetry)**: Tool invocations, streaming latency, model context tokens, and telemetry diagnostics.
- **Tertiary (`#10B981` - Emerald Server/Active)**: Live socket connections, verified tool execution, completed runs, and health checks.
- **Warning/Pending (`#F59E0B` - Amber Gate)**: Pending human-in-the-loop approvals, elevated permission requests, and rate-limit warnings.
- **Destructive (`#EF4444` - Crimson)**: Fatal runtime panics, severed agents, and process termination.
- **Borders & Dividers**: Crisp hairpins using zinc-800 (`#27272A`) for passive structural boundaries and zinc-700 (`#3F3F46`) for active interactive thresholds.

## Typography
Typographic discipline prioritizes visual density and rapid scanning:
- **Geist** powers the cognitive reading flow: clear conversational responses, configuration titles, and conversational prompts. Tight negative tracking gives titles an engineered, architectural finish.
- **JetBrains Mono** governs the machine boundary: agent execution arguments, tool outputs, payload schemas, JSON AST trees, latency metrics, and keybindings.
- Dynamic size hierarchy ensures high information payload without cognitive friction: chat streams default to 13px/14px for balanced density, while metadata panels compact cleanly to 11px/12px mono.

## Layout & Spacing
The layout implements an elastic multi-pane architectural grid designed for parallel oversight:
- **Three-Tier Workspace Layout**:
  1. *Primary Nav & Host Directory* (220px-260px fixed or collapsible).
  2. *Operational Thread / Canvas* (Flexible central column: 640px min, auto-expanding to 960px max).
  3. *Telemetry, Inspector & Diff Drawer* (340px-440px right panel).
- **Density System**: Grid units use a strict 4px base increment. Padding within list rows and compact controls adheres to `space-xs` and `space-sm` to maintain high screen real estate utility.
- **Form Factors**:
  - *Desktop*: Full 3-pane split with persistent inspector sidebars.
  - *Tablet*: Inspector shifts to an overlay modal slide-over; sidebar docks to an icon rail.
  - *Mobile*: Single active view with bottom action sheets for command execution and agent runtime switches.

## Elevation & Depth
Depth is created through low-contrast outlines and layered surface zinc values rather than diffuse drop shadows.

- **Level 0 (Canvas Base)**: `#09090B` — The structural root.
- **Level 1 (Panels & Rails)**: `#121215` — Outlined by `1px solid #27272A`.
- **Level 2 (Cards, Tools, Code Blocks)**: `#18181B` — Outlined by `1px solid #27272A`, elevating to `#3F3F46` on hover.
- **Level 3 (Command Palette & Popovers)**: `#1F1F23` — Framed with `1px solid #3F3F46`, combined with a tight, dark bounding shadow (`0 12px 32px -4px rgba(0, 0, 0, 0.7)`).
- **Subtle Focus Glows**: Key interactives use an interior 1px ring or an electric indigo 2px outer outline with 0px blur for laser-sharp focus indication.

## Shapes
A controlled, soft-corner geometry (`roundedness: 1`, `4px` standard border-radius) reinforces industrial efficiency and surgical precision. 

Buttons, telemetry chips, code containers, and tool blocks maintain uniform 4px corners (`0.25rem`), expanding only to 8px (`0.5rem`) on master canvas viewports, contextual modals, and command palette shells. Badges and status pills leverage micro-radii (2px to 4px) to retain technical sobriety, avoiding pill-shaped circular bubbles.

## Components

### Buttons & Trigger Controls
- **Primary Action**: Solid `#6366F1` background, white text, 0.25rem radius, height 28px (compact) or 32px (standard), font-weight 500 Geist. Hover state shifts to `#4F46E5`.
- **Secondary / Ghost**: Background transparent, border `1px solid #27272A`, text `#A1A1AA`. Hover brings surface `#27272A` and text `#FAFAFA`.
- **Destructive Stop Button**: `#18181B` base with `1px solid #EF4444`, red icon/label. Used for immediate agent abort.

### Model Pickers & Segmented Controls
- **Segmented Control**: Encased in `#121215` with `1px solid #27272A` padding `2px`. Active item is `#27272A` with crisp white text; inactive items are `#71717A`.
- **Model Selector**: Displays model name in Geist 13px, provider icon, and context window badge (`128k`) in JetBrains Mono 10px.

### Tool Invocation Cards
- Border `1px solid #27272A`, header bar `#18181B` with cyan badge for tool type (`tool: bash`, `tool: web_search`).
- Collapsible payload viewer default-open on error or human verification; default-collapsed with a clean single-line mono summary on success.

### Reasoning & Thought Collapsibles
- Subtle left accent line (`2px solid #6366F1`).
- Muted secondary text (`#71717A`) displaying elapsed generation time (`Thought for 4.2s`) with an animated micro-caret.

### Diff Viewers & Code Blocks
- Split or unified view framed in `#121215`.
- Deletions marked with `#EF4444` background at 15% opacity with red gutter marker; additions in `#10B981` at 15% opacity.
- Top-right copy action and language tag anchored in JetBrains Mono 11px.

### Human-in-the-Loop Approval Banner
- High-priority drawer styled with an amber left edge (`#F59E0B`). Contains the requested permission, command diff, single-stroke hotkeys (`Y` to approve, `N` to deny), and sandbox parameter review.

### Minimal Command Palette
- Floating modal pinned to viewport top-center (margin-top: 15vh).
- Width: 580px, background `#121215`, border `1px solid #3F3F46`.
- Instant-search input with JetBrains Mono shortcut tokens (`⌘K`, `Esc`) right-aligned.