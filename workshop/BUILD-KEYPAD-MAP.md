# Numpad build-shape map

Status: **implemented in controller 0.2.30; live screen and hardware calibration pending**. The runtime consumes this JSON map. The runtime preview is exported from the actual Python renderer; the original map page remains an art-direction reference.

Open [the renderer preview](build-renderer-preview.html) to compare all four shapes, scrub wood / brick / metal placement animations and toggle individual 2x2 / 3x3 edit cells. Regenerate it with `python tools/export_build_preview.py`. The [original map preview](build-keypad-map.html) retains the side-by-side art references and rarity backgrounds.

## Physical canvas

Use the full 17-key numpad, bounded by Num Lock at the top left and Enter at the bottom right. Display coordinates describe physical placement, not SDK cells. The wide 0 and double-height + / Enter each have one independently colored LED.

~~~text
[Num] [ / ] [ * ] [ - ]
[ 7 ] [ 8 ] [ 9 ] [   ]
[ 4 ] [ 5 ] [ 6 ] [ + ]
[ 1 ] [ 2 ] [ 3 ] [   ]
[    0    ] [ . ] [Ent]
~~~

The right-hand column is one tall + above one tall Enter. It is impossible to color only half of either key. Num Lock's status indicator is not a separate effect pixel.

The rewind / play-pause / forward buttons and volume dial are excluded from build lighting. The installed Huntsman Elite metadata couples the playback trio into one Windows lighting cell; the dial has its own cell. Giving all shapes the same top cap weakens their silhouettes. Existing lighting remains on these controls. Their approximate positions and two Windows cells are retained in the JSON as an optional hardware reference, with media.enabled=false.

## Shape masks

In the lists below, every numbered key is a **numpad key**, including 1–5. The main keyboard number row remains the hotbar.

### Wall

Full keypad rectangle. The outside edge is the blueprint; the six inside keys fill with the material when placed.

- Outline: Num Lock, /, *, -, 7, 4, 1, 0, ., Enter, +.
- Interior fill: 8, 9, 5, 6, 2, 3.

### Stair

Four steps rise from bottom left to top right: 0/1, 2/5, 6/9, then +/minus. Enter closes the lower right edge; 3 fills the enclosed tread.

- Outline: -, 9, +, 5, 6, 1, 2, 0, ., Enter.
- Interior fill: 3.

### Floor

A compact diamond viewed from above: 8 at the far corner, 4 and 6 at the side corners, 2 at the near corner. 5 is its center panel.

- Outline: 8, 4, 6, 2.
- Interior fill: 5.

### Cone

Pyramid silhouette: 8 is the peak, 4 and 6 form the sloping sides, and 1/2/3 form the broad base. 5 fills the middle.

- Outline: 8, 4, 6, 1, 2, 3.
- Interior fill: 5.

## Color and timing

1. **Blueprint:** screen-sampled whitish-blue outline (#A7B4D1), with a dim icy-blue interior. Shape keys light; the remaining numpad keys go dark for contrast. Other keyboard regions retain their scene.
2. **Successful placement:** the complete silhouette fills from bottom to top in the confirmed material color. A few short warm-white glints travel through the fill, like material pieces snapping into the build. The offline example lasts 0.95 seconds; this is an art-direction choice, not a claim about Fortnite construction timing.
3. **Finished:** after 0.95 seconds the runtime returns to the currently held blue preview. Switching pieces during construction does not move the saved placement shimmer. Leaving build mode restores the regular numpad scene after any confirmed placement tail. The browser's Finished button is a static art reference.

The outline uses the brighter cool pixels of the visible stair preview. Because the preview is translucent, this is a scene reference rather than a calibrated LED match. Numeric evidence and pending references are in [color references](color-references.json). Material colors below remain design choices until their placed surfaces are reviewed.

Material palette:

| Material | Color | Hex |
| --- | --- | --- |
| Wood | Warm timber brown | #C88A49 |
| Brick | Terracotta red | #D65C43 |
| Metal | Cool steel blue-gray | #A9C5D8 |

Sparkles stay inside the shape. Media controls, mouse, bungee, hotbar keys and other keyboard keys receive no build overlay. The mouse / bungee rarity scheme and held-rarity keyboard base keep their existing behavior.

## Runtime detection and edit mapping

Read-only Fortnite settings supply the wall, floor, stair and cone bindings. Fresh match HUD, foreground focus and unblocked local input are required. Trap/conflicting piece inputs clear the silhouette. Weapon/pickaxe selection exits the held preview; build toggle can return to the last known piece. Spectator camera inputs never establish a friend's shape or placement.

Wall editing uses the nine keys 7/8/9, 4/5/6, 1/2/3 in screen row order. Floor editing uses top-left 7/8/4, top-right 9/+/6, bottom-left 1/0/2 and bottom-right 3/./Enter. The center 5 stays dark as a divider for this four-cell view. Each physical key has one LED, so tall Enter/+ cannot be divided.

The screen reader requires explicit English CONFIRM and RESET context, a perspective-correctable grid, and per-cell confirmation from two distinct fresh agreeing captures. A changing or occluded cell goes dark immediately while other confirmed cells remain lit. Grid/context changes or low confidence reset confirmation. Blue cells are provisionally treated as retained; neutral gray cells are treated as removed. Unknown/occluded cells stay dark. That polarity and actual HUD coverage still need live validation. Rotated builds and arbitrary edited silhouettes after leaving the grid are not recognized.

A placement candidate saves the current silhouette at the input. Two fresh matching resource readings must show a deduction of 10 through 50 in exactly one material, with a same-shape input strictly before and within 1.8 seconds of the first lower-count capture. Confirmation must arrive within 1.8 seconds of that first capture. Inputs after the first capture belong to the next deduction and cannot change this one. A rejected deduction retires earlier inputs instead of allowing reuse. Only that saved shape receives the material fill and glints. Wood erects staggered planks, brick rises in courses and metal sweeps diagonally; highlights soften toward the end. A blocked click, resource change without a placement input, conflicting pieces or missing counts cannot authorize shimmer. Continuous rapid placements can remain unconfirmed; infinite-resource Creative cannot use this deduction detector. Material colors and the 0.95-second animation still need live comparison.

Focus loss, stale HUD, menus, disabled automation and blocked input reset the build state. Visible edit grids can be mirrored while spectating, but spectator placement/held-piece detection is not implemented. MCP gameplay diagnostics expose build state and scan evidence with screen_calibrated=false. The browser page itself does not write to the game, SDK, Synapse or controller.

## Coordinate provenance

Numpad generic addresses are checked against the bundled official [RzChromaSDKTypes.h](../research/official-wrapper/RzChromaSDKTypes.h), from the Razer CChromaEditor source already recorded in this project. They index the generic 6×22 keyboard frame.

The Windows matrix positions were read from the installed Huntsman Elite 11×24 device map. That is a separate coordinate system. In particular, generic numpad Enter is [4,21], while the installed Windows matrix has it at [6,22]. Never pass one space to the other API.

The [official Razer Huntsman Elite guide](https://dl.razerzone.com/manuals/HuntsmanElite/RZR_HuntsmanElite_IPIG.pdf) identifies the physical media controls and dial. Installed media metadata has playback trio at Windows [1,20] and dial at [1,22]. No generic media-key addresses were verified, and no live media output was tested.

Device metadata establishes a layout reference; it does not confirm physical LED output on this PC.

## Exact key addresses

| Physical key | Generic row,col | RZKEY | Windows row,col |
| --- | --- | --- | --- |
| Num Lock | 1,18 | 0x0112 | 2,19 |
| / | 1,19 | 0x0113 | 2,20 |
| * | 1,20 | 0x0114 | 2,21 |
| - | 1,21 | 0x0115 | 2,22 |
| 7 | 2,18 | 0x0212 | 3,19 |
| 8 | 2,19 | 0x0213 | 3,20 |
| 9 | 2,20 | 0x0214 | 3,21 |
| + | 2,21 | 0x0215 | 3,22 |
| 4 | 3,18 | 0x0312 | 4,19 |
| 5 | 3,19 | 0x0313 | 4,20 |
| 6 | 3,20 | 0x0314 | 4,21 |
| 1 | 4,18 | 0x0412 | 5,19 |
| 2 | 4,19 | 0x0413 | 5,20 |
| 3 | 4,20 | 0x0414 | 5,21 |
| Enter | 4,21 | 0x0415 | 6,22 |
| 0 | 5,19 | 0x0513 | 6,20 |
| . | 5,20 | 0x0514 | 6,21 |
