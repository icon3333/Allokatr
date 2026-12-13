# Allokatr terminal
Source — frontend/src/app/globals.css and components/ptsim/Masthead.tsx. Original 128 × 128 mark from docs/assets/allokatr-logo.svg.

```css
:root{
--bg:oklch(from #0B0D0E l c h);--surface:oklch(from #111416 l c h);--fg:oklch(from #E8ECEF l c h);
--muted:oklch(from #B4BBC2 l c h);--border:oklch(from #30373E l c h);--accent:oklch(from #00D4E6 l c h);
--display:"JetBrains Mono","Fira Code",ui-monospace,SFMono-Regular,monospace;
--body:"Inter",-apple-system,BlinkMacSystemFont,"Segoe UI",system-ui,sans-serif;
--mono:var(--display);
}
```
- Use square surfaces separated by thin rules, without shadows.
- Set labels in tracked uppercase at 11px, data at 13px, titles at 20px and primary values at 28px.
- Keep currency and percentages right aligned.
- Cyan signals action, amber flags simulations and warnings. Reserve categorical hues for allocation.
