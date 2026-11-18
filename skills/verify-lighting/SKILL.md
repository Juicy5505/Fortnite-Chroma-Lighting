---
name: verify-lighting
description: This skill should be used when the user asks to "verify my lighting", "check Fortnite Chroma", "is my Razer lighting working", or wants a health check of the Fortnite Chroma controller after an update, restart or match.
argument-hint: "[after-match]"
---

# Verify Fortnite Chroma lighting

Run a scoped health check with the `razer-local` MCP tools and report each item as proven, not proven, or failed. Do not change settings unless a check fails and the user agrees.

1. **Controller:** `razer_get_status`. Expect `controller.fresh` true, `controller_version` present, and an empty `sdk_output.error`. Report `sdk_output.phase`: `waiting` is normal with Fortnite closed; `streaming` during play.
2. **Chroma Apps:** `razer_list_chroma_apps`. Expect the main `Enable` = 1, `pythonw.exe` first in `PriorityList` and enabled. `FortniteClient-Win64-Shipping.exe`, `RazerAppEngine.exe`, `python.exe` and `FortniteChromaCustom.exe` should be disabled. Flag differences; do not fix them silently.
3. **Devices:** from status diagnostics `connections`, list which SDK categories report connected (normally keyboard, mouse, mousepad).
4. **Gameplay inference:** `razer_get_gameplay`. Report the keybind source, `slots`, `slot`, `emoting`, the base scene and the last few `history` entries. With the argument `after-match`, or when the history shows match activity, summarize which effects fired and whether quickbar rarities were learned. Empty slots before any match are normal.
5. **Logs:** `razer_read_log(log="controller", lines=40)`. Report any traceback or retry error.
6. **Optional visual check (only if the user asks and Fortnite is closed):** `razer_control_lighting(action="stop")`, then `razer_preview_quickbar(slots={1:"legendary",2:"rare",3:"epic"}, current=2)`. Ask the user what keys 1-3, the scroll wheel (should be gold) and the logo (purple) showed. Finish with `razer_control_lighting(action="start")`.

End with one line: software path healthy or not, and what still needs the user's eyes, such as physical LEDs or live-match detection.
