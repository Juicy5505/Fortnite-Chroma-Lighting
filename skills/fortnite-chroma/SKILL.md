---
name: fortnite-chroma
description: This skill should be used when the user asks about their Razer Chroma / Synapse lighting, the custom Fortnite lighting controller, Chroma Apps priority, keyboard or mouse effects, quickbar rarity colors, the emote DJ effect, or wants to preview, start, stop or troubleshoot Fortnite Chroma lighting on this Windows PC.
---

# Fortnite Chroma (local Razer lighting)

Use the `razer-local` MCP server. Everything it touches is on this PC: the installed Razer Chroma SDK, the Chroma Apps registry list, and the Fortnite Chroma controller in the installed plugin directory (or `FORTNITE_CHROMA_HOME`). It has no cloud account and no publishing path to Synapse or Razer Workshop.

## Start here

1. `razer_get_status`: services, SDK install, Chroma Apps settings, controller heartbeat (`controller.fresh`, `controller_version`, `sdk_output.phase`).
2. `razer_get_gameplay`: what the controller infers right now. It returns the base scene (idle/storm/dj), the active effect, quickbar rarities per slot 1-5, the selected slot, emote and emote-wheel state, the raw tile-color scan and recent effect history.
3. `razer_list_chroma_apps`, `razer_list_effects`, `razer_read_log` as needed.
4. `razer_get_device_layouts`: read installed LED maps and distinguish physical reference, Windows matrix and generic render-frame geometry. Installed metadata is not presence. Family connection status is not per-device confirmation. This tool does not initialize the SDK.

## Evidence rules

- A zero SDK return code, changing frame hashes, a fresh heartbeat or passing tests prove software acceptance only. Never claim the LEDs physically changed unless the user saw it.
- `control_active: true` in diagnostics means Chroma gave this app output ownership. False while Fortnite is closed is normal.
- Everything automatic is inference from the visible English HUD (1920x1080 calibration) and from the user's own Fortnite keybinds (read-only from `ClientSettings.Sav`). None of it is game telemetry.

## What the controller does (0.2.27)

Read `hud_rgb` from `razer_list_effects` for the measured health, shield and inventory colors. A numeric loss creates a wrist-rest meter with a receding pale edge. A confirmed magazine refill lights every wrist-rest segment immediately and sweeps a glint across the held rarity. The wheel spinner follows the charcoal sectors and pale glyphs of the picker. The Reboot card beacon sends two pulses outward while the HUD shows the reboot prompt. The 0.45 s trail and 0.70 s glint are lighting design timings.

- **Base scenes:** idle (animated equipped-rarity palette in a match, blue/violet island otherwise), storm (purple, from the visible storm warning), DJ (fractional rainbow equalizer, bass-attack blooms and treble accents from system-output audio FFT; never the microphone). Color travel follows audio energy rather than a fixed timer. Mixed playback audio is not isolated emote music or measured song tempo.
- **Weapons:** each class has its own shape (rifle, shotgun, SMG, pistol, sniper, explosive) in the stable selected rarity color. Unknown rarity stays neutral white.
- **Pickaxe, consumables, damage, shield break, reload, victory/eliminated/downed/reboot.** Jump, slide, sprint and interact come from keybind inference at low priority. Build and edit feedback is confined to the numpad overlay.
- **Quickbar rarity:** keys 1-5 glow in each slot's rarity, at 78% brightness, and the selected key pulses at 92-100%. Unselected slots are learned from tile color (two matching scans). The selected slot comes from the stable selected-weapon rarity. Common and empty tiles read as unknown. Rarities are forgotten after 45 s without a visible quickbar.
- **Spectating:** an explicit top-center English SPECTATING banner blocks local camera/movement/weapon/emote inputs from driving the spectated player's effects. HUD ammo, damage, rarity and hotbar readings continue. Entering/leaving spectator mode clears previous loadout/action comparisons. Live banner/layout validation is pending; changing spectated players can briefly retain prior slot memories until fresh scans arrive.
- **Automatic activation:** Setup installs and starts a hidden per-user watcher. Fortnite process presence activates output during loading and Alt-Tab; HUD/input inference still require foreground Fortnite. Game exit releases output. Stop/Close pause the current process instance; Start or the next game launch resumes. The watcher relaunches a missing renderer without terminating a hung owner. Reboot/sign-in acceptance is pending.
- **Combat art:** Reload completion uses a held-rarity rising magazine sweep, shield break moving cyan shards, and elimination a gold comet. Refill completion is HUD inference, not reload-start telemetry.
- **Recovery:** status `sdk_output` includes `failures_total`, `recoveries_total`, `last_failure` and `last_success_at`. Failure history is separate from current results; a recovered session does not erase the reason for its earlier failure.
- **Bungee V3 Chroma:** Full left arc (LEDs 7/6/5) shows previous; front and rear center (4/0) stay on held; full right arc (1/2/3) shows next. The visible front corners show the neighbors beside the steady held center. Ask the user to verify physical orientation.
- **Mouse (Razer Mamba Elite):** the scroll wheel and front side LEDs show the previous slot (one scroll up). The middle side LED band shows held rarity. The logo, rear side LEDs and underglow show the next slot. The side strips extend toward the middle for larger rarity zones. Pale gold Mythic tiles are recognized without selecting them. Empty slots are skipped and the order wraps through the pickaxe (dim white).
- **Emote DJ:** Locker emote 1-8 (numpad), Replay Last Emote (backslash), or the emote wheel (B) plus a click or hold-and-release start the DJ. The wheel click is not treated as a shot. Movement, a new click, jump/crouch/build/edit/use/pickaxe/slot keys, or 90 s end it. Chat, Tab and menus block input inference.

- **Huntsman Elite underglow (0.2.23):** the keyboard frame is sent as CHROMA_CUSTOM2 (type 9): an 8x24 Color grid plus the 6x22 keys flagged with 0x01000000, so key placement is unchanged and only the underglow / wrist-rest LEDs read the grid. By default the grid carries an ambient spread of the key frame. Confirmed build placements sweep their material left to right, and chained placements (within 1.6 s) fill a wrist-rest combo meter that holds 1.4 s and fades. If the SDK rejects type 9, output falls back to the 6x22 frame for the session (`sdk_diagnostics.keyboard_mode`). `razer_control_lighting(action="configure", keyboard_extended=false)` switches back by hand. Which grid cells map to which underglow LEDs is undocumented; ask the user to confirm placement physically.
- **Chroma Apps switch:** status reports `chroma_app` flags and a `warnings` entry when Synapse has Chroma Apps or this renderer (`pythonw.exe`) switched off. In that state SDK calls still return 0 and nothing is shown.

- **Underglow and follow-through cues (0.2.24):** drawn on the 8x24 Color grid as alpha-blended layers (bottom to top): storm (purple creeping in from both ends, deeper the longer the storm banner stays visible; circle shrink itself is not detectable, so time in storm is the proxy), DJ / emote bass floor around the ring, dim blueprint #A7B4D1 on the wrist rest while the edit panel is open, a slow red heartbeat on the wrist rest only when HUD health is 1-30, a cyan shield-break split from the center, the build sweep / combo meter, and a gold elimination comet that laps the ring once in 1.5 s. Elimination and build-placement flashes then land on the mouse and, 80 ms later, the Bungee (0.4 s fade). Previews of `elimination`, `shield_break`, `storm` and `dj` include their underglow cue. Physical LED placement still needs the user's eyes.

- **Music / emote show (0.2.25, `runtime/music.py`):** while emoting, a director reads only the loopback-audio summary (band levels plus the bass-onset pulse; no tempo guessing, nothing recorded). Kicks send rings around the underglow from the wrist-rest center; treble sparkles along the top edge; the wrist rest is a center-out VU meter with a falling peak marker; a drop (energy surge after a quieter stretch, 8 s cooldown) fires a white underglow flash, a rainbow chase and a key shockwave. Five curated palettes (Neon Night, Sunset Drive, Toxic, Ice, Victory) cross-fade every 16 kicks and on each drop, carry over between emotes, and tint the bass floor. The mouse fills rear-to-front with the level; the Bungee arcs show bass (left), mids (center) and treble (right). Silent emotes get a dim palette glow; an open emote wheel spins a segment around the underglow. Physical output needs the user's eyes.

- **Match moments (0.2.26, `runtime/moments.py`):** Victory Royale fires 12 s of fireworks around the underglow with the mouse and Bungee twinkling gold; getting knocked spins a red siren; being eliminated drains the ring red into the wrist rest while the mouse and Bungee fade out; a reboot sends mint light up from the wrist rest. While a heal or shield item is in use, the wrist rest fills left to right in that item's color over its use time (shields blue, heals green) and ends with a white glint. Reloads refill magazine segments along the wrist rest in the weapon's rarity; health damage flashes a red ring vignette; shield hits send a blue ripple out from the center. All are driven by HUD notices and HUD bar changes the controller already reads.

## Controlling lighting

- `razer_open_controller` shows or starts the controller. It normally auto-starts at sign-in, hidden.
- `razer_control_lighting(action="start"|"stop"|"effect"|"configure", ...)`: brightness, automatic HUD, harvest mode, pickaxe key, DJ scale/decay/background. `stop` releases the SDK to Synapse.
- `razer_preview_effect(effect, seconds)` and `razer_preview_quickbar(slots, current, seconds)` drive the SDK directly. Both need controller output stopped first and release the SDK afterward. Restart automatic lighting with `razer_control_lighting(action="start")` when done. Previews outside Fortnite should be user-requested.

## Chroma Apps (Synapse) priority

Keep the main switch on. `pythonw.exe` ("Fortnite Chroma Custom Lighting") is the real renderer: first and enabled. Keep these disabled: the built-in Fortnite integration, `FortniteChromaCustom.exe` (legacy test), `python.exe` (diagnostic), Chroma Visualizer (`RazerAppEngine.exe`) and Wallpaper Engine. Change them only through the backed-up tools (`razer_set_app_enabled`, `razer_set_app_priority`). A registry readback does not prove the running Razer service refreshed.

## Boundaries

No game memory reads, injection, binary edits or gameplay automation. Do not edit live Synapse/Studio databases. Do not steal game focus or use the microphone. Screen crops and audio stay in memory and are never saved. Workshop shares static device profiles only and cannot run this event-aware controller; publishing anything is the user's decision. Do not kill or restart Razer, NVIDIA, audio or anti-cheat processes; restarting the controller itself is fine via `tools/restart_background_controller.ps1`.

See `README.md` and `CHANGELOG.md` in the project for history, verification receipts and integration research.
See `references/upstream-review.md` for pinned research from TintaView, OpenRazer and Polychromatic and the Windows/Linux boundary.

Build reference: [numpad shape map](../../workshop/BUILD-KEYPAD-MAP.md) and [actual-renderer preview](../../workshop/build-renderer-preview.html). Version 0.2.23 connects wall/stair/floor/cone bindings to the 17-key numpad and reads visible 3x3 / 2x2 edit grids after explicit CONFIRM/RESET context. Each cell requires two distinct fresh agreeing captures to light; changing or obscuring a cell immediately darkens only that cell, preserving the other confirmed cells. Removed and uncertain cells are dark. Grid/context changes and low confidence reset confirmation. Placement shimmer requires a recent place input and a stable single-material resource decrease; the input must precede the first lower-count capture, not the confirming capture. Later piece inputs cannot alter that earlier evidence and remain available for the next deduction. Rejected deductions retire earlier inputs. It stays inside the saved shape even after changing pieces. A click alone is insufficient. Wood uses staggered planks, brick stacked courses and metal a diagonal sweep with softening glints; these art timings still need live comparison. Infinite-resource Creative, rotated pieces and arbitrary edited silhouettes outside the edit grid are unsupported. Spectator camera controls cannot establish piece or placement.

`razer_get_gameplay` includes `build_pad` and `build_scan`: known piece, edit grid/cells and per-cell confirmation votes, resource counts, resource confirmation votes, the first count-capture timestamp, pending placements and placement evidence. Confirmed placement diagnostics include input_at, capture_at and confirmed_at monotonic timestamps. Screen calibration is still false: synthetic checks do not validate live cell polarity, HUD layout, physical LEDs or timing. Material colors remain provisional. Keep screen/audio in RAM; no recordings are needed for calibration.
