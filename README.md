# Fortnite Chroma Lighting

Automatic Fortnite lighting for Windows and Razer Chroma devices. Controller **0.2.30** combines held weapon rarity colors, hotbar keys, mouse neighbors, Huntsman Elite underglow and wrist-rest cues, a Mouse Bungee V3 Chroma ring, consumables, match-moment cues (Victory Royale fireworks, knocked siren, healing bar, reload, damage) and an audio-reactive emote light show (kick rings, VU wrist rest, drops, rotating palettes).

On confirmed placement, the numpad wall rises in rows, the stairs climb diagonally, the floor fills from 4 to 6, and the cone closes at 8. The material shimmer flashes as it locks in, then fades into the held blueprint when you keep the same piece selected. A held blueprint has a slow scanline across its interior and pulses when you place. Each confirmed placement sweeps its material across the keyboard underglow, and quick chains fill a combo meter along the wrist rest. [Play the numpad preview](workshop/build-renderer-preview.html).

## Gameplay lighting preview

![Animated controller output for the reboot beacon, emote wheel, magazine refill, shield loss and health loss](workshop/hud-cues.gif)

Each grid shows the Huntsman underglow with the wrist rest along the bottom. The five examples run together on a three-second loop. Regenerate the animation locally with `python tools/render_hud_preview.py`.

## Install

1. Install **64-bit Python 3.14** with the Windows Python launcher and Razer Synapse / Chroma with its SDK components enabled.
2. Download or clone this project into a permanent folder. Run **Setup Fortnite Chroma.cmd**. It creates a local Python environment, downloads the dependencies and installs and starts the automatic background watcher.
3. Open Fortnite. The watcher launches the renderer when the Fortnite game process appears, including during loading and Alt-Tab. Use **Start Fortnite Chroma.cmd** to open the controls. Gameplay inference needs a readable English match HUD in the foreground.
4. In Razer Chroma Apps, enable the main switch and this controller's pythonw.exe entry. Give it priority over competing lighting apps. Disable the built-in Fortnite integration if it overrides the custom renderer.

Setup installs automatic start at Windows sign-in. To reinstall or repair it, run:

~~~powershell
powershell -ExecutionPolicy Bypass -File tools/install_autostart.ps1
~~~

The per-user **Fortnite Chroma Automatic** Startup shortcut runs a hidden watcher. It recovers a closed or crashed renderer while Fortnite is running, without terminating a hung process. **Stop / release Razer**, or closing the controller, returns lighting to Synapse and pauses automatic output for that game instance. The next Fortnite launch resumes automatically; **Start** resumes sooner. Output releases when Fortnite exits, and a renderer the watcher saw running with the game exits on its own 30 seconds later (a visible controller window, preview or manual test keeps it open). Reopening the launcher displays the existing controller; mutexes prevent duplicate watchers and renderers. To disable automatic launch, remove the shortcut from your Windows Startup folder and end only this project's watchdog process.

## Rarity layout

| Device region | Display |
| --- | --- |
| Keyboard animation | Held weapon rarity with action effects layered over it |
| Keyboard keys 1–5 | Each hotbar item's rarity; selected key pulses brightest |
| Mouse front / wheel | Previous item reached by scrolling up |
| Mouse middle | Currently held rarity |
| Mouse rear / logo | Next item reached by scrolling down |
| Bungee full left arc, including front-left | Previous item / scroll up |
| Bungee front center | Held rarity, steady |
| Bungee full right arc, including front-right | Next item / scroll down |

The Mamba Elite side LEDs use a 3 / 1 / 3 allocation. The held band is approximately one third of each neighbor band, the nearest LED allocation to 35%. Other mice can expose different zones.

For the Bungee V3 Chroma, the eight physical LEDs use Razer's installed matrix: left arc 7/6/5, center 0/4, right arc 1/2/3. Front center LED 4 stays on the held rarity; the adjacent front corners show the two neighbors. Rear center also shows held rarity. The diffuser can blend adjacent colors; check orientation and visibility from your seat.

Uncommon is green, Rare blue, Epic purple, Legendary orange, Mythic golden yellow and Exotic turquoise. Common or unknown items use neutral white; pickaxe uses dim white. Learned occupied neighbors wrap through the pickaxe and skip empty slots. Ambiguous or unrecognized tiles may remain unknown.

## Gameplay palette

The health and shield bars use `#2DB635` and `#0791DC`. The quickbar, held-item accents and magazine use the recorded uncommon `#6EBE14`, rare `#19A9EE`, epic `#C85CF7` and exotic `#21E6BE`. On a numeric hit, the wrist rest shows the remaining bar and the lost portion recedes over 0.45 seconds. A confirmed refill lights the full wrist-rest magazine immediately, followed by a 0.70-second glint.

## Effects and detection

The catalog has **46 renderer effects**. Six weapon classes across seven rarities give **42 class/rarity combinations**. Automatic coverage includes weapon fire, pickaxe swings, supported healing/shield items, damage, shield break, storm, emote DJ and recognized result cues. Reload completion now sends a rising magazine sweep in the held rarity, shield break scatters moving cyan shards, and elimination sends a gold comet across the keyboard. Reload detection reports an observed magazine refill, not the start of a reload. Build-piece silhouettes use local piece bindings; edit masks use visible grid cells, and material shimmer requires a resource decrease after a placement input. Movement uses local keybind inference.

The emote picker follows the recorded charcoal wheel (#2F3030) and white glyphs (#FCFDFD). After elimination, a visible reboot prompt sends two ice-white (#EDFFFF) pulses outward on the wrist rest. The beacon ends with the prompt.

Detection uses visible English HUD pixels and ordinary local input. Keybinds are read from Fortnite settings. This is inference rather than a native game event feed. Capture was calibrated at 1920×1080; rarity tests also cover scaled 1440p tiles. Other resolutions, HUD scales, languages and modes need validation. A catalog entry does not guarantee automatic detection of every corresponding mechanic.

When an explicit English **SPECTATING** banner is visible in the top-center HUD, local camera inputs no longer trigger weapon, movement or emote effects. Visible ammo, health and rarity changes still drive the spectated player's lighting. Entering or leaving spectating resets the old loadout and action comparison. Banner recognition and hotbar visibility need live spectator validation; switching between spectated players can temporarily retain the previous player's remembered rarities until fresh scans replace them.

Emote DJ uses playback audio loopback, never the microphone. Its fractional equalizer bars track 22 frequency bands. Bass attacks launch soft expanding blooms; treble adds small highlights within lit bars, and color travel follows audio energy and bass pulses. Silence stops the color travel after the pulse tail decays. This reacts to the mixed default playback endpoint, including other applications; it does not isolate an emote song or estimate its tempo. Screen pixels and audio remain in memory. The controller does not read game memory, inject code or automate gameplay. After starting, base animations continue across Alt-Tab while gameplay inference clears when Fortnite loses focus.

## Hardware and troubleshooting

The native Razer SDK receives keyboard, mouse, mousepad, headset, keypad and Chroma Link frames. Bungee output uses the generic accessory matrix discovered from Razer's installed definition. Connected families and physical zones vary; devices without individually addressable zones cannot reproduce every region.

If Studio lighting persists, check the Chroma Apps main switch, the enabled **Fortnite Chroma Custom Lighting** pythonw.exe entry, controller output and app priority. Fortnite focus gates HUD inference, not renderer activation. SDK success proves software acceptance; looking at the hardware confirms its visible layout. A registry readback does not prove that the running Razer service refreshed.

On the owner's latest 0.2.21 check, Studio lighting still persisted despite accepted frames and enabled app priority. A Windows restart is pending as a service-refresh check. This release does not claim that the physical activation problem is resolved.

For a safe background restart:

~~~powershell
powershell -ExecutionPolicy Bypass -File tools/restart_background_controller.ps1
~~~

The helper requests SDK release and verifies the renderer process before restarting it. It does not restart Razer services or Fortnite.

## Optional assistant plugin / MCP

Setup generates local .mcp.json and mcp.json using your installation path. Register the generated **razer-local** server in an MCP client, or use the included Claude/Codex plugin manifests and skills/fortnite-chroma. The controller also works without an assistant. MCP tools inspect gameplay inference, submitted rarity palettes, app priority and SDK state, and support explicit previews.

`razer_get_device_layouts` reads installed per-LED maps without opening a second lighting session. It separates physical reference topology, Windows device matrices and generic renderer frames, and distinguishes installed metadata from fresh connection evidence. `sdk_output` in controller status retains the last failure, failure/recovery counts and last successful submission time after recovery. Neither report verifies physical output.

## Development and verification

~~~powershell
./.venv/Scripts/python.exe -m unittest discover -s tests -p 'test_*.py'
./.venv/Scripts/python.exe tools/package_local_plugin.py
~~~

The package command writes a curated versioned ZIP beside the project and verifies every file hash. It excludes local state, logs, commands, captures, backups, generated MCP paths and environments. Upstream research headers retain their original license and provenance under research/official-wrapper.

The 0.2.21 suite passes **153 tests**, including the 42 weapon/rarity combinations, Mythic persistence, mouse bands, bungee front arc, native SDK buffer size, recovery history, device-map validation and spectator input isolation. Live lifecycle verification confirmed that Stop releases the SDK and is respected by the watcher, and that removing the verified project controller lets the watcher relaunch a streaming renderer. Sign-in startup after a full reboot has not yet been exercised. The owner previously confirmed the selected-slot glow and held-rarity scheme change, but the latest session still shows Studio lighting. All effects on all hardware have not been physically validated. A friend's clean-machine setup has not yet been exercised.

Implementation research from TintaView, OpenRazer and Polychromatic is documented with pinned revisions in [upstream review](skills/fortnite-chroma/references/upstream-review.md). This Windows controller continues to use the native Razer SDK; the Linux driver and frontend are reference material.

See [CHANGELOG.md](CHANGELOG.md), [the effect gallery](workshop/preview.html), and [effect provenance](workshop/EFFECT-PROVENANCE.md). This community project is not affiliated with Epic Games or Razer.

Screen color references and the numpad build/edit implementation are in [the color review](workshop/COLOR-REVIEW.md) and [the keypad map](workshop/BUILD-KEYPAD-MAP.md). Wall, stair, floor and cone previews use the sampled whitish blue. The rest of the numpad goes dark to reveal the silhouette; the main number-row hotbar, mouse and bungee keep their rarity lighting.

Wall edits map the visible 3-by-3 cells to numpad 7/8/9, 4/5/6, 1/2/3. Floor edits use four key groups around the center. Each cell needs two distinct fresh agreeing captures to light. Changing or obscuring one cell darkens that cell immediately while the other confirmed cells stay lit. Placement shimmer saves the shape at the placement input, then waits for a stable wood, brick or metal count decrease. The input must precede the first captured deduction, rather than its later confirming capture. A later piece switch cannot move or suppress that earlier shimmer. Later inputs remain available for the next separate deduction, while rejected deductions retire their earlier inputs. Wood fills in staggered planks, brick rises in courses, and metal sweeps diagonally, with glints that soften toward the end.

Open [the renderer preview](workshop/build-renderer-preview.html) to choose a shape, scrub each material animation and toggle individual edit cells without starting Fortnite or Razer. Regenerate it with `python tools/export_build_preview.py`; its frames come directly from the runtime renderer.

The build/edit path passes offline synthetic-image and state-transition checks. Live calibration is pending for cell polarity, OCR layout, orientation and construction timing. Material colors are provisional. Rotated builds and arbitrary edited silhouettes outside the visible edit grid are not recognized. Infinite-resource Creative placement cannot be confirmed through resource deduction and therefore does not shimmer. Unsupported or ambiguous views remain unknown.
