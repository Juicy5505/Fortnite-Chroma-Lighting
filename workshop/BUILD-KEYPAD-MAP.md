# Numpad build-shape map

Status: **design and offline animation preview only**. No live build-shape, material or placement detector was changed by this map.

Open [the interactive preview](build-keypad-map.html) to compare all four shapes, choose wood / brick / metal, replay the placement sparkle, and check the blue outline against different held-rarity backgrounds.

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

1. **Blueprint:** screen-sampled whitish-blue outline (#A7B4D1), with a dim icy-blue interior. Only the selected shape changes.
2. **Successful placement:** the complete silhouette fills from bottom to top in the confirmed material color. A few short warm-white glints travel through the fill, like material pieces snapping into the build. The offline example lasts 0.95 seconds; this is an art-direction choice, not a claim about Fortnite construction timing.
3. **Finished:** the full shape holds the material color while that placement is being represented. A subsequent preview returns to blue. Switching shapes resets the construction animation; leaving build mode returns these keys to the normal scene.

The outline uses the brighter cool pixels of the visible stair preview. Because the preview is translucent, this is a scene reference rather than a calibrated LED match. Numeric evidence and pending references are in [color references](color-references.json). Material colors below remain design choices until their placed surfaces are reviewed.

Material palette:

| Material | Color | Hex |
| --- | --- | --- |
| Wood | Warm timber brown | #C88A49 |
| Brick | Terracotta red | #D65C43 |
| Metal | Cool steel blue-gray | #A9C5D8 |

Sparkles stay inside the shape. Media controls, mouse, bungee, hotbar keys and other keyboard keys receive no build overlay. The mouse / bungee rarity scheme and held-rarity keyboard base keep their existing behavior.

## Live implementation requirements

The current controller recognizes build-related input at low priority. That does not establish the chosen shape, material, or a successful placement. Do not show a material completion just because the player clicks: a blocked placement is not a placed build.

A future live integration needs fresh evidence for the selected piece and material, a confirmed placement transition, reset rules for shape changes and build exit, and HUD-driven behavior when spectating. Unknown material must remain unknown. Local spectator camera inputs must not stand in for a friend's build actions. Existing higher-priority lighting events must retain their arbitration.

The map and browser animation do not implement those detectors and do not write to the game, SDK, Synapse or controller.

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
