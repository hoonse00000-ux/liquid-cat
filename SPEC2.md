# Tiny Jelly Cat, round 2: shared spec

Read `SPEC.md` first (premise, axes, names, tools). This file covers what changes in round 2. Paths are relative to the project root.

## What the user asked for (round 2)
1. **Story cat = the realistic cat.** Before the change, the story's house cat is the realistic black cat with yellow eyes from the very first job (`cat_build.py` and `render/liquid_cat.blend`; renders in `test_renders/` and `artifact/poster.jpg`). Only after the anomaly does it become the tiny chibi black-jelly cat from round 1.
2. **Sound effects everywhere.** Story, gameplay, abilities, UI prompts, view switch, catching. **No electronic sounds:** no beeps, chiptune, square/saw synth tones, arpeggios or sci-fi zaps. Everything must sound acoustic and physical: paws, water, glass, ice, wood, breath, squeaks, purring, room tone.
3. **Story scenes move.** Each story scene has small motion inside it (breathing, tails, blinking, dust in the light), and the whole frame drifts a little (slow dolly or pan, gentle handheld sway).
4. **A new story beat.** Add a scene that shows the cat was liquid all along ("고양이는 액체다").
5. **Situational abilities.** The abilities from the character sheet (`ref/liquid_cat_sheet.webp`) are used only in their situation.
   - When the situation is there, a short Korean prompt appears that names the key, for example: in front of a gap, "[E] 틈새로 스며들기".
   - Pressing that key performs the ability, for example the cat turns liquid and flows through the gap.
   - This is the one place on-screen text is now allowed.
6. Everything else stays as it is: no title screen, the story starts by itself, the joystick only on touch devices, no lag on phones, Korean only.
7. **Camera (added later).**
   - Clicking or tapping the scene no longer switches the view.
   - There are only three views: back (third person, the default), front (third person) and first person. The side and top views are gone. The P key cycles them.
   - Dragging the screen (mouse or touch, outside the joystick and the pills) orbits the camera around the cat from the current view. In first person, dragging is mouse-look. The offset stays until P or R.

## Architecture (already wired up by the lead)
- `game/index.html`, the game.
  - The plain `<script>` now only downloads assets. `JC.assets` resolves to an object keyed by file name: `kitchen-glb.json`, `cat-glb.json`, `mouse-glb.json`, `realcat-glb.json` (optional, `null` until it exists) and `colliders.json`.
  - The old still-image story is gone.
  - The module builds the scene, then (unless the URL hash is `#play`) does `await (await import('./story.js')).playStory(ctx)`, then `startGame()`.
- `game/story.js`: the real-time story, rendered with the game's own renderer, scene and kitchen. It is a stub for now.
- `game/sfx.js`: the sound module. It is a stub with the final API for now.
- `game/realcat-glb.json`: the realistic cat, a GLB wrapped as base64 JSON. Make it with `work/game/glb2json.py`; extend that script, it currently wraps kitchen, cat and mouse.

### File ownership: only edit your own files
| Agent | Owns (may edit) | Reads |
|---|---|---|
| Real cat (Blender) | `assets/realcat.blend`, `game/realcat.glb`, `game/realcat-glb.json`, `work/realcat/**`, `work/game/glb2json.py` | everything |
| Sound | `game/sfx.js`, `work/sfx/**` | everything |
| Abilities (game) | `game/index.html`, `work/abilities/**` | everything |
| Story | `game/story.js`, `work/storyrt/**` | everything |

- Do not edit another agent's files.
- If you need a change in someone else's file, say so in your final report with the exact change, or work around it from your own file.
- The story agent must not edit `index.html`. Everything it needs is in `ctx`. If `ctx` is missing something, derive it from `ctx.scene` / `ctx.gltf` or report it.

### `ctx` passed to `playStory(ctx)`
```js
{ THREE, renderer, scene, camera, canvas, coarse /* touch device */, C /* colliders.json */, sfx, AnimSet /* the game's crossfade helper class */,
  floorH(x, z) /* floor height incl. rugs */, onResize() /* game's resize: sets size + fov for the game camera */,
  kitchen /* kitchen root, already in scene, unlit baked */, gltf: { cat, mouse, realcat /* null until the GLB exists */ },
  game: { catRoot, catModel, catAnim, mouseRoot, mouseAnim, liquid, eyes, eyeMat, shCat, shMouse, glassX, glassZ, CAT_SCALE, MOUSE_SCALE },
  mats: { jelly, glassMat(a0, a1, rim), makeEyeTex(), makeBlobTex(), uSunView, sunDir },
  fadeEl /* full-screen black div, set style.opacity */, hideLoad() /* fades out the loading bar */ }
```
- The story may move, show, hide and animate the game's cat and mouse (`catRoot`, `mouseRoot`, `catAnim.play(...)`). `startGame()` then calls `resetWorld()`, which puts them back.
  - Leave `catModel.scale` at `CAT_SCALE` and both roots visible when you resolve.
  - Remove anything you added to the scene.
- The jelly shader needs `mats.uSunView.value.copy(mats.sunDir).transformDirection(camera.matrixWorldInverse)` every frame.
- The game loop has not started while the story runs. The story runs its own `requestAnimationFrame` loop and calls `renderer.render(scene, camera)`, then stops it before resolving.

## Sound API (`game/sfx.js`, already stubbed; keep it exactly)
```js
const sfx = createSfx();           // called once at module start
sfx.ready                          // Promise: all buffers synthesised (do the synthesis in small chunks; never block a frame > ~8 ms)
sfx.unlocked                       // boolean getter: AudioContext running
sfx.onUnlock(cb)                   // cb runs once when audio unlocks (or now, if already unlocked)
sfx.play(name, { vol = 1, rate = 1, pan = 0, at = null, delay = 0 })   // one-shot -> handle | null. at: {x,y,z} world pos -> distance gain + stereo pan from listener
sfx.loop(name, { vol = 1, rate = 1, at = null, fade = 0.15 })         // looping -> handle { stop(fade), setVol(v, ramp), setRate(r), setPos(p) }
sfx.listener(pos, forwardXZ)       // per frame: listener position {x,y,z} and facing {x,z} (camera)
sfx.ambience(on)                   // room tone + distant birds outside the window + wall clock + leaves, self-scheduled, quiet
sfx.setMaster(v); sfx.duck(amount, sec)
```
- Unknown names, or calls before unlock, are silent no-ops; do not throw.
- Audio unlocks on the first `pointerdown`/`keydown`/`touchend` anywhere; `sfx.js` adds those listeners itself.
- Random small pitch/volume variation per play is built in, so repeated footsteps never sound identical.
- `at` distance model: the full game is tiny (a cat 4.5 cm tall). Use a reference distance of about 0.3 m and roll-off to about 15% at 2.5 m.
- In the story the camera can be 0.2 to 1.5 m away; the story mostly calls without `at`.

### Sound names (callers use exactly these; the sound agent makes all of them)
- **Tiny jelly cat:**
  - `pawJelly`: a soft squishy footstep (called per footfall).
  - `jump` and `land`.
  - `dive`: a whoosh then a plop into the glass.
  - `splash`: small water splash with a glass ring.
  - `glassClink`.
  - `slurp`: suction pop out of the glass, with drips.
  - `drip`.
- **Abilities:**
  - Liquid forms: `melt` (squelch flattening into a puddle), `reform` (gloopy pop back to shape), `slither` (loop: wet sliding).
  - Split: `split` (burst of wet pops), `merge` (gloop), `pop` (a tiny bubble pop as a decoy dissolves).
  - Stretch: `stretch` (rubbery taffy stretch), `snap` (rubbery thwap back).
  - Ice: `freeze` (ice crackling as it forms), `iceSlide` (loop: an ice block scraping across wood), `iceMelt` (crackle, then drips), `iceBump` (ice knock).
  - `fridgeHum`: loop, very low, mostly the compressor's mechanical rattle.
- **Mouse:**
  - `mouseStep`: tiny claw ticks on wood.
  - `squeak` (varied) and `squeakAlert` (sharp).
  - `sniff`.
  - `mouseLunge`: a scrabble with a squeal.
  - `chomp`: a soft bite thump, not gory.
- **Game:**
  - `caught`: thump, squish and a whoosh.
  - `respawn`: a soft gloop.
  - `heartbeat`: one lub-dub, called per beat.
  - `promptShow`: a soft water-drop plink or a light wooden tick.
  - `viewSwitch`: a soft air whoosh.
  - `mouseLost`: the mouse gives up, a small huff or sniff.
- **Story (realistic cat and the anomaly):**
  - `purr` (loop), `catStep` (soft padded paw on wood), `catLand`, `hiss`.
  - `jarClink`, `pour` (liquid pouring into a glass jar), `bubbles`.
  - `mouseScurry` (loop).
  - `rumble`: a deep low swell.
  - `shimmer`: a wet finger rubbing a wine-glass rim, a few detuned partials. This is acoustic; nothing synthy.
  - `shrink`: a rubbery squeeze sliding down in pitch, then a small pop.
  - `whoosh`: transitions.
  - `thud`: a big soft impact.
  - `tick`: one wall-clock tick.

## Abilities (abilities agent, in `index.html`)
Each ability exists only in its situation.
- **When the situation is there:**
  - Show a prompt pill at the bottom centre: a key cap plus a short Korean verb phrase, with a soft fade and slide.
  - On touch devices, show no key cap; the pill itself is the button (an icon-sized bubble, tap it).
  - Show at most two pills at once.
  - Play `promptShow` when a pill appears.
  - Tapping a pill must not also switch the view.
- **Keys, one per ability:**

| Key | Ability (sheet) | Situation | What happens |
|---|---|---|---|
| Space | 유리잔 안 | near the glass (existing) | existing dive/hide; pill "유리잔 속으로 숨기" / when inside "유리잔에서 나오기". Space only (E is now the gap key). |
| E | 틈새로 통과하기 | at a gap mouth under a cabinet/fridge/stove plinth | cat melts flat, slides under the plinth (hidden from the mouse), travels along the void under the cabinets to the paired mouth, reforms there. Mouse can't follow and loses track. |
| Q | 액체 상태 | standing in the spilled water puddle by the cat bowl (`GlassPuddle` node) | melts into a flat puddle with only the eyes peeking; hidden from the mouse while inside the puddle area; can slither slowly inside it; Q again or push out to reform. |
| X | 냉장고 안 (얼음 형태) | at the fridge front (cold air at the bottom grille) | slips under the fridge door with a puff of cold mist, pops out as an ice cube with the cat visible inside; slides with momentum (low friction, fast); the mouse can't bite it (bumps off, gives up); melts back after about 7 s (drips). |
| F | 분열하기 | the mouse is chasing within about 0.5 m (cooldown about 10 s) | splits into 4 small jelly blobs that scatter; 3 are decoys that wander, then pop after about 4 s; the mouse chases a decoy; the player controls one blob, which regrows into the cat after about 3 s. |
| C | 길게 늘어나기 | at a stool leg (the stools have low rungs; measure the heights in `assets/kitchen_full.blend`) | stretches up the leg like taffy onto the rung, a safe perch the mouse can't reach; C again to drop down. If no stool rung is usable, pick another low ledge and explain why in the report. |

- Each ability is made in code: scale, squash and wobble on the jelly cat, the existing jelly and liquid materials, and simple meshes. No new Blender work is needed.
- It needs a readable transformation (a squash and anticipation before, a wobble after) and sounds.
- Find the gap mouths, the puddle, the fridge front and the stool rungs from `game/colliders.json`, the kitchen GLB node bounds and `assets/kitchen_full.blend`. Blender's Python can read them headless.
- Mark each ability spot so it can be found from a distance, subtly: for example a faint glint, droplets or a dark gap line. It must not be a big arrow.
- Hiding in the puddle, the tunnel, the perch or the ice counts as "hidden" for the mouse AI, just like the glass.
- Keep every existing behaviour: movement, run, natural stop, the 5 views (P), reset (R), the joystick, the idle behaviours and catching/respawn.
- Mobile (375×812 portrait): the pills sit above the joystick and do not overlap it.
- Add sounds everywhere through `sfx`:
  - footsteps from the cat and mouse animation phase
  - mouse squeaks and sniffs
  - heartbeat while chased (the vignette already beats; sync the two)
  - caught and respawn
  - view switch
  - every ability
  - ambience when the game starts
- Update the listener every frame from the camera.

## Story (story agent, `game/story.js`)
- Real-time, in the game kitchen, wordless, with no text.
- About 6 to 8 shots of about 4 to 7 s each. Each shot auto-advances; a tap or key skips to the next shot, and holding (or Esc) skips the whole story.
- Each shot has character motion, a slow camera move and a subtle handheld sway. Use fades or cuts between shots and light cinematic framing (optional thin letterbox bars and a soft vignette in CSS).
- **Suggested beats:**
  1. Golden evening kitchen. The realistic black cat sleeps curled on the rug: it breathes, an ear twitches, the tail tip flicks. Dust motes drift in the sunbeams.
  2. **Liquid all along.** The cat wakes and walks to a big clear glass jar on the floor (a story-only prop made in code, wide enough for the cat), hops in and *pours* into it. It fills the jar as glossy black liquid with two yellow eyes that blink contentedly. A ripple.
  3. A mouse slips out from under a cabinet and sniffs around.
  4. The cat, reformed and sitting, notices it. Eye contact: alternating close-ups of the cat's yellow eyes (the pupils widen) and the mouse's narrowed eyes, with a heartbeat.
  5. **The anomaly.** Shimmering rings ripple out. The cat shrinks in wobbly steps, its fur turning into translucent black jelly, and pops into the tiny chibi jelly cat (the game cat, `gltf.cat`; it has a `Shrink` clip).
  6. Low and behind the tiny cat: the mouse looms huge, steps closer and lunges. A whoosh to black, then the game starts.
- **Realistic cat:** `ctx.gltf.realcat` (see the contract below). Until it exists, block the shots out with a stand-in: the jelly cat scaled to real-cat size, tinted black. Swap it in when the file appears.
- **Fur:** the GLB has no hair. Make a cheap shell-fur or fresnel-fuzz look in code for the realistic cat (story only; stay within the phone budget), so it reads as a soft short-haired black cat rather than plastic.
- **Sounds** through `ctx.sfx`: purr, steps, jar clink, pour, bubbles, scurry, squeaks, heartbeat, rumble, shimmer, shrink, whoosh, and room ambience.
- **Audio unlock:**
  - The story starts without a gesture, so audio is locked until the first tap or key.
  - While `!sfx.unlocked`, show a small muted-speaker icon in a corner; it is an icon, not text.
  - The first tap or key only unlocks audio; it does not skip.
  - Hide the icon once audio is unlocked.
- Call `ctx.hideLoad()` when the first shot is on screen.
- Keep the phone budget: the game's renderer, no post-processing passes, and only cheap CSS overlays.
- Expose `window.__story = { step(n, dt), shot, t }` for testing in a hidden browser pane, where rAF does not run.

## Realistic cat contract (`game/realcat-glb.json` from `game/realcat.glb`)
- **Look:** the round-0 cat: realistic proportions, black, yellow eyes with a dark slit or oval pupil, whiskers. Build it from `cat_build.py` (metaball body, rig, skinning, eyes, whiskers; it faces +X there).
- **Mesh:**
  - No particle hair in the GLB. The mesh is smooth with a black, slightly sheened material.
  - Optionally bake a subtle fur-direction normal map or roughness map, but only if it is small.
  - At most 20k triangles.
- **Objects:** mesh objects `RealCatBody` (material `RealCatFur`), `RealCatEyes` (material `RealCatEye`) and `RealCatWhiskers` (material `RealCatWhisker`, thin tubes or a few long quads), skinned to armature `RealCatRig`.
- **Scale and axes:** real size, about 0.25 to 0.28 m at the shoulder and about 0.45 m nose to rump. It faces −Y in Blender (+Z in three.js). The origin is on the floor under the body. SPEC.md axes and export rules apply (GLB, no Draco, 30 fps, in place).
- **Clips (exact names):**
  - `Idle`: loop, about 2.5 s; standing, breathing, a tail sway.
  - `Walk`: loop, about 1.0 s; report the stride speed in m/s.
  - `SleepCurl`: loop, about 3 s; curled up, breathing, an ear twitch.
  - `WakeStretch`: about 2.5 s; from curled up to standing with a front stretch.
  - `Sit`: about 1 s; ends in an upright sit pose.
  - `SitIdle`: loop, about 2.5 s; sitting and breathing, the tail tip flicks.
  - `Alert`: about 0.8 s; from sitting, ears up and head forward, then held.
  - `Startle`: about 0.6 s; a flinch back with ears flattening, then held.
  - `HopUp`: about 0.9 s; crouch, spring and tuck, in place. The story moves it; report the frame where it leaves the ground.
- **Preview renders** in `work/realcat/`: a turnaround and each clip's key pose. Also send a short report with clip durations and the walk speed.

## Testing notes (all agents)
- **Server:** `.claude/launch.json` config `game3d` serves `game/` at http://localhost:8766. Use `preview_start {name:"game3d"}`; it reuses the server if it is running.
- **Your own tab:** each agent works in its own browser tab (`tabs_create`, then `navigate` with that `tabId`), because several agents share the pane.
- **Cache:** add a query string like `index.html?v=<random>` on every reload; the Python server is cached.
- **Hidden pane:** requestAnimationFrame does not run while the pane is hidden. Advance frames with `__jc.step(n)` (game) or `__story.step(n)` (story), then take a screenshot.
- **Shortcut:** `#play` skips the story.
- **Phone budget:**
  - The game measured 17 to 25 draw calls and about 80k triangles, at pixel ratio 1.5 on phones.
  - Abilities and the story should stay under about 40 draw calls and 150k triangles, with no per-frame allocations in hot paths.
- **Report:** finish with a short report of what you made, what you checked and what you couldn't check.
