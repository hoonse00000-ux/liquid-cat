# Tiny Jelly Cat: shared production spec

Every subagent reads this first. Paths are relative to the project root (the folder that holds this file).

## The game in one paragraph
A browser game in real-time 3D (three.js). One sunny evening a mouse slips into a house. The ordinary house cat (a chibi **black jelly cat** with yellow eyes) locks eyes with it. Then something uncanny happens and the cat shrinks to smaller than the mouse. In the game the tiny cat must avoid the mouse while moving around a big kitchen. It can hide by jumping into a drinking glass on the floor and turning into liquid with eyes. A wordless picture story plays before the game (still images, no text). There is no title screen.

## References (read them with the Read tool)
- `ref/liquid_cat_sheet.webp`: the character sheet for the cat's **shape and poses** (front/side/back/top, walk, run, jump, sit, lie down, stretch, look up, curled up). Copy the shapes: the sheet's colour is orange, but ours is **black**.
- `ref/kitchen_bg.webp`: the **kitchen** to build as the 3D map. The camera sits at floor level, which is the tiny cat's point of view.

## Tools
- Blender 4.5, headless only: `"C:\Program Files\Blender Foundation\Blender 4.5\blender.exe" -b --factory-startup --python-exit-code 1 -P script.py -- args`
  - The Blender MCP tools are not connected: do not use them.
  - Keep long renders or bakes under about 10 minutes per command, or run them in the background.
- Look at your own preview renders (PNG/JPG) with the Read tool and iterate until they look right. Judge them against the reference images.
- Python for Blender is Blender's own. No Node.js is installed.
- Put scripts, test renders and temporary files in `work/<your-area>/`. Deliverables go in the paths below.

## Units, axes, naming (every asset)
- Metres, Blender Z-up. glTF export with default axis conversion (+Y up). Blender (x, y, z) becomes glTF/three.js (x, z, −y).
- **Characters face −Y in Blender**, which is +Z in three.js. The origin is on the floor, centred under the body. The rest pose stands on z=0.
- Export GLB with `export_format='GLB'`, apply modifiers, include animations as separate actions/clips, and no cameras or lights.
  - Use `export_image_format='JPEG'` where a texture has no alpha.
  - Name clips exactly as listed below, case-sensitive.
- Animations are **in place**: no root translation for locomotion. The game moves the character.
  - 30 fps.
  - Loops (Idle, Walk, Run) have identical first and last frames.
- Do not use Draco, KTX2 or meshopt compression; the page cannot fetch their decoders. Plain GLB only.

## Cat: `game/cat.glb` (+ source `assets/cat.blend`)
- **Shape:** as the character sheet.
  - Big round head (about 45% of standing height) with large pointed ears.
  - Plump short body, short stubby legs ending in round blob paws.
  - A long tail curling up into a round bulb tip.
  - Smooth, soft, gummy surfaces.
  - Authored at height **0.30 m** to the ear tips; body length nose to rump about 0.34 m, without the tail.
- **Colour and material:** black translucent jelly or gummy candy, so the shapes read like the sheet but in black.
  - Strong glossy highlights.
  - Light passing through thin parts (ears, tail bulb, paw edges) glows a deep warm amber-brown.
  - Story renders use this full Blender material with real transmission. The game builds its own cheaper shader in code from the mesh.
- **Eyes:** large yellow-gold eyes (the old cat's yellow, about #f2b705 to #ffcc33) with a dark vertical-oval pupil and a white catch-light. They must read clearly on the black body.
- **Meshes and materials:**
  - Mesh objects named `CatBody` (material `CatJelly`) and `CatEyes` (material `CatEye`).
  - Both are skinned to one armature `CatRig`, with at most about 40 bones.
  - At most 15k triangles in total. Smooth shading, no visible faceting at the silhouette.
- **Clips:**
  - `Idle` (loop, about 2 s, breathing and tail sway)
  - `Walk` (loop, about 0.8 s)
  - `Run` (loop, about 0.45 s, bounding)
  - `Jump` (about 0.8 s: crouch, spring up, tuck, land, in place)
  - `Dive` (about 0.7 s: crouch, spring and stretch long nose-first, ending stretched downward, for jumping into the glass)
  - `Sit`, `LieDown`, `Stretch`, `LookUp`, `CurledUp`: hold poses with a short ease-in from Idle, about 1 to 1.5 s; the last frame is the held pose
  - `Shrink`: optional, about 1 s; a startled squash and wobble used in the story
- **Deliverable checks:**
  - Preview renders `work/cat/preview_*.png`: the turnaround and each clip's key pose.
  - A short report listing clip names and durations.

## Mouse: `game/mouse.glb` (+ source `assets/mouse.blend`)
- **Style:** matches the cat's rounded chibi world.
  - Soft round body, smooth satin surface (no fur), grey-brown, about #7a6a62.
  - Pink ears, nose, paws and a long thin pink tail.
  - Glossy black beady eyes with a catch-light.
  - Big ears, long whiskers. Mischievous and a little menacing: slightly narrowed eyes, a buck-tooth grin.
- **Size and orientation:**
  - Authored at real size: body length 0.10 m without the tail, height about 0.05 m, tail about 0.09 m.
  - Faces −Y in Blender.
- **Meshes and materials:**
  - `MouseBody` (material `MouseSkin`) and `MouseEyes` (material `MouseEye`).
  - Pink parts may be a second material, `MousePink`.
  - Armature `MouseRig`, at most 8k triangles.
- **Clips:**
  - `Idle` (loop, about 2 s, whisker and nose twitch, tail sway)
  - `Walk` (loop, about 0.6 s)
  - `Run` (loop, about 0.35 s, scurry)
  - `Sniff` (loop, about 1.5 s, nose up and twitching)
  - `LookAround` (about 2 s, head turns left then right)
  - `Lunge` (about 0.5 s, a quick forward pounce, in place)
- **Deliverable checks:** preview renders `work/mouse/preview_*.png` and a short report.

## Kitchen map: `game/kitchen.glb` + `game/colliders.json` (+ sources `assets/kitchen_full.blend`, `assets/kitchen_bake.blend`)
- **Content:** build the kitchen in `ref/kitchen_bg.webp` at real size, as one room about 4.5 m wide and 5.5 m deep.
  - **Back and left:** a retro rounded white fridge with magnets and notes, including a little cat-face magnet. A trailing pothos plant on top. Wall shelves with jars and small plants.
  - **Centre:** white tile walls and a white stove/oven with a red gingham towel on its handle and a pot on top. A window with white muntins and green leaves outside. Low warm sunset sun streams in and makes window-shaped light patches on the floor and cabinets.
  - **Counter:** white cabinets with a wooden counter, a sink and faucet, a vase of yellow flowers, and jars on wall shelves at the right.
  - **Floor items:** a stainless pedal trash can and wooden stools.
  - **Right side:** a chunky wooden table with a gingham cushion and a bench/chair.
  - **On the floor:**
    - Glossy honey-wood planks.
    - Red and white gingham rugs (one in the left foreground, runners further back).
    - A white ceramic cat bowl/mug lying on its side, front left, with a grey cat-face print and a puddle of spilled water.
    - A clear drinking glass standing on the floor near the table legs, with a mouth about 0.07 m across and about 0.10 m tall.
- **Look:**
  - The whole room glows with warm low-sun golden light, as in the reference.
  - Soft, slightly stylized, the clean look of a 3D animated film.
  - Rounded bevels everywhere (no razor-sharp CG edges).
- **Two outputs:**
  1. `assets/kitchen_full.blend`: the full-quality scene (real materials, sun, world, glossy floor), used for the story renders.
     - It contains an `Empty` named `CamRef` plus a camera `CamRef`.
     - That camera reproduces the reference photo's framing: floor level, about 0.08 m high, looking across the room toward the window, wide lens.
  2. `game/kitchen.glb`: for phones.
     - At most about 120k triangles.
     - Lighting is **baked** (Cycles) into textures, at most about 6 atlases of 2048 px or less, JPEG. The whole GLB stays at or below about 12 MB.
     - **Contract:** every mesh's baseColor texture already contains the final lit colour. The game renders kitchen meshes unlit with MeshBasicMaterial and that texture.
     - Exception: objects whose name starts with `Glass` (the floor glass, window panes, the vase) stay transparent and get a material in code.
     - Name the floor glass object exactly `GlassCup` with its origin at the floor centre of the glass.
     - Name the floor mesh `Floor`. The game may add a soft sheen to it.
- **`game/colliders.json`:** in **three.js coordinates** (x right, z = −Blender y, y up; floor at y=0):
  ```json
  {
    "bounds": {"minX": .., "maxX": .., "minZ": .., "maxZ": ..},
    "boxes":  [{"name": "fridge", "x": .., "z": .., "w": .., "d": .., "rotY": 0}],
    "circles":[{"name": "tableLeg1", "x": .., "z": .., "r": ..}],
    "points": {"catSpawn": [x, z], "mouseSpawn": [x, z], "glass": [x, z],
               "camRefPos": [x, y, z], "camRefTarget": [x, y, z], "camRefFov": deg}
  }
  ```
  - Include every floor-level obstacle a 0.04 m-tall cat or a 0.05 m mouse would bump into: cabinet bases, fridge, stove, trash can, stool legs, table and bench legs, the cat bowl, room walls. The glass is in `points`, not a blocker.
  - Rugs and puddles are walkable.
  - `catSpawn` is in the left foreground, roughly where the reference camera sits.
  - `mouseSpawn` is near the far wall (for example by the trash can or under the counter).
- **Deliverable checks:** `work/kitchen/preview_full.png` (Cycles render from `CamRef`, compare with the reference) and `work/kitchen/preview_baked.png` (a render of the baked/unlit version from the same camera, which should look nearly the same).

## Story images: `game/story/01.jpg` … `06.jpg`
- Rendered from the three sources above at 1920×1080, JPEG at quality about 88.
- Same golden kitchen light, cinematic and wordless.
- Briefed separately.

## Web game: `game/index.html`
- three.js from `https://cdn.jsdelivr.net/npm/three@0.170.0/` through an import map.
- Loads `cat.glb`, `mouse.glb`, `kitchen.glb`, `colliders.json` and `story/*.jpg` by relative path.
- Briefed separately.
