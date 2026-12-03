# Dynamic Helmet Hair — Build Instructions

Always use **separate `xmake` output directories** (`-o build/se1597`, `-o build/ae`, and `-o build/vr`) so each target caches its own `commonlibsse-ng.lib`. Switching `--skyrim_se` / `--skyrim_ae` / `--skyrim_vr` inside a shared `build/` folder invalidates `commonlibsse-ng` (400+ `.cpp` files) and forces a full ~80s rebuild, whereas separate output directories make incremental rebuilds take ~3–5s.

## Release Builds
- **SE 1.5.97:**
  ```bat
  xmake f -m release -o build/se1597 --skyrim_se=y --skyrim_ae=n --skyrim_vr=n && xmake -y
  copy /y build\se1597\windows\x64\release\DynamicHelmetHair.dll build\release\se1597\DynamicHelmetHair.dll
  ```
- **AE 1.6.1170 / 1.7.104.0:**
  ```bat
  xmake f -m release -o build/ae --skyrim_se=n --skyrim_ae=y --skyrim_vr=n && xmake -y
  copy /y build\ae\windows\x64\release\DynamicHelmetHair.dll build\release\ae\DynamicHelmetHair.dll
  ```
- **VR 1.4.15:**
  ```bat
  xmake f -m release -o build/vr --skyrim_se=n --skyrim_ae=n --skyrim_vr=y && xmake -y
  copy /y build\vr\windows\x64\release\DynamicHelmetHair.dll build\release\vr\DynamicHelmetHair.dll
  ```

## Packaging
Run after updating `build\release\{se1597,ae,vr}\DynamicHelmetHair.dll`:
```bat
powershell -ExecutionPolicy Bypass -File scripts\package_fomod.ps1
```
