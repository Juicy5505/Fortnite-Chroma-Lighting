# Upstream review — 2026-11-17

These local checkouts were reviewed as reference material. They are not runtime dependencies and were not launched alongside the active controller.

| Project | Reviewed revision | Useful contribution |
| --- | --- | --- |
| [TintaView](https://github.com/GomelHawk/TintaView/tree/f689302f0df197a8c955836e8e7a9f7855450ca7) | f689302f0df197a8c955836e8e7a9f7855450ca7 | Chroma engine session liveness, bounded failures and preserving working targets when one device fails |
| [OpenRazer](https://github.com/openrazer/openrazer/tree/cd5c4243bfafb08df7e2d2963367c3c150626eac) | cd5c4243bfafb08df7e2d2963367c3c150626eac | Hardware facts: Bungee V3 Chroma VID 1532 / PID 0F1D has eight LEDs; Mamba Elite VID 1532 / PID 006C has twenty |
| [Polychromatic](https://github.com/polychromatic/polychromatic/tree/bee16821f92c9b319a293ae33cc5adff223c70a2) | bee16821f92c9b319a293ae33cc5adff223c70a2 | Capability-based controls and separating device maps from backend frame geometry |

TintaView reference: `tintaview/engines/chroma.py`. OpenRazer references: `daemon/openrazer_daemon/hardware/accessory.py` (`RazerMouseBungeeV3Chroma`) and `mouse.py` (`RazerMambaElite`). Polychromatic references: `polychromatic/backends/openrazer.py` and `data/devicemaps/maps.json`.

## Changes in this project

- `runtime/layouts.py` independently reads local Razer SDK JSON maps with bounds checks, malformed-record isolation and duplicate-map handling. The MCP tool reports maps without taking control of lighting. Unknown connection queries remain unknown, and stale controller results are excluded.
- The report keeps three spaces separate: physical reference topology, installed Windows matrix and generic SDK render frame. For example, the bungee has eight mapped LEDs in a Windows 5×3 matrix, while OpenRazer's Linux topology is 1×8. The Mamba Elite's local Windows device map is 9×5, the generic Windows mouse frame is 9×7, and the Linux topology is 1×20. These dimensions must not be substituted for each other.
- `runtime/output.py` retains failure and recovery history after automatic reconnection. Tests demonstrate that recovery sends the newest frame and that one failed target does not interrupt successful devices. Current failed-session results remain empty rather than displaying old success.
- The existing held-rarity palette, selected-slot glow and mouse/bungee overlays are preserved. Device-map reporting helps future hardware adaptation without claiming an unfamiliar device has the same visible regions.

OpenRazer and Polychromatic target Linux and are not drop-in Windows backends. No kernel driver or competing lighting application is installed by this project. TintaView is MIT licensed; Polychromatic is GPLv3; OpenRazer provides component-specific license declarations. No source code from these three projects is copied here. The existing official Razer wrapper research files retain their MIT license separately.

## Evidence limits

The owner confirmed the selected number-key glow and the keyboard scheme changing with held rarity during a live match. This does not validate all 42 class/rarity combinations, every event detector, bungee orientation, another model's physical zones, or a friend's clean installation. Spectator recognition uses a visible English banner and still needs a live check. No captures or audio are stored.
