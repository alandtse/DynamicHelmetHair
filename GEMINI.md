# Dynamic Helmet Hair — Build Instructions

Build a single universal CommonLibSSE-NG DLL (`--skyrim_se=y --skyrim_ae=y --skyrim_vr=y`, the default) in `build/ng` so `commonlibsse-ng.lib` stays cached for ~3–5s incremental rebuilds.

## Release Build (Universal NG: SE 1.5.97 / AE 1.6.640 / AE 1.6.1170 / AE 1.7.104.0 / VR 1.4.15)
```bat
xmake f -m release -o build/ng --skyrim_se=y --skyrim_ae=y --skyrim_vr=y && xmake -y
copy /y build\ng\windows\x64\release\DynamicHelmetHair.dll build\release\ng\DynamicHelmetHair.dll
```

## Packaging
Run after updating `build\release\ng\DynamicHelmetHair.dll`:
```bat
powershell -ExecutionPolicy Bypass -File scripts\package_fomod.ps1
```
