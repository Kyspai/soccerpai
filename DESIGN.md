# SOCCERPAI — Editorial Design System (`DESIGN.md`)

Anti-AI-slop visual specification inspired by *The Athletic*, *FourFourTwo*, *Opta*, and Swiss print editorial systems (incorporating rules from `pbakaus/impeccable`, `Leonxlnx/taste-skill`, and `VoltAgent/awesome-design-md`).

## Banned AI-Slop Patterns
- **NO** large rounded glassmorphism cards (`border-radius > 8px`, `rgba` floating boxes).
- **NO** neon `box-shadow` glows, radial spotlight blobs, or purple/cyan gradients.
- **NO** rounded pill badges (`border-radius: 999px`) floating above headings.
- **NO** generic faint CSS grids (`linear-gradient(rgba(255,255,255,0.035)...)`).
- **NO** emojis inside graphic chrome.
- **NO** centered-everything SaaS layouts.

## Core Editorial Tokens
- **Surfaces (Alternating Print Rhythm):**
  - Matte Carbon Print: `#0E1014` (surface `#15181E`, hairline `#2A2F3A`, ink `#F4F1EA`, muted `#8B92A0`)
  - Archival Sports Paper: `#F2EFE9` (surface `#E8E3D9`, hairline `#C9C2B4`, ink `#111318`, muted `#5A5F6B`)
- **Typography (3-Voice Editorial Contrast):**
  - Display Headlines: `DejaVu Serif`, bold/900, tight tracking (`-0.03em`), left-aligned.
  - Data / Index / Years: `DejaVu Sans Mono`, uppercase, tabular numerals, `letter-spacing: 0.12em`.
  - Body / Labels: `DejaVu Sans`, clean grotesque, crisp weight hierarchy.
- **Geometry & Tactility:**
  - Sharp architectural corners (`0px`–`4px`), `1px` solid hairlines, single `6px` solid club-color ink bar.
  - Subtle SVG paper/film grain (`feTurbulence`, `opacity: 0.04`) for tactile print feel.
