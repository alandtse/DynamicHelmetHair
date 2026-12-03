```text
Dynamic Helmet Hair - SKSE Plugin
Copyright (C) 2026 hasaryo

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version, with the CommonLibSSE-NG Modding
Exception (see EXCEPTIONS.md).

This program is distributed in the hope that it will be useful,
but WITHOUT ANY WARRANTY; without even the implied warranty of
MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
GNU General Public License in LICENSE.txt for more details.

You should have received a copy of the GNU General Public License
along with this program. If not, see [https://www.gnu.org/licenses/](https://www.gnu.org/licenses/).
```

# Dynamic Helmet Hair

**Nexus Mods:** [https://www.nexusmods.com/skyrimspecialedition/mods/201462](https://www.nexusmods.com/skyrimspecialedition/mods/201462)

Universal SKSE plugin for Skyrim Special Edition (`1.5.97`), Anniversary Edition (`1.6.1170`, `1.7.104.0`), and Skyrim VR (`1.4.15`) that keeps hair visible and non-clipping under open helmets and hoods for the player, followers, and NPCs.

## Features
- Real-time head-space raycasting and rim feathering for open helmets.
- Hood Mode trimming for hoods, cowls, and hooded robes.
- Optional NPC & follower support (selectable in the FOMOD installer: **Player Only**, **Player + Followers Only**, or **Player + All NPCs**).
- Optional ESL-flagged SkyUI / MCM Helper menu (`DynamicHelmetHair.esp`).

## Building from Source

### Requirements
- [XMake](https://xmake.io) 3.0.0+
- MSVC C++23 toolchain (Visual Studio 2022 / 2026)
- CommonLibSSE-NG (`lib/commonlibsse-ng`, commit `92a4f91b5`)

### Clone
```bat
git clone --recurse-submodules https://github.com/hasaryo/DynamicHelmetHair.git
cd DynamicHelmetHair
```

### Build for Skyrim SE 1.5.97
```bat
xmake f -m release -o build/se1597 --skyrim_se=y --skyrim_ae=n --skyrim_vr=n -y
xmake build -y
```

### Build for Skyrim AE 1.6.1170 / 1.7.104.0
```bat
xmake f -m release -o build/ae --skyrim_se=n --skyrim_ae=y --skyrim_vr=n -y
xmake build -y
```

### Build for Skyrim VR 1.4.15
```bat
xmake f -m release -o build/vr --skyrim_se=n --skyrim_ae=n --skyrim_vr=y -y
xmake build -y
```
