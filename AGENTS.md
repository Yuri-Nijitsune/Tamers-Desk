# Tamers Desk contributor instructions

- Start with [PROJECT.md](PROJECT.md). Read the relevant linked notes before editing, inspect only the affected source and fixtures, and update the applicable documentation after implementation. Preserve historical documentation.
- Use the official name **Tamers Desk**. Preserve functionality, multilingual support, and the Asuka visual identity. Windows x64 is the primary target. Use Linux for development and compatible tests. Follow [TESTING.md](TESTING.md).
- Game-process access is strictly read-only. Game automation, memory modification, and manipulation of server communication are prohibited. The sibling PranexWorld-GameData checkout is a read-only reference. Use targeted paths from [GAME_DATA.md](GAME_DATA.md) instead of rescanning all 5,043 JSON files.
- Keep verified facts, experimental observations, known limitations, and plans distinct. Preserve unknown values. Enemy HP loss cannot attribute personal raid damage. Bits changes alone cannot establish victory or rewards. See [READER.md](READER.md).
- Prefer toggle sliders in settings. Keep pop-outs consistent and check for clipping and overlap. See [UI_GUIDELINES.md](UI_GUIDELINES.md).
- Keep persistent diagnostics and activity history independent of rotating event logs. Exclude personal data, tester logs, and unauthorized original game assets from releases. See [DIAGNOSTICS.md](DIAGNOSTICS.md).
- Report the actual validation scope and totals. Claims about Windows or live gameplay require validation on that platform or in-game.
