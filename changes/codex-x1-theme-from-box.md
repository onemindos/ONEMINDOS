---
pr: pending
branch: codex/x1-theme-from-box
---
Theme from the box. The gateway serves `GET /v1/appearance`, how the box looks for the signed-in person: light, dark or follow the device, the accent as four colour roles per theme (each checked for WCAG AA), the wallpaper reference and the brand. It reads the person's Home appearance, so there is one place that holds the look. The phone and the desktop app apply it live (the phone polls every 30 s and when it comes forward, the desktop rides its existing status poll), and each device can override the colour scheme and the text size for itself without telling the box.
