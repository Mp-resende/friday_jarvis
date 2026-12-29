---
name: Tactical HUD
colors:
  surface: '#0e1417'
  surface-dim: '#0e1417'
  surface-bright: '#333a3d'
  surface-container-lowest: '#090f12'
  surface-container-low: '#161d1f'
  surface-container: '#1a2123'
  surface-container-high: '#242b2e'
  surface-container-highest: '#2f3639'
  on-surface: '#dde3e7'
  on-surface-variant: '#bbc9cf'
  inverse-surface: '#dde3e7'
  inverse-on-surface: '#2b3134'
  outline: '#859399'
  outline-variant: '#3c494e'
  surface-tint: '#47d6ff'
  primary: '#a5e7ff'
  on-primary: '#003543'
  primary-container: '#00d2ff'
  on-primary-container: '#00566a'
  inverse-primary: '#00677f'
  secondary: '#afc6ff'
  on-secondary: '#002d6d'
  secondary-container: '#548dff'
  on-secondary-container: '#002760'
  tertiary: '#ffd5b7'
  on-tertiary: '#4d2600'
  tertiary-container: '#ffb06e'
  on-tertiary-container: '#7a4000'
  error: '#ffb4ab'
  on-error: '#690005'
  error-container: '#93000a'
  on-error-container: '#ffdad6'
  primary-fixed: '#b6ebff'
  primary-fixed-dim: '#47d6ff'
  on-primary-fixed: '#001f28'
  on-primary-fixed-variant: '#004e60'
  secondary-fixed: '#d9e2ff'
  secondary-fixed-dim: '#afc6ff'
  on-secondary-fixed: '#001944'
  on-secondary-fixed-variant: '#00429a'
  tertiary-fixed: '#ffdcc3'
  tertiary-fixed-dim: '#ffb77d'
  on-tertiary-fixed: '#2f1500'
  on-tertiary-fixed-variant: '#6e3900'
  background: '#0e1417'
  on-background: '#dde3e7'
  surface-variant: '#2f3639'
typography:
  display-lg:
    fontFamily: Space Grotesk
    fontSize: 48px
    fontWeight: '700'
    lineHeight: '1.1'
    letterSpacing: -0.02em
  display-lg-mobile:
    fontFamily: Space Grotesk
    fontSize: 32px
    fontWeight: '700'
    lineHeight: '1.2'
  headline-md:
    fontFamily: Space Grotesk
    fontSize: 24px
    fontWeight: '600'
    lineHeight: '1.3'
    letterSpacing: 0.05em
  body-md:
    fontFamily: Inter
    fontSize: 16px
    fontWeight: '400'
    lineHeight: '1.6'
  data-label:
    fontFamily: Space Mono
    fontSize: 12px
    fontWeight: '400'
    lineHeight: '1.5'
    letterSpacing: 0.1em
  data-value:
    fontFamily: Space Mono
    fontSize: 14px
    fontWeight: '700'
    lineHeight: '1.2'
    letterSpacing: 0.02em
spacing:
  unit: 4px
  gutter: 16px
  margin-mobile: 16px
  margin-desktop: 32px
  container-max: 1440px
---

## Brand & Style
The design system is a high-fidelity holographic interface designed for rapid data synthesis and immersive technical control. It centers on a "Heads-Up Display" (HUD) philosophy, prioritizing information density, real-time feedback, and a sense of sophisticated automation. 

The visual style blends **Glassmorphism** with **Futuristic Minimalism**. Surfaces are ethereal and translucent, utilizing 10% opacity blurs to maintain a sense of depth without obscuring background data streams. The aesthetic is defined by "Hard-Surface" design—sharp precision, 1px strokes, and glow-based affordances that mimic light projected onto glass. The emotional response is one of absolute control, precision, and elite technological capability.

## Colors
The palette is rooted in a deep-space navy foundation to maximize the contrast of luminous holographic elements. 

- **Primary & Secondary:** A gradient of Cyan to Azure is used for all "active" states, interactive data points, and primary lighting effects.
- **Tertiary:** Warning Orange is reserved for high-priority notifications, system alerts, and active processing states.
- **Emergency:** Red is used exclusively for critical system failures or destructive actions.
- **Neutral Palette:** Various levels of transparency and desaturated blues are used for structural frames and inactive data to maintain visual hierarchy without clutter.

## Typography
The typography system uses a tri-font approach to balance readability with a technical aesthetic. 

**Space Grotesk** is used for large headings and display titles, providing a futuristic, geometric edge. **Inter** handles high-density body copy for maximum legibility in complex data environments. **Space Mono** is utilized for all system readouts, labels, and numerical data to evoke a terminal/coding environment. All labels should be set in uppercase with increased letter spacing to enhance the "instrument panel" feel.

## Layout & Spacing
This design system utilizes a **Fluid HUD Grid**. Unlike traditional web layouts, components are often anchored to the corners of the viewport or arranged in modular "clusters" to mimic a wrap-around cockpit display.

The spacing rhythm is strictly based on a 4px scale. 
- **Desktop:** A 12-column grid with wide 32px margins. Components should utilize "Inset Padding" (24px) to keep content away from the glass edges.
- **Mobile:** A 4-column grid where cards stack vertically, but maintain their "corner-accent" styling.
- **Scanlines:** A global overlay of subtle horizontal scanlines (1px height, 4px gap, 3% opacity) should be applied to the entire viewport to reinforce the holographic projection effect.

## Elevation & Depth
Depth is achieved through **Luminous Layering** rather than traditional drop shadows.

1.  **The Void:** The base background level (#050b18).
2.  **The Projection:** Glass surfaces with 10% opacity and a `backdrop-filter: blur(12px)`. These surfaces should have a 1px inner border in a low-opacity Cyan.
3.  **The Glow:** Active elements (buttons, toggles) do not use shadows; they use `box-shadow` as a neon outer glow (e.g., `0 0 15px rgba(0, 210, 255, 0.4)`).
4.  **Z-Axis:** Higher elevation is communicated by increasing the opacity of the glass surface (up to 20%) and increasing the intensity of the glow on the 1px border.

## Shapes
The shape language is **Precision-Sharp (0px roundedness)**. To avoid a dated "boxy" look, use geometric chamfers (clipped corners) on large cards and container elements. 

Every container must feature "Corner Accents"—small, L-shaped 1px strokes that sit slightly outside or exactly on the corners of the component, emphasizing the structural "assembly" of the interface. Circular elements are used exclusively for status orbs, progress rings, and biometric scanning animations.

## Components
- **Data Cards:** Rectangular containers with 10% background opacity, 1px cyan borders, and L-shaped accents on the top-left and bottom-right corners.
- **Tab Bars:** Use a "Glow Indicator" style. Instead of a solid background, the active tab is marked by a high-intensity 2px cyan line and a subtle vertical gradient glow emanating from the bottom.
- **Status Orbs:** Pulsing circular indicators. A slow, breathing scale animation (1.0 to 1.1) is used for "System Nominal" states.
- **Input Fields:** Ghost-style inputs with only a bottom border (1px). Upon focus, the border glows intensely, and a subtle "scanline" animation ripples across the field's background.
- **Buttons:** All-caps text within a 1px border. On hover, the button fills with a 20% cyan tint and triggers a "glitch" or "flicker" transition effect.
- **Gauges:** Circular and linear progress bars should use "segmented" increments rather than smooth fills to emphasize digital quantization.