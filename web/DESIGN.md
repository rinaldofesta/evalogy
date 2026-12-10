# Evalogy Web Design System

Evalogy is a reliability instrument. Every screen reads like a well-set document: what it is, the one thing to do, and the result.

## Principles

- **Whitespace and alignment carry structure.** Prefer spacing and 1px hairline rules over stacked boxes. Never nest cards inside cards.
- **Colour means something.** Neutral surfaces and ink carry the chrome. One primary accent marks the primary action and interactive focus. Semantic verdict colours appear only for evaluation outcomes (`reliable`, `inconsistent`, `unreliable`) and connection health.
- **No AI-slop.** No purple or indigo accents, no gradients or gradient text, no ambient glows or glassmorphism chrome, no emoji, no decorative icons on labels, no badge confetti, no drop shadows on resting surfaces.
- **Data is calm and legible.** All numbers use `tabular-nums`. Charts are thin and quiet; multi-series charts include a legend and pair colour with pattern or shape so identity never relies on colour alone.
- **Both themes are first-class.** Dark is default on `:root`; light activates via `[data-theme="light"]`. Do not use Tailwind `dark:` utilities in components — express every surface through CSS custom properties.

## Typography

Zero webfont downloads. Native system stacks keep legibility crisp and bundle assets small.

| Role | Family token | Stack |
| --- | --- | --- |
| Text & Display | `--font-sans` / `--font-display` | `system-ui, -apple-system, "Segoe UI", Roboto, sans-serif` |
| Numbers, Code & Meta | `--font-mono` | `ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, "Liberation Mono", monospace` |

### Type Scale

| Step | Size / Line-height | Weight & Tracking | Use |
| --- | --- | --- | --- |
| Verdict / Display | `2rem–2.25rem` / `1.12` | `600`, `-0.025em` | Report verdict clause |
| Composer | `1.5rem–1.75rem` / `1.55` | `500`, `-0.015em` | Run sentence controls |
| Page Title | `1.5rem–1.75rem` / `1.2` | `600`, `-0.02em` | View `<h1>` |
| Section Heading | `1rem` / `1.35` | `600`, `-0.01em` | Dialog titles, Details disclosure |
| Body | `0.875rem` / `1.55` | `400`, `0` | Default copy, controls, rows |
| Caption / Meta | `0.75rem` / `1.45` | `400`, `0` | Hints, timestamps, chart values |
| Eyebrow / Label | `0.6875rem` / `1.3` | `500`, `+0.10em`, uppercase | Section eyebrows, metric labels |

## Spacing & Layout

Base unit: `4px` (`0.25rem`).

- **Shared left rail:** Header and `<main>` share `max-w-5xl` (`1024px`) with `px-6 md:px-10` horizontal padding so brand and page headlines align on one vertical axis.
- **Vertical page padding:** `py-8 md:py-12`.
- **Section rhythm:** `32px–48px` (`mt-8` to `mt-12`, `space-y-10`).
- **Component padding:** `16px–24px` (`p-4` to `p-6`).
- **Control & row rhythm:** `8px–16px` (`gap-2` to `gap-4`).

## Radii

Base `--radius: 0.625rem` (`10px`).

| Token | Value | Use |
| --- | --- | --- |
| `--radius-xs` | `3px` | Answer mosaic tiles |
| `--radius-sm` | `6px` | Badges, compact pills |
| `--radius-md` | `8px` | Buttons, inputs, native selects, hover rows |
| `--radius-lg` | `10px` | Quiet surfaces, dialogs, popovers |
| `rounded-full` | `9999px` | Thin chart bars and status indicators |

## Colour Roles & Contrast (WCAG AA)

Every text token achieves at least **5.2:1** against every surface token (`background`, `panel`, `raised`, `sunken`) in both themes, exceeding WCAG AA (4.5:1 for normal text).

| Role | Token | Dark (`:root`) | Light (`[data-theme="light"]`) |
| --- | --- | --- | --- |
| Canvas (L0) | `--background` | `#0e0f11` | `#f8f9fa` |
| Surface (L1) | `--panel` / `--card` | `#16171a` | `#ffffff` |
| Subtle fill / track (L2) | `--raised` / `--muted` | `#1f2126` | `#eff1f4` |
| Recessed chrome | `--sunken` | `#0a0b0d` | `#f2f3f5` |
| Hairline divider | `--line` / `--border` | `#282b32` | `#e3e5e9` |
| Control border | `--line-strong` / `--input` | `#383c46` | `#cfd3db` |
| Primary ink | `--foreground` | `#f2f3f5` | `#111317` |
| Secondary ink | `--muted-foreground` | `#a6acb8` | `#4b515e` |
| Tertiary ink | `--faint` | `#8e95a3` | `#5d6472` |
| Primary action | `--primary` | `#5c9eff` | `#0a5bd3` |
| Primary action ink | `--primary-foreground` | `#08111f` | `#ffffff` |
| Verdict: reliable | `--verdict-reliable` | `#3dd68c` | `#13733d` |
| Verdict: inconsistent | `--verdict-inconsistent` | `#f0b429` | `#944f00` |
| Verdict: unreliable / destructive | `--verdict-unreliable` | `#f67872` | `#bd1e24` |
| Chart series A | `--series-a` | `var(--primary)` | `var(--primary)` |
| Chart series B | `--series-b` | `var(--faint)` | `var(--faint)` |

## Elevation

- **L0 Canvas (`bg-background`):** Page ground. No shadow.
- **L1 Quiet Surface (`bg-panel` + `1px border-line`):** Single-level containment where needed (mosaic panel, provider forms, modal sheets). No shadow, never nested inside another L1 surface.
- **L2 Floating Layer (`bg-popover` + `shadow-float`):** Dialogs, alert dialogs, select popovers, tooltips, toasts. Uses `--shadow-float` only here.

## Motion

Short, purposeful, and disabled under `prefers-reduced-motion: reduce`.

| Token | Duration | Easing | Use |
| --- | --- | --- | --- |
| `--duration-fast` | `120ms` | `cubic-bezier(0.2, 0.8, 0.2, 1)` | Hover, border, colour shifts |
| `--duration-base` | `180ms` | `cubic-bezier(0.2, 0.8, 0.2, 1)` | Disclosures, dialogs, popovers |
| `--duration-data` | `300ms` | `cubic-bezier(0.2, 0.8, 0.2, 1)` | Mosaic tile resolution |

## Data Visualisation Rules

- **GapBar:** Thin (`6px–8px`) track with solid fill (`pass^k`), fine diagonal amber hatch (`mean - pass^k`), and empty remainder. Paired with a legend matching each texture (`right every time`, `only sometimes`, `never`).
- **VerdictMosaic:** Square grid (`questions × repeats`) encoding state by both tone and pattern — quiet bordered cell for pending, tinted cell with centre mark for pass, tinted cell with diagonal hairline for fail.
- **CategoryBars:** Thin (`6px`) bars with right-aligned `tabular-nums` percentages. When two or more series are present, render a top legend and pair colour with distinct bar patterns (solid for series A, diagonal stripe for series B, vertical tick for series C+).
