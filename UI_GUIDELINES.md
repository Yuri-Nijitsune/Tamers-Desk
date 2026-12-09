# UI guidelines

Preserve the Asuka Hub and the existing visual language across pop-outs. Use the Desk shell and shared patterns in `tamers_desk/ui.py` and `tamers_desk/views.py`. Maintain consistent titles, spacing, focus and close behavior, and use **Tamers Desk** for app-level branding.

- Prefer labeled toggle sliders for boolean settings. Preserve saved values and show reader or action status where users need it.
- Allow localized labels to size or wrap. Keep buttons clear of content and each other at constrained sizes. Scroll long views and keep primary actions reachable. Diagnostics preview needs vertical and horizontal scrolling while the action bar remains visible.
- Keep locale and fallback behavior consistent, including separate app and game language where supported. Exercise longer translations and both CJK locales when they affect layout.
- Reuse the local sprite pipeline and existing static or placeholder fallback in team views. Preserve the Digipedia portrait scope. Label simulated movement and reader candidates according to their evidence.
- Check settings, diagnostics and the affected pop-outs under Xvfb. Check real Windows scaling and local art on Windows before claiming those paths work.

[Original Asuka UI reference](DESK_UI_ORIGINAL_README.md)
