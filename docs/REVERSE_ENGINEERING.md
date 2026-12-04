# Reverse-engineering notes

Findings gathered while adding Skyrim VR support and diagnosing missing-head reports.
Everything below is labelled **[verified]** (reproduced on a live game or read directly
from the shipped source) or **[unverified]** (hypothesis / not yet reproduced).

Runtime targets: SE 1.5.97, AE 1.6.640 / 1.7.104, VR 1.4.15.

---

## 1. Vtable slot relocation (the VR hazard)

`Character`, `PlayerCharacter` and `BSFaceGenNiNode` are virtual objects whose vtable
layout is **not** stable across runtime families. VR reuses the SE layout but the
`PlayerCharacter`/`Character` classes gained a vfunc, shifting every later entry by one.

| Target                          | SE 1.5.97 | AE 1.6.640 / 1.7.104 | VR 1.4.15 |
| ------------------------------- | --------- | -------------------- | --------- |
| `BSFaceGenNiNode::OnVisible`    | `0x34`    | `0x34`               | `0x35`    |
| `PlayerCharacter::Update`       | `0x0AD`   | `0x0AD`              | `0x0AF`   |
| `Character::OnItemEquipped`     | `0x0B2`   | `0x0B2`              | `0x0B4`   |
| `PlayerCharacter::OnItemEquipped` | `0x0B2` | `0x0B2`              | `0x0B4`   |
| `Character::Set3D`              | `0x06C`   | `0x06C`              | `0x06C`   |

**[verified]** Slot `0x06C` (`Set3D`) is the one entry that does *not* move — useful as a
sanity anchor for a given runtime.

Decoys that cost real time, because they look plausible in a disassembler:

- VR `0x34` is **`BGSDecalNode::PostAttachUpdate`**, not `OnVisible`.
- VR `0xAD` is **`PlayerCharacter::Resurrect`**.
- VR `0xB2` is **`Actor::PotentiallyFixRagdollState`**.
- AE `0x34` and SE `0x34` are genuinely `BSFaceGenNiNode::OnVisible` — do not "fix" them.

Installation pattern used in `src/HairSolver.cpp` (`InstallHooks`):

```cpp
constexpr std::size_t faceGenOnVisibleSlot   = 0x34;  // SE/AE
constexpr std::size_t characterSet3DSlot     = 0x06C; // all runtimes
const auto playerUpdateSlot = REL::Relocate(0x0AD, 0x0AD, 0x0AF);
const auto onItemEquippedSlot = REL::Relocate(0x0B2, 0x0B2, 0x0B4);
```

`REL::Relocate(se, ae, vr)` resolves the family at runtime, so one CommonLibSSE-NG DLL
covers all three. The resolved slots are logged at `kDataLoaded`; check that line first
when a hook silently does nothing on a new runtime.

### Ghidra gotchas

- `reng.vtable_methods(cls)` fails with
  `a bytes-like object is required, not 'NoneType'` — the helper needs an initialised
  RTTI graph that stripped/`-n` style binaries may not have.
- Vtable symbols are **not** enumerable via
  `getSymbolTable().getAllSymbols(True)` filtered on `vftable`/`vtable` + class name;
  it returns `[]` even when the vtable exists.
- Reading slots by known vtable address works, and is the fallback that actually
  produced the table above.
- `eval_python` is asynchronous (submit → poll `get_task_status`), so scripted RE is
  slow; prefer a live A/B in-game when the question is "which code path does this".

---

## 2. How headgear hides hair, and why the whole head can vanish

Skyrim has four head-relevant biped slots. The plugin treats them as one group
(`src/HeadgearInspector.cpp`, `kHeadSlotMaskBits`):

| Slot        | Index |
| ----------- | ----- |
| `kHead`     | 30    |
| `kHair`     | 31    |
| `kLongHair` | 41    |
| `kCirclet`  | 42    |

`ClassifyArmorHeadSlots` unions the armor's own `GetSlotMask()` with the slot masks of
its valid-race `ArmorAddon`s into `combinedMask`, then sets
`hasHeadSlot = combinedMask.any(Slot::kHead)`.

**Slot 30 is a head *replacement* slot, not merely a "hide the hair" slot.** An armor on
slot 30 is expected to supply the whole head. The Ancient Nord Helmet family is exactly
this: `0x0001FD77` → ARMA `0x0001FD6F`, `slotMask 0x00000001`, slots `[30]`, models
`Actors\Draugr\Character Assets\HelmetF01.nif` / `Helmet01.nif`. **[verified]**

### The cull that kills the head

`BSFaceGenNiNodeSkinned` is the node that parents the *entire* head: face
(`FemaleHeadNord`, a `BSDynamicTriShape`), the `_BDO_colHeadBDOH` overlay, hair, and any
attached wig physics. Its `AppCulled` flag therefore controls the whole head at once.

**[verified]** Toggling that one flag reproduces the reported symptom exactly:

```
actor setNode formId=0x0001C1A5 name=BSFaceGenNiNodeSkinned culled=true
  → { found: true, previous: { culled: false } }
```

A front-framed capture then shows the body, robes, arms and hands rendering normally with
**no head, no face and no hair** — precisely "headgear renders, head does not".

**[verified]** Equipping a slot-30 helmet is what sets it. Framed on the actor, reading
`culled=false` first, then `Actor.EquipItem(0x0001FD77)` → the node reads `culled=true`.
It is the equip transition that culls, not a load-time artefact: the cull survives shader-cache
settling (`inspect kind=shadercache` → `compiling=false`), so it is real geometry state rather
than a half-drawn frame.

Beware two traps when reproducing this, both of which produced bogus readings here:
`culled` read while the actor is off-screen is frustum state, not a bug — always
`camera action=frame` first; and `EquipItem(..., abPreventRemoval = true)` makes a later
`UnequipItem` a silent no-op, so the state looks "sticky" when it is not. Use
`RemoveItem(item, 1, true, container)` to actually take it off.

**[verified]** By contrast a normal helmet on a *non*-slot-30 slot renders and hides only
the hair. Iron Helmet `0x00012E4D` equipped on the same NPC produces a visible helmet.

### The control that moves the blame off this plugin

Faralda (`0x0001C1A5`, base `0x0001C197`) wears only `Master Robes of Destruction` and
`Boots` — no `kHair`/`kLongHair` armor. `ScanNearbyNPCs` only enqueues actors where
`actor->GetWornArmor(Slot::kHair) || actor->GetWornArmor(Slot::kLongHair)`
(`src/HeadgearInspector.cpp:1524-1552`), so **DynamicHelmetHair never processes her**.
Equipping the same slot-30 Ancient Nord Helmet on her anyway:

| Actor   | Helm equipped | `BSFaceGenNiNodeSkinned.culled` |
| ------- | ------------- | ------------------------------- |
| Faralda | no            | `false`                         |
| Faralda | Ancient Nord `0x0001FD77` | `true`               |
| Lydia   | no            | `false`                         |
| Lydia   | Ancient Nord `0x0001FD77` | `true`               |

**[verified]** The cull reproduces on an actor the plugin provably cannot touch, so it is
**not caused by this plugin**. It is the engine (or another biped/headgear mod) reacting to
a slot-30 armor that is expected to supply the entire head.

The observed bad case is a slot-30 helmet whose mesh does not visibly substitute for the
head: the face node is culled (head gone) *and* no helmet draws, leaving a headless neck.
That is an asset / slot-semantics problem with the worn armor rather than a hair-reveal bug.

### [root cause, verified] A kHead armor whose armature is invalid for the race

The headless case is now pinned down, and it is neither this plugin nor a broken mesh. It is
an armor that **claims** slot 30 while offering **no armature this race accepts**.

`Ancient Nord Helmet 0x0001FD77` is that record:

| field | value |
| ----- | ----- |
| ARMO slotMask | `0x00000001`, slots `[30]` (kHead) |
| its only ARMA | `0x0001FD6F`, slots `[30]` |
| ARMA male model | `Actors\Draugr\Character Assets\Helmet01.nif` |
| ARMA female model | `Actors\Draugr\Character Assets\HelmetF01.nif` |

Those are draugr assets, so on a Nord or Imperial no armature passes `IsValidRace`. The
plugin's own classifier shows it plainly in the log:

```
[TESEquipEvent] EQUIPPED 'Ancient Nord Helmet' (0x0001FD77, edid='DraugrHelmet01')
  | active=false preHood=false excluded=true wig=false
  | ARMO=[kHead(30)] (mask=0x00000001) | ARMA=[none] (mask=0x00000000)
```

`ARMA=[none] (mask=0x00000000)` is the tell: `ClassifyArmorHeadSlots` loops
`a_armor->armorAddons` and only keeps addons where `arma->IsValidRace(a_race)`
(`src/HeadgearInspector.cpp:555-561`), so `matchingAddons` is empty and `armaUnionMask` stays
zero. The `combinedMask` therefore contains kHead from the ARMO *alone*, which makes
`hasHeadSlot` true even though **nothing will ever be attached or drawn**.

Vanilla's behaviour is then:

1. The armor occupies slot 30, so the engine treats the head as replaced.
2. It culls `BSFaceGenNiNodeSkinned` — head, face, hair all gone.
3. The armature contributes no geometry because it is race-invalid, so no helmet appears.

Result: helmet renders nothing and takes the head with it. `forms action=asset` confirms both
`Helmet01.nif` (24641 bytes) and `HelmetF01.nif` exist and load, so this is slot semantics, not
a missing asset.

**[verified]** The A/B on the same NPC in Skyrim VR 1.4.15, same camera pose, daylight:

| equipped | `BSFaceGenNiNodeSkinned.culled` | what draws |
| -------- | ------------------------------- | ---------- |
| nothing | `false` | head, face, hair |
| `0x0001FD77` Ancient Nord (draugr ARMA, slots `[30]`) | `true` | nothing at the neck |
| `0x0001394F` Dwarven Helmet (human ARMA, slots `[30]`) | `true` | **helmet mesh, correctly** |
| `0x00056A9E` Ancient Nord Helmet (human ARMA, slots `[31,42]`) | `false` | **helmet mesh + hair** |

The Dwarven row is what isolates the mechanism: a *valid* slot-30 helmet culls the node too,
and that is correct — the helmet replaces the head. So the cull itself is not the bug; a cull
with **nothing to replace the head** is.

The playable draugr helm is a different record: `0x00056A9E` ("Ancient Nord Helmet", value 60,
weight 4) uses `Armor\Draugr\DraugrHelmetMale_1.nif` on slots `[31,42]`, which is why the
version players normally obtain renders fine and needs no hair reveal.

#### What this means for the plugin

The plugin must keep its hands off `BSFaceGenNiNodeSkinned`: clearing the cull here would
draw a bare face *inside* a full helm, which is worse than the vanishing head, and the
Dwarven row proves the engine already does the right thing whenever a valid replacement
exists. The fixable defect was **diagnostic**: the `[FaceGenCulled]` check originally treated
any declared kHead slot as "expected, vanilla-correct", so the one case a user actually
reports — head gone, nothing drawn — was logged at info level, only with `bDebugLogging`
enabled, labelled "as expected".

The verdict now splits on whether a race-valid armature exists (`ClassifyArmorHeadSlots`
already computes it via `matchingAddons`):

- kHead **with** a valid armature → `info`, debug-only, still "expected" (Dwarven case)
- kHead **without** a valid armature → `warn`, always (the Ancient Nord `0x0001FD77` case)
- no kHead at all → unchanged `warn` for the unexplained cull

**[verified]** In the live VR log, with `bDebugLogging = false`, equipping `0x0001FD77` now
emits:

```
[warning] [FaceGenCulled] actor=0x00000014 'Shezarrine' faceNode=0x... is app-culled by a
kHead(30) armor with NO armature valid for this race; the head is hidden and nothing draws in
its place. wornHeadgear=['Ancient Nord Helmet' (0x0001FD77) slots=[kHead(30)]
(mask=0x00000001) arma=<none>] race=0x00013746 reason=kPostLoadGame
```

…and the Dwarven Helmet continues to log nothing, because its cull is correct.

### The structural gap in this plugin

Every `SetAppCulled(false)` site deliberately stops *before* the facegen node:

- `src/HeadgearInspector.cpp:1264-1322` `UnhideHairGeometry` walks at most 4 parents and
  `break`s on `if (p == a_faceNode || p == a_actorRoot || netimmerse_cast<RE::BSFaceGenNiNode*>(p))`.
- `src/HairSolver.cpp:2962-2971` `ReapplyIfOverwritten` uses the same
  break-on-faceNode walk.

That guard is correct for hair shapes — you must not un-cull the face node to show a
ponytail, because the face node owns the *face* as well as the hair. So the absence of a
face-node restore is deliberate and should **stay**: blanket un-culling it would fight the
engine on slot-30 armor and could put a bare face where a full helmet belongs.

The real gap is observability, not recovery — hence the `[FaceGenCulled]` warning added to
`UpdateActorHeadgear`.

Note that the *hair* is restored by a different mechanism (`RestoreHoodCulledAccessories`,
`RehidePreviouslyUnhiddenHair`, and dismember-partition re-enables), all of which operate
on `BSGeometry` — none of them can revive a culled face node.

**[verified]** The engine culls the face node itself, and only while a `kHead` (slot 30) armor is
equipped. Three independent observations:

1. Winterhold Guard `0x00024B13`/`0x00024B14` wear only vanilla `Winterhold Guard's Helmet`
   `0x0002161D` (slots 30/31/42) and their `BSFaceGenNiNodeSkinned` reads `culled: true` —
   with no other mod involved on those actors.
2. Taking the armor off (`RemoveItem`) clears the flag; the engine re-evaluates it on the
   equip change. So the flag tracks worn `kHead` armor, it is not a one-shot latch.
   (`UnequipItem` looks like it does nothing when the item was equipped with
   `abPreventRemoval = true`, since the call itself is then refused.)
3. The plugin's own code never touches the flag (all `SetAppCulled` sites are `BSGeometry`,
   and the face-node walk explicitly `break`s), so nothing in this mod can be the setter.

Practical consequence: **the cull is vanilla-correct for a full helm and must not be
"fixed"**. A bare face under a full helmet is the bug that would result. The remaining
unknown is only whether a *different* mod ever produces this state with no `kHead` armor
worn — which is exactly the case the `[FaceGenCulled]` warning now isolates.

When a user reports a missing head, read that line:

- `is app-culled as expected for a kHead(30) head replacement` — vanilla look, not a bug
  (only printed with `bDebugLogging` on). The armor supplies a race-valid armature, so a
  helmet really is drawn over the head's slot.
- `is app-culled by a kHead(30) armor with NO armature valid for this race` — the head is
  hidden **and nothing draws in its place**, because the armor claims slot 30 with an
  armature `IsValidRace` rejects (e.g. `0x0001FD77`, draugr meshes on a Nord). This is the
  reproducible headless-neck case; the line names the armor, its classified slots, its
  armature state (`arma=<none>`) and the race, so it needs no cross-referencing.
- `is app-culled with NO kHead(30) armor worn` — a cull with no head-slot armor at all,
  which the engine should not be doing on its own. Names every worn head-slot armor so you
  can see which mod is present.

Do **not** respond to any of them by un-culling the face node.

To settle it, enable `bDebugLogging = true` in `Data/SKSE/Plugins/DynamicHelmetHair.ini`
and restart. There is **no** runtime Papyrus or console toggle for it
(`src/SMFMenu.cpp:60-62` only), and the VM globals registered in `src/main.cpp:99-104`
(`GetEnabled`/`SetEnabled`/`GetEnableNPCs`/`SetEnableNPCs`/`GetFollowersOnly`/
`SetFollowersOnly`) are not reachable through a plain `call` in this setup.

---

## 3. Live-diagnosis recipes (VR)

Working method, in this order — each step exists because skipping it produced a wrong
reading at least once:

1. `camera action=frame formId=<ref> side=front` — **before** reading node state.
   A culled-looking node for an off-screen actor is a frustum artifact, not a bug.
2. `inspect kind=nodes formId=<ref> filter=<substr>` — `culled` here is the real
   `AppCulled` flag.
3. `actor action=setNode formId=<ref> name=<node> culled=<bool>` for A/B.
4. `capture action=capture kind=auto allowNative=true checkpointId=<stem>` to see it.
   VR captures are 7520×3996 stereo panoramas (~34 MB); crop a region before viewing.
   `inconclusive: true` / `degraded: ["uiIncluded"]` is normal in VR — ignore it.
5. `inspect kind=shadercache` — if `compiling: true`, missing draws are shader compile,
   not a bug. Wait for `compiling: false`.

Equipping reliably:

- Papyrus path is the only one that works here:
  `{action:"call", script:"Actor", function:"EquipItem", self:{"form":"0x..."},
  args:[{"form":"0x..."}, true, true]}` → `(akItem, abPreventRemoval, abSilent)`.
- `abPreventRemoval=true` **blocks later `UnequipItem`**. Pass `false` unless you mean it.
- `UnequipItem` takes the same 3 args; `args:[{form}, false, true]`.
- Console ref-prefix form fails: `0001c1a5.equipitem ...` → *"Script command not found"*.
  `prid` and the command must be separate calls, and `prid` does not persist between
  devbench invocations.
- `DynamicHelmetHair` is not a console command, and `forms find formType=ARMO` is
  rejected (use `Armor` / `ArmorAddon`). A devbench `papyrus call` also cannot reach the
  plugin's VM globals here, so drive the mod through its MCM / SKSE menu instead.

---

## 4. Verification status of this write-up

Verified live on VR 1.4.15 with v1.2.2 (`f168ec0`):

- the vtable slots in §1, read back from the `[HairSolver] Installed vtable hooks` log line;
- every claim in §2 marked **[verified]**, each reproduced by a framed before/after capture
  or by node reads;
- the recipes in §3;
- the `[FaceGenCulled]` diagnostic in all three of its outcomes (expected-cull silent,
  unexplained-cull warning, visible-again transition), after deploying a freshly built DLL.

Not verified:

- whether SE/AE behave identically for slot-30 headgear. Before shipping behaviour changes,
  re-run the framed A/B on SE and AE;
- whether any third-party mod can cull the face node with no `kHead` armor worn. The warning
  now exists precisely to catch that case in the wild.

### Regression baseline (VR 1.4.15, v1.2.2 `f168ec0`)

These numbers were first captured during the Skyrim VR PR and were re-run against `main`
after the wig-support commit `b9bcf99`; they matched to the digit. Treat them as a
fixture — if a change to the solver, the hood cull, or the headpart scan moves any of
these values, that change altered behaviour and needs explaining.

Player `0x00000014`, `HairFemaleNord18` (1756 verts) + `HairLineFemaleNord18` (255 verts):

| headgear | slots | detect | HairFemaleNord18 | HairLineFemaleNord18 | hood trim | solve |
| --- | --- | --- | --- | --- | --- | --- |
| Iron Helmet `0x00012E4D` | 31, 42 | `hood=false (pre=false drape=false mode=1)`, totalTris=1326 | 862/1756 pushed, maxPush=3.192, sentinelIdx=718 | 150/255 pushed, maxPush=2.421, sentinelIdx=54 | none | — |
| Novice Hood `0x0010CEE8` | 31, 42 (ARMA 31, 41) | `hood=true (pre=true drape=true mode=1)`, totalTris=744 | 1682/1756 pushed, maxPush=9.357, sentinelIdx=221 | 247/255 pushed, maxPush=6.881, sentinelIdx=7 | 1302/2412 tris, 2 IBs; 183/378, 2 IBs; **1485/2790 across 4 swapped IBs** (cutBottomZ=-6.62, cutBackY=1.30, cutBackZ=-0.12, cutFarBackY=-3.20) | 4.27 ms |

Other reference points from the same baseline:

- `[HelmetExtract]` for Iron Helmet: `part[0] verts=786 trisAdded=1198/1198 stride=44 posOff=0`.
- `[HelmetExtract]` for Novice Hood: `verts=528 trisAdded=744/746 stride=40`.
- skull origin for the hood pass: `O=(-0.007, 2.803, 1.375) from 'MaleHeadNord' headTris=1694`.
- `[SentinelSummary]` under an open helmet: on the order of 590-600 overwrites per 30 s
  (`597 overwrites caught in last 30.1s`), with `lastHook='BSFaceGenNiNode::OnVisible'`.
- `[SMPDiag]` shows `bones=4 present=4 attached=4` for both hair shapes with headgear on;
  a drop out of `present=4`/`attached=4` means FSMP hair stopped being driven.

The two paths exercise genuinely different code: the Iron Helmet goes through the push
solver only, while the Novice Hood additionally runs hood detection, drape, and the trim
cull. Checking both is what makes this a usable fixture — the push-only case would not
notice a hood-mode regression, and vice versa.

### Checking the baseline automatically

Reading those numbers by eye after every change does not scale, so the fixture is
machine-checked:

```
python tests/check_solver_baseline.py            # diff the live log, exit 1 on drift
python tests/check_solver_baseline.py --dump     # print what the log contains
python tests/check_solver_baseline.py --update   # re-bless after intended change
python tests/test_check_solver_baseline.py       # prove the checker still catches drift
```

`check_solver_baseline.py` locates the game's Documents folder through the
`User Shell Folders` registry value rather than assuming `~/Documents`, because
Documents is often redirected to another drive (it is on this machine). Integer
counts must match exactly; float fields compare with a 0.002 tolerance to absorb
float32 round-tripping; `solve_ms` is volatile and never compared.

The self-test is the part that matters. It mutates a synthetic log in 15 distinct
ways -- vertex counts, `maxPush` past tolerance, sentinel index, hood flag, trim
totals, cut planes, skull origin -- and asserts each is caught, while timing churn
and within-tolerance noise are not. A checker that always passes is worse than no
checker, because it manufactures confidence.

#### Why this is not an in-engine test

It deliberately stays outside the plugin. Producing these numbers requires the
release DLL loaded into a real running game, a specific save, specific equipped
items, and `bDebugLogging = true` with a restart (there is no runtime toggle). No
unit-test runner can supply that: the values come from the engine's own skinning
and geometry, not from code we can call in isolation.

A true integrated test would mean an SKSE test harness that boots the game and
drives equip events -- far more machinery than this repository needs, and it would
not run in CI where there is no Skyrim install. The split that actually works is:

- **in-engine (manual, takes minutes):** run the game with debug logging, equip the two
  baseline items, run the checker. Machine-verdict instead of eyeballing, which is
  the real cost being removed.
- **offline (automatic):** `test_check_solver_baseline.py`, no game required, safe
  in CI, and it guards the guard.

If this repository ever grows a CI that can run the game, the checker already
returns proper exit codes and needs no changes to be wired in.

To reproduce, set `bDebugLogging = true` in `Data/SKSE/Plugins/DynamicHelmetHair.ini`,
restart (there is no runtime toggle — see §3), then equip each item and read the
`[HairSolver]` lines. Remember to set it back to `false`: the NPC maintenance pass logs
two `[UpdateActorHeadgear:NPCQueue]` lines per tracked guard every ~1.5 s.

### Methodology notes worth keeping

Two readings I had to retract, because they looked decisive and were not:

- A `culled: true` reading for an actor that is not currently framed is frustum state, not
  a bug. Always `camera frame` first.
- Equipping with `abPreventRemoval=true` makes the item permanently equipped, so a following
  `UnequipItem` silently no-ops and the state looks "sticky". It is not sticky.

A `filter` that matches nothing is **not** evidence that a node is absent — `filter="Helmet"`
returning `[]` on an actor wearing a helmet is a naming mismatch, not a missing mesh.
