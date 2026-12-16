// story.js: the real-time, wordless story (SPEC2.md "Story"), played on the game's own renderer, scene and kitchen.
// playStory(ctx) resolves when the game should start. Timeline = accumulated dt inside our own rAF loop, so
// window.__story.step(n, dt) can drive it deterministically while the pane is hidden.
import * as SkeletonUtils from 'three/addons/utils/SkeletonUtils.js';

export function playStory(ctx) {
  return new Promise(resolve => { runStory(ctx, resolve); });
}

function runStory(ctx, resolve) {
  const { THREE, renderer, scene, camera, sfx, game, mats } = ctx;
  const V3 = THREE.Vector3;
  const D2R = Math.PI / 180;
  const clamp = (v, a, b) => (v < a ? a : v > b ? b : v);
  const lerp = (a, b, k) => a + (b - a) * k;
  const sm = (a, b, x) => { const t = clamp((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t); };
  const ease = x => sm(0, 1, x);
  const wrapA = a => { while (a > Math.PI) a -= 2 * Math.PI; while (a < -Math.PI) a += 2 * Math.PI; return a; };
  const yawTo = (ax, az, bx, bz) => Math.atan2(bx - ax, bz - az);
  const fl = (x, z) => ctx.floorH(x, z);

  // ---------------------------------------------------------------- staging (three.js metres, floor y=0)
  const REAL_H = 0.26;                                   // realistic cat height (ear tips)
  let TILT_Y = 0.12;                                     // body centre height: pitch pivot for diving / climbing out (real cat: from its height)
  const J = { x: -0.86, z: -0.02 };                      // the big glass jar (story prop)
  const JAR_R = 0.125, JAR_H = 0.236, LIQ_R = 0.1185, FILL = 0.135;
  const CAT0 = { x: -1.55, z: 0.55 };                    // asleep on the front gingham rug
  const nrm = (x, z) => { const l = Math.hypot(x, z) || 1; return { x: x / l, z: z / l }; };
  const dJ0 = nrm(CAT0.x - J.x, CAT0.z - J.z);
  const HOP = { x: J.x + dJ0.x * 0.38, z: J.z + dJ0.z * 0.38 };   // where it stands before hopping in
  const MA = { x: -1.6, z: -2.13 }, MB = { x: -1.5, z: -1.15 }, MC = { x: -1.38, z: -0.62 };   // mouse: under the fridge -> along the cabinets -> facing the cat
  const dJM = nrm(MC.x - J.x, MC.z - J.z);
  const CS = { x: J.x + dJM.x * 0.3, z: J.z + dJM.z * 0.3 };     // where the cat sits after reforming (toward the mouse)
  const dCM = nrm(MC.x - CS.x, MC.z - CS.z);                      // cat -> mouse
  const latCM = { x: dCM.z, z: -dCM.x };                          // right of the cat->mouse line
  const yawCM = Math.atan2(dCM.x, dCM.z), yawMC = yawCM + Math.PI;

  // ---------------------------------------------------------------- saved state (restored in finish)
  const saved = {
    near: camera.near, far: camera.far, fov: camera.fov,
    catVis: game.catRoot.visible, mouseVis: game.mouseRoot.visible,
    shCatVis: game.shCat.visible, shMouseVis: game.shMouse.visible,
    shMouseOp: game.shMouse.material.opacity, shMouseScale: game.shMouse.scale.clone(),
    shCatOp: game.shCat.material.opacity,
    catScale: game.CAT_SCALE,
  };
  const added = [];                      // scene objects we add
  const addObj = o => { scene.add(o); added.push(o); return o; };

  // ---------------------------------------------------------------- the realistic cat (or its stand-in)
  // ---------------------------------------------------------------- jar conform (vertex shader, world space)
  // While the cat pours into the jar or climbs out, every vertex below the mouth is squeezed radially inside the glass
  // (soft limit at uCR) and anything that would sink under the jar floor piles up into a pool layer of height uCPool,
  // which sits inside the opaque black liquid. The cat keeps its size: the jar shapes it, nothing crosses the glass.
  const CU = {
    uCJar: { value: new THREE.Vector4(0, 0, 0, 1) },   // jar axis x, z, floor y, mouth y
    uCR: { value: 0.104 }, uCK: { value: 0 }, uCPool: { value: 0.02 },
  };
  const CONF_HEAD = `uniform vec4 uCJar; uniform float uCR, uCK, uCPool;
  vec3 jarConform(vec3 p) {
    if (uCK <= 0.0) return p;
    vec2 d = p.xz - uCJar.xy;
    float r = length(d);
    float below = smoothstep(-0.015, 0.012, uCJar.w - p.y) * uCK;   // funnels in just above the mouth, full inside
    float r0 = 0.55 * uCR;
    if (r > r0 && below > 0.0) {
      float rr = r0 + (uCR - r0) * (1.0 - exp(-(r - r0) / (uCR - r0)));
      p.xz = mix(p.xz, uCJar.xy + d * (rr / r), below);
      r = mix(r, rr, below);
    }
    float inside = 1.0 - smoothstep(uCR, uCR + 0.03, r);
    float top = uCJar.z + uCPool;
    if (p.y < top) p.y = mix(p.y, uCJar.z + uCPool * exp((p.y - top) / uCPool), uCK * inside);
    return p;
  }
  `;
  const CONF_PROJ = THREE.ShaderChunk.project_vertex.replace('mvPosition = modelViewMatrix * mvPosition;',
    'mvPosition = viewMatrix * vec4(jarConform((modelMatrix * mvPosition).xyz), 1.0);');
  function withConform(m, key) {
    const prev = m.onBeforeCompile, base = m.customProgramCacheKey();
    m.onBeforeCompile = (sh, r) => {
      if (prev) prev.call(m, sh, r);
      Object.assign(sh.uniforms, CU);
      sh.vertexShader = CONF_HEAD + sh.vertexShader.replace('#include <project_vertex>', CONF_PROJ);
    };
    m.customProgramCacheKey = () => base + '|conform' + key;
    m.needsUpdate = true;
  }

  const RC = buildRealCat();
  addObj(RC.root);
  withConform(RC.fur.main, 'M');
  RC.fur.shells.forEach((m, i) => withConform(m, 'S' + i));
  if (RC.eyes) withConform(RC.eyes.material, 'E');
  if (RC.whisk) withConform(RC.whisk.material, 'W');

  function buildRealCat() {
    const real = ctx.gltf.realcat;
    let model, clips, once;
    if (real) {
      // cloned so ctx.gltf.realcat stays untouched (a replay builds a fresh one); scaled to REAL_H below
      model = SkeletonUtils.clone(real.scene);
      clips = real.animations;
      once = ['WakeStretch', 'Sit', 'Alert', 'Startle', 'HopUp'];
    } else {
      // stand-in: the game's jelly cat cloned at real-cat size with the fur material
      model = SkeletonUtils.clone(ctx.gltf.cat.scene);
      model.scale.setScalar(REAL_H / 0.30);
      const map = { SleepCurl: 'CurledUp', WakeStretch: 'Stretch', Walk: 'Walk', HopUp: 'Jump', Sit: 'Sit', SitIdle: 'Sit',
        Alert: 'Sit', Startle: 'Shrink', Idle: 'Idle' };
      clips = [];
      for (const k in map) {
        const src = ctx.gltf.cat.animations.find(a => a.name === map[k]);
        if (src) { const c = src.clone(); c.name = k; clips.push(c); }
      }
      once = ['WakeStretch', 'Sit', 'Alert', 'Startle', 'HopUp', 'SleepCurl', 'SitIdle'];
    }
    model.rotation.set(0, 0, 0);
    // root (floor position, yaw) -> pivot (world-vertical squash) -> tilt (pitch about the body centre) -> model
    const root = new THREE.Group(); root.name = 'storyRealCat';
    const pivot = new THREE.Group(), tilt = new THREE.Group();
    tilt.position.y = TILT_Y; model.position.y = -TILT_Y;
    root.add(pivot); pivot.add(tilt); tilt.add(model);
    let k = 1;
    if (real) {
      // authored at real size (shoulder ~0.245 m, ears ~0.35 m). The brief's scale relations are total heights
      // (real cat ~0.26 m, mouse ~0.06 m, tiny cat 0.045 m) and the jar / hop / framing are staged for that, so
      // normalise the rest height to REAL_H. Clip speeds scale with k (RC.k). REAL_H = 0.35 would keep it native.
      model.scale.setScalar(1);
      model.updateMatrixWorld(true);
      const rb = new THREE.Box3().setFromObject(model, true), rh = rb.max.y - rb.min.y;
      if (rh > 0.05 && rh < 2) k = REAL_H / rh;
      model.scale.setScalar(k);
      TILT_Y = 0.46 * REAL_H;
      tilt.position.y = TILT_Y; model.position.y = -TILT_Y;
    }
    model.updateMatrixWorld(true);
    let body = null, eyes = null, whisk = null;
    const bones = {};
    model.traverse(o => {
      if (o.isBone) bones[o.name] = o;
      if (!o.isMesh) return;
      o.frustumCulled = false;
      const n = o.name, mn = (o.material && o.material.name) || '';
      if (/body/i.test(n) || mn === 'RealCatFur' || mn === 'CatJelly') { if (!body) body = o; }
      else if (/eye/i.test(n) || /eye/i.test(mn)) eyes = o;
      else if (/whisk/i.test(n) || /whisk/i.test(mn)) whisk = o;
      else if (!body) body = o;
    });
    // world height of the model at rest -> metres per geometry unit (for fur frequency and shell offsets)
    body.geometry.computeBoundingBox();
    const gb = body.geometry.boundingBox, gh = Math.max(1e-6, gb.max.y - gb.min.y);   // glTF is Y-up
    const wb = new THREE.Box3().setFromObject(body, true), wh = Math.max(1e-6, wb.max.y - wb.min.y);
    const mPerUnit = (real ? wh : REAL_H) / gh;
    const fur = makeFur(mPerUnit);
    body.material = fur.main;
    const shells = [];
    for (let i = 0; i < 2; i++) {
      const s = new THREE.SkinnedMesh(body.geometry, fur.shells[i]);
      s.name = 'storyFurShell' + i; s.frustumCulled = false; s.renderOrder = 1;
      s.bind(body.skeleton, body.bindMatrix);
      body.parent.add(s); shells.push(s);
      s.position.copy(body.position); s.quaternion.copy(body.quaternion); s.scale.copy(body.scale);
    }
    // eyes and whiskers draw after the fur shells (transparent pass, depth-tested) so the fuzz never speckles them
    let eyeU = null;
    if (eyes) {
      const em = eyes.material.clone();
      // real cat: pupils dilate with the pupil.L/R bones (rcOverrides); the stand-in remaps its painted pupils
      eyeU = real ? { uPupil: { value: 0 } } : pupilize(em, true);
      em.transparent = true; em.opacity = 1; em.depthWrite = true;
      eyes.material = em; eyes.renderOrder = 2;
    }
    if (whisk) {
      const wm = whisk.material.clone();
      if (wm.color) wm.color.setRGB(0.85, 0.82, 0.78);
      if (wm.roughness !== undefined) wm.roughness = 0.35;
      wm.transparent = true;
      whisk.material = wm; whisk.renderOrder = 2;
    }
    const anim = new ctx.AnimSet(model, clips, once);
    const findBone = re => { for (const k in bones) if (re.test(k)) return bones[k]; return null; };
    const head = findBone(/^head/i) || findBone(/head/i);
    const eyeL = findBone(/eye.*l$/i) || findBone(/eye_?l/i), eyeR = findBone(/eye.*r$/i) || findBone(/eye_?r/i);
    const chest = findBone(/chest/i) || findBone(/spine/i);
    const pupL = real ? findBone(/^pupil.*l$/i) : null, pupR = real ? findBone(/^pupil.*r$/i) : null;
    return { root, pivot, tilt, model, body, eyes, whisk, shells, fur, eyeU, anim, real: !!real, head, eyeL, eyeR, chest,
      pupL, pupR, k, chestBase: chest ? chest.scale.clone() : null };
  }

  // fur: one lit pass with fine strand bump + velvet sheen + fresnel fuzz, and 2 alpha shells for a soft silhouette.
  // uJelly 0..1 turns it into the glossy translucent black jelly (the anomaly).
  function makeFur(mPerUnit) {
    const U = {
      uJelly: { value: 0 }, uShim: { value: 0 }, uT: { value: 0 }, uWet: { value: 0 },
      uFurFreq: { value: 520 * mPerUnit },          // strand cells per geometry unit (~2 mm)
      uSunView: mats.uSunView,
    };
    const NOISE = `
      float fh3(vec3 p){ p = fract(p * 0.3183099 + vec3(0.71, 0.113, 0.419)); p *= 17.0; return fract(p.x * p.y * p.z * (p.x + p.y + p.z)); }
      float fvn(vec3 x){ vec3 i = floor(x), f = fract(x); f = f * f * (3.0 - 2.0 * f);
        return mix(mix(mix(fh3(i), fh3(i + vec3(1,0,0)), f.x), mix(fh3(i + vec3(0,1,0)), fh3(i + vec3(1,1,0)), f.x), f.y),
                   mix(mix(fh3(i + vec3(0,0,1)), fh3(i + vec3(1,0,1)), f.x), mix(fh3(i + vec3(0,1,1)), fh3(i + vec3(1,1,1)), f.x), f.y), f.z); }`;
    const VERT = (sh, off) => {
      sh.vertexShader = 'uniform float uFurFreq;\nvarying vec3 vFurP;\n' + sh.vertexShader.replace('#include <begin_vertex>',
        `#include <begin_vertex>
        vFurP = position * uFurFreq;
        ${off ? `transformed += normalize(normal) * ${off.toFixed(6)};` : ''}`);
    };
    const main = new THREE.MeshPhysicalMaterial({
      color: 0x060505, roughness: 0.6, metalness: 0, sheen: 1, sheenRoughness: 0.45, sheenColor: new THREE.Color(0.085, 0.07, 0.062),
      clearcoat: 0.0001, clearcoatRoughness: 0.06, envMapIntensity: 0.55,
    });
    main.onBeforeCompile = sh => {
      Object.assign(sh.uniforms, U);
      VERT(sh, 0);
      sh.fragmentShader = sh.fragmentShader
        .replace('#include <common>', '#include <common>\nuniform float uJelly, uShim, uT, uWet;\nuniform vec3 uSunView;\nvarying vec3 vFurP;\n' + NOISE + '\n')
        .replace('#include <normal_fragment_maps>', `#include <normal_fragment_maps>
        float furH = fvn(vFurP * vec3(1.0, 1.0, 0.3)) * 0.55 + fvn(vFurP * vec3(2.4, 2.4, 0.5) + 7.1) * 0.45;   // streaks along the body
        {
          float fw = length(fwidth(vFurP));
          float bk = (1.0 - smoothstep(0.35, 1.2, fw)) * (1.0 - uJelly) * (1.0 - 0.7 * uWet);
          vec3 dpx = dFdx(-vViewPosition), dpy = dFdy(-vViewPosition);
          float dhx = dFdx(furH), dhy = dFdy(furH);
          vec3 r1 = cross(dpy, normal), r2 = cross(normal, dpx);
          float det = dot(dpx, r1);
          vec3 grad = sign(det) * (dhx * r1 + dhy * r2);
          normal = normalize(abs(det) * normal - grad * 0.00035 * bk);
        }`)
        .replace('#include <opaque_fragment>', `
        {
          vec3 vd = normalize(vViewPosition);
          float nv = clamp(dot(normal, vd), 0.0, 1.0);
          float fz = pow(1.0 - nv, 2.2);
          float lit = 0.35 + 0.65 * clamp(dot(normal, uSunView) * 0.5 + 0.5, 0.0, 1.0);
          outgoingLight += vec3(0.30, 0.25, 0.21) * fz * (0.45 + 0.55 * furH) * lit * 0.3 * (1.0 - uJelly);
          float rim = pow(1.0 - nv, 2.6), thin = pow(1.0 - nv, 1.4);
          float back = pow(clamp(dot(-vd, uSunView), 0.0, 1.0), 2.0);
          outgoingLight += vec3(0.62, 0.27, 0.07) * (rim * 0.32 + back * thin * 0.9) * uJelly;
          outgoingLight += vec3(0.10, 0.04, 0.012) * (0.25 + 0.75 * thin) * 0.25 * uJelly;
          float band = sin(vFurP.y * 0.02 - uT * 7.0) * 0.5 + 0.5;
          outgoingLight += mix(vec3(1.0, 0.78, 0.4), vec3(0.62, 0.48, 1.0), band) * pow(1.0 - nv, 1.6) * uShim * (0.4 + 0.6 * band);
        }
        #include <opaque_fragment>`);
    };
    main.customProgramCacheKey = () => 'storyFurMain';
    const shellOff = [0.0016, 0.0032];
    const shells = shellOff.map((offM, i) => {
      const m = new THREE.MeshStandardMaterial({ color: 0x0d0b0a, roughness: 0.8, metalness: 0, transparent: true, depthWrite: false, envMapIntensity: 0.4 });
      const thr = i === 0 ? 0.42 : 0.56;
      m.onBeforeCompile = sh => {
        Object.assign(sh.uniforms, U);
        VERT(sh, offM / mPerUnit);
        sh.fragmentShader = sh.fragmentShader
          .replace('#include <common>', '#include <common>\nuniform float uJelly, uWet;\nvarying vec3 vFurP;\n' + NOISE + '\n')
          .replace('#include <opaque_fragment>', `
        {
          vec3 vd = normalize(vViewPosition);
          float nv = abs(dot(normal, vd));
          float s = fvn(vFurP * vec3(1.7, 1.7, 0.45) + ${(i * 13.7).toFixed(1)});
          float fw = length(fwidth(vFurP));
          float a = smoothstep(${thr.toFixed(2)}, ${(thr + 0.22).toFixed(2)}, s);
          a = mix(a, 0.35, smoothstep(0.4, 1.4, fw));
          a *= mix(0.35, 1.0, pow(1.0 - nv, 1.3));
          outgoingLight += vec3(0.22, 0.18, 0.15) * pow(1.0 - nv, 2.0) * 0.38;
          diffuseColor.a = a * ${i === 0 ? '0.85' : '0.6'} * (1.0 - uJelly) * (1.0 - uWet);
        }
        #include <opaque_fragment>`);
      };
      m.customProgramCacheKey = () => 'storyFurShell' + i;
      return m;
    });
    return { main, shells, U };
  }

  // pupils widen: radial remap of the eye texture around the pupil centre (map + emissive map)
  function pupilize(m, standIn) {
    const U = { uPupil: { value: 0 } };
    // stand-in: big round pupil (work/cat texture); real cat: vertical slit (work/realcat/realcat_eye.png) that opens wide
    const cx = standIn ? 0.49 : 0.5, cy = 0.5;
    const rp = standIn ? 0.26 : 0.14, R = standIn ? 0.46 : 0.42;
    const kx = standIn ? 1.32 : 3.2, ky = standIn ? 1.25 : 1.1;
    m.onBeforeCompile = sh => {
      Object.assign(sh.uniforms, U);
      // inside the pupil: magnified by k; toward the iris edge: blends back to the original texture
      const fn = `
      uniform float uPupil;
      vec2 pupUv(vec2 uv) {
        vec2 c = vec2(${cx.toFixed(3)}, ${cy.toFixed(3)});
        vec2 k = mix(vec2(1.0), vec2(${kx.toFixed(2)}, ${ky.toFixed(2)}), uPupil);
        vec2 d = uv - c;
        float r = length(d);
        if (r > ${R.toFixed(3)}) return uv;
        return c + mix(d / k, d, smoothstep(${rp.toFixed(3)}, ${R.toFixed(3)}, r));
      }
      `;
      sh.fragmentShader = sh.fragmentShader
        .replace('#include <common>', '#include <common>\n' + fn)
        .replace('#include <map_fragment>', THREE.ShaderChunk.map_fragment.replace(/vMapUv/g, 'pupUv(vMapUv)'))
        .replace('#include <emissivemap_fragment>', THREE.ShaderChunk.emissivemap_fragment.replace(/vEmissiveMapUv/g, 'pupUv(vEmissiveMapUv)'));
    };
    m.customProgramCacheKey = () => 'storyPupil' + (standIn ? 's' : 'r');
    return U;
  }

  // ---------------------------------------------------------------- the jar, the liquid cat and its eyes
  const jar = new THREE.Group(); jar.name = 'storyJar';
  addObj(jar);
  jar.position.set(J.x, fl(J.x, J.z), J.z);
  CU.uCJar.value.set(J.x, J.z, jar.position.y + 0.006, jar.position.y + JAR_H);
  {
    const pts = [[0.0, 0.004], [0.1, 0.004], [0.116, 0.007], [0.123, 0.016], [0.125, 0.03], [0.125, 0.165], [0.121, 0.192],
      [0.111, 0.21], [0.102, 0.219], [0.1, 0.226], [0.103, 0.232], [0.106, 0.236]].map(p => new THREE.Vector2(p[0], p[1]));
    const g = new THREE.LatheGeometry(pts, 48);
    const gm = mats.glassMat(0.035, 0.55, 0.9);
    const glass = new THREE.Mesh(g, gm); glass.renderOrder = 3; glass.name = 'storyJarGlass';
    jar.add(glass);
  }
  const liqMat = mats.jelly.clone(); liqMat.onBeforeCompile = mats.jelly.onBeforeCompile;
  liqMat.color.setHex(0x050304); liqMat.envMapIntensity = 0.35;
  const liqG = new THREE.CylinderGeometry(LIQ_R, LIQ_R * 0.93, 1, 44, 1, true); liqG.translate(0, 0.5, 0);
  const liquid = new THREE.Mesh(liqG, liqMat); liquid.position.y = 0.006; liquid.scale.y = 0.001; jar.add(liquid);
  const ripU = { uRipT: { value: 0 }, uRipA: { value: 0 }, uSunView: mats.uSunView };
  const topMat = new THREE.MeshPhysicalMaterial({ color: 0x050304, roughness: 0.08, metalness: 0, clearcoat: 1, clearcoatRoughness: 0.03, envMapIntensity: 0.9 });
  topMat.onBeforeCompile = sh => {
    Object.assign(sh.uniforms, ripU);
    sh.vertexShader = 'varying vec2 vRp;\n' + sh.vertexShader.replace('#include <begin_vertex>', '#include <begin_vertex>\nvRp = position.xy;');
    sh.fragmentShader = 'uniform float uRipT, uRipA;\nuniform vec3 uSunView;\nvarying vec2 vRp;\n' + sh.fragmentShader
      .replace('#include <normal_fragment_maps>', `#include <normal_fragment_maps>
      {
        float rr = length(vRp);
        float w = cos(rr * 140.0 - uRipT * 11.0) * exp(-rr * 9.0) * uRipA + cos(rr * 60.0 - uRipT * 4.0 + 1.3) * 0.08 * uRipA;
        vec2 dir = vRp / (rr + 1e-4);
        vec3 nw = normalize(vec3(-dir.x * w, 1.0, dir.y * w));
        normal = normalize((viewMatrix * vec4(nw, 0.0)).xyz);
      }`)
      .replace('#include <opaque_fragment>', `
      {
        float nv = clamp(dot(normal, normalize(vViewPosition)), 0.0, 1.0);
        outgoingLight += vec3(0.62, 0.27, 0.07) * pow(1.0 - nv, 2.6) * 0.25;
      }
      #include <opaque_fragment>`);
  };
  topMat.customProgramCacheKey = () => 'storyLiqTop';
  const liqTop = new THREE.Mesh(new THREE.CircleGeometry(LIQ_R * 0.995, 48), topMat);
  liqTop.rotation.x = -Math.PI / 2; jar.add(liqTop);
  const EYE_W = 0.14, EYE_H = 0.07, EYE_R = LIQ_R + 0.0012;
  const jEyeMat = new THREE.MeshBasicMaterial({ map: mats.makeEyeTex(), transparent: true, alphaTest: 0.04, depthWrite: true, toneMapped: false, opacity: 0 });
  const jEyes = new THREE.Mesh(new THREE.CylinderGeometry(EYE_R, EYE_R, EYE_H, 14, 1, true, -EYE_W / EYE_R / 2, EYE_W / EYE_R), jEyeMat);
  jEyes.renderOrder = 2; jar.add(jEyes);
  const blobTex = mats.makeBlobTex();
  const jarShadow = new THREE.Mesh(new THREE.PlaneGeometry(0.42, 0.42).rotateX(-Math.PI / 2),
    new THREE.MeshBasicMaterial({ map: blobTex, color: 0x000000, transparent: true, opacity: 0.4, depthWrite: false, toneMapped: false,
      polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -2 }));
  jarShadow.position.y = 0.0015; jarShadow.renderOrder = 1; jar.add(jarShadow);
  jar.traverse(o => { o.frustumCulled = true; });

  // ---------------------------------------------------------------- dust motes drifting in the sunbeams (1 draw call)
  const moteU = { uT: { value: 0 }, uMin: { value: new V3(-1.9, 0.0, -0.6) }, uSize: { value: new V3(1.4, 0.7, 1.4) },
    uPx: { value: 800 }, uOp: { value: 1 } };
  const motes = (() => {
    const N = 150, p = new Float32Array(N * 3), r = new Float32Array(N);
    let s = 12345; const rnd = () => (s = (s * 16807) % 2147483647) / 2147483647;
    for (let i = 0; i < N; i++) { p[i * 3] = rnd(); p[i * 3 + 1] = rnd(); p[i * 3 + 2] = rnd(); r[i] = rnd(); }
    const g = new THREE.BufferGeometry();
    g.setAttribute('position', new THREE.BufferAttribute(p, 3)); g.setAttribute('aR', new THREE.BufferAttribute(r, 1));
    const m = new THREE.ShaderMaterial({
      uniforms: moteU, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, toneMapped: false,
      vertexShader: `
        uniform float uT, uPx; uniform vec3 uMin, uSize; attribute float aR; varying float vA;
        void main() {
          vec3 q = position + vec3(sin(uT * 0.17 + aR * 40.0) * 0.03 + uT * 0.004, uT * (0.004 + 0.01 * aR), cos(uT * 0.13 + aR * 31.0) * 0.03);
          q = fract(q);
          vec3 w = uMin + q * uSize;
          vec4 mv = viewMatrix * vec4(w, 1.0);
          float d = max(-mv.z, 0.01);
          gl_PointSize = clamp(uPx * (0.0012 + 0.0016 * aR) / d, 1.0, 7.0);
          vec3 e = min(q, 1.0 - q);
          vA = smoothstep(0.0, 0.1, min(e.x, min(e.y, e.z))) * smoothstep(0.12, 0.4, d);
          vA *= 0.5 + 0.5 * sin(uT * (0.8 + 1.7 * aR) + aR * 23.0);
          // brighter inside the slanted sunbeam slabs from the window
          float beam = sin((w.z * 0.92 - w.y * 0.4 + w.x * 0.15) * 7.0) * 0.5 + 0.5;
          vA *= 0.35 + 0.65 * beam * beam;
          gl_Position = projectionMatrix * mv;
        }`,
      fragmentShader: `
        uniform float uOp; varying float vA;
        void main() { float r = length(gl_PointCoord - 0.5); float a = smoothstep(0.5, 0.05, r); gl_FragColor = vec4(vec3(1.0, 0.78, 0.48) * a * vA * uOp * 0.75, 1.0); }`,
    });
    const pts = new THREE.Points(g, m); pts.frustumCulled = false; pts.renderOrder = 5; pts.name = 'storyMotes';
    return pts;
  })();
  addObj(motes);

  // ---------------------------------------------------------------- anomaly fx: tilted rings, floor ripples, sparkles (3 draw calls)
  const fxRoot = new THREE.Group(); fxRoot.name = 'storyFx'; addObj(fxRoot);
  const ringG = new THREE.TorusGeometry(1, 0.011, 6, 96); ringG.rotateX(Math.PI / 2);
  const rings = new THREE.InstancedMesh(ringG, new THREE.MeshBasicMaterial({ color: 0xffffff, transparent: true, depthWrite: false,
    blending: THREE.AdditiveBlending, toneMapped: false }), 3);
  rings.frustumCulled = false; rings.renderOrder = 6;
  const ringCols = [new THREE.Color(1.0, 0.8, 0.45), new THREE.Color(0.66, 0.52, 1.0), new THREE.Color(1.0, 0.9, 0.8)];
  const tmpCol = new THREE.Color();
  for (let i = 0; i < 3; i++) rings.setColorAt(i, ringCols[i]);
  fxRoot.add(rings);
  const ripU2 = { uT: { value: 0 }, uA: { value: 0 }, uS: { value: 1 } };
  const ripple = new THREE.Mesh(new THREE.PlaneGeometry(1.6, 1.6).rotateX(-Math.PI / 2), new THREE.ShaderMaterial({
    uniforms: ripU2, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, toneMapped: false,
    polygonOffset: true, polygonOffsetFactor: -3, polygonOffsetUnits: -3,
    vertexShader: 'varying vec2 vP; void main(){ vP = position.xz; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }',
    fragmentShader: `
      uniform float uT, uA, uS; varying vec2 vP;
      void main() {
        float r = length(vP) / uS, a = 0.0;
        for (int i = 0; i < 4; i++) {
          float ti = uT - float(i) * 0.75;
          if (ti < 0.0) continue;
          float R = ti * 0.2, w = 0.004 + ti * 0.004;
          float d = (r - R) / w;
          a += exp(-d * d) * exp(-ti * 0.85);
        }
        a *= smoothstep(0.8, 0.5, length(vP));
        vec3 col = mix(vec3(1.0, 0.8, 0.45), vec3(0.65, 0.5, 1.0), 0.5 + 0.5 * sin(r * 30.0 - uT * 3.0));
        gl_FragColor = vec4(col * a * uA, 1.0);
      }`,
  }));
  ripple.renderOrder = 2; ripple.frustumCulled = false; fxRoot.add(ripple);
  const sparkU = { uT: { value: 0 }, uA: { value: 0 }, uPx: { value: 800 }, uS: { value: 1 }, uBurst: { value: 0 } };
  const sparks = (() => {
    const N = 70, p = new Float32Array(N * 3);
    let s = 777; const rnd = () => (s = (s * 16807) % 2147483647) / 2147483647;
    for (let i = 0; i < N; i++) { p[i * 3] = rnd(); p[i * 3 + 1] = rnd(); p[i * 3 + 2] = rnd(); }
    const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.BufferAttribute(p, 3));
    const m = new THREE.ShaderMaterial({
      uniforms: sparkU, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, toneMapped: false,
      vertexShader: `
        uniform float uT, uPx, uS, uBurst; varying float vA; varying vec3 vC;
        void main() {
          float a0 = position.x * 6.2832, h0 = position.y, rr = 0.35 + 0.75 * position.z;
          float h = fract(h0 + uT * (0.12 + 0.1 * position.z));
          float ang = a0 + uT * (1.2 + position.z) + h * 3.0;
          float rad = rr * (1.0 - 0.45 * h) * uS * 0.5 + uBurst * (0.4 + position.z) * uS;
          vec3 w = vec3(cos(ang) * rad, h * 1.25 * uS + uBurst * position.y * 0.6 * uS, sin(ang) * rad);
          vec4 mv = modelViewMatrix * vec4(w, 1.0);
          float d = max(-mv.z, 0.01);
          gl_PointSize = clamp(uPx * (0.0018 + 0.0022 * position.z) * (0.6 + 0.4 * uS) / d, 1.0, 9.0);
          vA = sin(h * 3.14159) * (0.55 + 0.45 * sin(uT * 9.0 + a0 * 3.0));
          vC = mix(vec3(1.0, 0.85, 0.55), position.y > 0.6 ? vec3(0.7, 0.55, 1.0) : vec3(1.0, 0.95, 0.9), step(0.45, position.z));
          gl_Position = projectionMatrix * mv;
        }`,
      fragmentShader: `
        uniform float uA; varying float vA; varying vec3 vC;
        void main() { float r = length(gl_PointCoord - 0.5); float a = smoothstep(0.5, 0.0, r); gl_FragColor = vec4(vC * a * a * vA * uA * 1.4, 1.0); }`,
    });
    const pts = new THREE.Points(g, m); pts.frustumCulled = false; pts.renderOrder = 6;
    return pts;
  })();
  fxRoot.add(sparks);
  fxRoot.visible = false;

  // ---------------------------------------------------------------- DOM: letterbox, vignette, muted-speaker icon, hold bar
  const style = document.createElement('style');
  style.textContent = `
  #storyUi{position:fixed;inset:0;pointer-events:none;z-index:5}
  #storyUi .lb{position:absolute;left:0;right:0;height:var(--lb);background:#000;transition:transform .7s ease}
  #storyUi .lb.t{top:0} #storyUi .lb.b{bottom:0}
  #storyUi{--lb:5.6vh}
  @media (max-aspect-ratio:1/1){#storyUi{--lb:3.6vh}}
  #storyUi .vg{position:absolute;inset:0;background:radial-gradient(ellipse 85% 80% at 50% 50%,rgba(0,0,0,0) 55%,rgba(20,8,2,.38) 85%,rgba(8,3,0,.62) 100%)}
  #storyUi.out .lb.t{transform:translateY(-100%)} #storyUi.out .lb.b{transform:translateY(100%)}
  #storyUi.out .vg{opacity:0;transition:opacity .7s}
  #storyUi .mute{position:absolute;right:max(14px,env(safe-area-inset-right));top:calc(var(--lb) + max(10px,env(safe-area-inset-top)));width:30px;height:30px;
    opacity:.72;transition:opacity .5s;animation:storyMute 2.4s ease-in-out infinite}
  #storyUi .mute.off{opacity:0;animation:none}
  @keyframes storyMute{0%,100%{transform:scale(1)}50%{transform:scale(.9)}}
  #storyUi .hold{position:absolute;left:0;bottom:0;height:3px;width:100%;background:rgba(255,226,170,.75);transform-origin:0 50%;transform:scaleX(0)}
  `;
  document.head.appendChild(style);
  const ui = document.createElement('div'); ui.id = 'storyUi';
  ui.innerHTML = `<div class="vg"></div><div class="lb t"></div><div class="lb b"><div class="hold"></div></div>
    <svg class="mute" viewBox="0 0 32 32" aria-hidden="true"><path d="M5 12h5l7-6v20l-7-6H5z" fill="rgba(255,244,227,.9)"/>
    <path d="M21.5 12.5l7 7m0-7l-7 7" stroke="rgba(255,244,227,.9)" stroke-width="2.4" stroke-linecap="round"/></svg>`;
  const loadEl = document.getElementById('load');
  document.body.insertBefore(ui, loadEl && loadEl.parentNode === document.body ? loadEl : null);
  const muteEl = ui.querySelector('.mute'), holdEl = ui.querySelector('.hold');
  const showMute = () => { muteEl.classList.toggle('off', !!sfx.unlocked); };
  showMute();
  sfx.onUnlock(() => muteEl.classList.add('off'));

  // ---------------------------------------------------------------- input: first gesture only unlocks; tap/key = next shot; hold or Esc = skip all
  const HOLD_SKIP = 0.75;
  const inp = { down: false, holdT: 0, unlockGesture: false, firstDone: false, ending: false };
  // the game's own unlock listener runs before ours in the same gesture, so remember the state at story start
  const lockedAtStart = !sfx.unlocked;
  const onDown = e => {
    if (done) return;
    if (e.type === 'keydown') {
      if (e.repeat) return;
      if (e.key === 'Escape' || e.code === 'Escape') { inp.firstDone = true; skipAll(); return; }
    }
    if (!inp.firstDone) {
      inp.firstDone = true;
      if (lockedAtStart || !sfx.unlocked) { inp.unlockGesture = true; return; }   // this gesture only unlocks audio
    }
    inp.down = true; inp.holdT = 0;
  };
  const onUp = () => {
    if (done) return;
    if (inp.unlockGesture) { inp.unlockGesture = false; return; }
    if (!inp.down) return;
    inp.down = false;
    if (inp.holdT < HOLD_SKIP) nextShot();
    inp.holdT = 0; holdEl.style.transform = 'scaleX(0)';
  };
  addEventListener('pointerdown', onDown, true); addEventListener('keydown', onDown, true);
  addEventListener('pointerup', onUp, true); addEventListener('pointercancel', onUp, true); addEventListener('keyup', onUp, true);

  // ---------------------------------------------------------------- sound helpers
  const loops = {};
  const play = (n, o) => { try { return sfx.play(n, o || {}); } catch (_) { return null; } };
  const loopOn = (n, o) => { if (loops[n]) return; try { loops[n] = sfx.loop(n, o || {}); } catch (_) { loops[n] = null; } };
  const loopOff = (n, f) => { const h = loops[n]; if (h) { try { h.stop(f === undefined ? 0.4 : f); } catch (_) {} } delete loops[n]; };
  const loopsOff = f => { for (const k in loops) loopOff(k, f); };
  try { sfx.ambience(true); } catch (_) {}

  // ---------------------------------------------------------------- per-frame helpers
  const CP = new V3(), CT = new V3(), tv = new V3(), tv2 = new V3(), tv3 = new V3(), fwd = new V3();
  const cam = { fov: 35, kw: 0.6, sway: 0.35, shake: 0, roll: 0 };
  const tmpM = new THREE.Matrix4(), tmpQ = new THREE.Quaternion(), tmpS = new V3(), dummy = new THREE.Object3D();
  const camAt = (px, py, pz, tx, ty, tz) => { CP.set(px, py, pz); CT.set(tx, ty, tz); };
  const camLerp = (k, a, b) => {   // a, b: [px,py,pz,tx,ty,tz]
    CP.set(lerp(a[0], b[0], k), lerp(a[1], b[1], k), lerp(a[2], b[2], k));
    CT.set(lerp(a[3], b[3], k), lerp(a[4], b[4], k), lerp(a[5], b[5], k));
  };

  const st = { cat: 'off', catX: 0, catZ: 0, catY: 0, catYaw: 0 };
  function placeRC(x, y, z, yaw, pitch) {
    RC.root.position.set(x, y, z);
    RC.root.rotation.set(0, yaw, 0);
    RC.tilt.rotation.set(pitch || 0, 0, 0);
  }
  function rcSquash(sy, sxz) { RC.pivot.scale.set(sxz, sy, sxz); }
  function setJelly(j) {
    const f = RC.fur, m = f.main;
    f.U.uJelly.value = j;
    m.roughness = lerp(0.62, 0.12, j);
    m.sheen = lerp(1, 0.0001, j);
    m.clearcoat = lerp(0.0001, 1, j);
    m.envMapIntensity = lerp(0.55, 0.85, j);
    m.color.setRGB(lerp(0.0037, 0.0034, j), lerp(0.003, 0.0025, j), lerp(0.0028, 0.0027, j));
    for (const s of RC.shells) s.visible = RC.root.visible && j < 0.98;
  }
  function rcSnap(name, atEnd) {
    const A = RC.anim;
    if (!A.acts[name]) return;
    A.snap(name);
    if (atEnd) { const e = A.acts[name]; e.a.time = e.dur; }
  }
  const mouse = game.mouseRoot, mAnim = game.mouseAnim, tcat = game.catRoot, tcAnim = game.catAnim;
  function placeMouse(x, z, yaw) { mouse.position.set(x, fl(x, z), z); mouse.rotation.set(0, yaw, 0); }
  function placeTiny(x, z, yaw) { tcat.position.set(x, fl(x, z), z); tcat.rotation.set(0, yaw, 0); }
  function shadowUnder(sh, x, z, yaw, sx, sz, op) {
    sh.visible = true; sh.position.set(x, fl(x, z) + 0.0012, z); sh.rotation.set(0, yaw, 0); sh.scale.set(sx, 1, sz); sh.material.opacity = op;
  }
  function animPhaseCross(e, prev, phases) {   // footfall detection on a looping clip
    const d = e.dur; if (!(d > 0)) return false;
    const a = (prev % d) / d, b = (e.a.time % d) / d;
    for (let i = 0; i < phases.length; i++) {
      const p = phases[i];
      if (a <= b ? (a < p && b >= p) : (a < p || b >= p)) return true;
    }
    return false;
  }
  function setMotes(x, y, z, sx, sy, sz, op) { moteU.uMin.value.set(x - sx / 2, y, z - sz / 2); moteU.uSize.value.set(sx, sy, sz); moteU.uOp.value = op; }
  function jarState(level, eyes, rip) {
    const L = Math.max(0.0005, level);
    liquid.visible = level > 0.002; liquid.scale.y = L;
    liqTop.visible = level > 0.002; liqTop.position.y = 0.006 + L;
    jEyes.visible = eyes > 0.01; jEyeMat.opacity = eyes;
    jEyes.position.y = 0.006 + Math.max(L - 0.04, 0.035);
    if (rip !== undefined) ripU.uRipA.value = rip;
  }
  let blinkClock = 0;
  function jarEyesFace(dt, lookX) {
    // keep the eye patch on the camera side; slow contented blinks
    jEyes.rotation.y = Math.atan2(camera.position.x - J.x, camera.position.z - J.z) + (lookX || 0);
  }
  function blinkAt(t, times, len) {
    let s = 1;
    for (let i = 0; i < times.length; i++) {
      const u = (t - times[i]) / len;
      if (u > 0 && u < 1) s = Math.min(s, 1 - 0.92 * Math.sin(u * Math.PI));
    }
    return s;
  }

  // ---------------------------------------------------------------- shots
  // Each shot: dur, enter() puts everything in place for t=0, update(t, dt) sets the frame as a function of t,
  // cues [[time, fn]] fire once when the shot clock crosses them. fadeIn/fadeOut are dips to black.
  let walkPrev = 0, mouseStepPrev = 0;

  const SHOTS = [];

  // 1. golden evening kitchen: the realistic black cat asleep on the rug, breathing; dust in the sunbeams
  const yaw0 = yawTo(CAT0.x, CAT0.z, HOP.x, HOP.z), yawSleep = 1.35;
  SHOTS.push({
    name: 'sleep', dur: 6.0, fadeIn: 0, fadeOut: 0,
    eyesShut: () => 1,                                    // realcat: no eyelids, eye bones squashed shut
    enter() {
      showRC(true); placeRC(CAT0.x, fl(CAT0.x, CAT0.z), CAT0.z, yawSleep); rcSquash(1, 1); setJelly(0);
      rcSnap('SleepCurl', !RC.real);
      jarState(0, 0, 0); jar.visible = true;
      mouse.visible = false; tcat.visible = false; game.shMouse.visible = false;
      setMotes(-1.45, 0.0, 0.3, 1.5, 0.8, 1.8, 1);
      loopOn('purr', { vol: 0.55 });
    },
    update(t) {
      if (!RC.real) breathe(t, 0.018);   // realcat breathes in rcOverrides (after the mixer)
      shadowUnder(game.shCat, CAT0.x, CAT0.z, yawSleep, 6.2, 4.4, 0.5);
      // low, looking past the sleeping cat toward the sunlit window; slow dolly in and down
      const k = ease(t / 6.0);
      camLerp(k, [-1.97, 0.15, 1.62, -1.42, 0.22, 0.2], [-1.84, 0.105, 1.3, -1.43, 0.18, 0.24]);
      cam.fov = 34; cam.kw = 0.5; cam.sway = 0.3;
    },
    cues: [[0.6, () => play('tick', { vol: 0.5 })], [3.2, () => play('tick', { vol: 0.4 })]],
  });

  // 2. it wakes, stretches and pads over to the big glass jar
  const WALK_SPEED = RC.real ? 0.2835 * RC.k : 0.2;      // realcat Walk clip: 0.2835 m/s in place at native size
  const dWalk = Math.hypot(HOP.x - CAT0.x, HOP.z - CAT0.z);
  // realcat WakeStretch: enter it at 0.85 s with a crossfade from SleepCurl, past the in-between roll frame where
  // the tail sticks out stiffly; it ends on Idle's first frame, where the walk picks up
  const WS_T0 = 0.35, WS_SKIP = 0.85;
  const T_WAKE = RC.real ? WS_T0 + 2.5 - WS_SKIP : 1.6;
  SHOTS.push({
    name: 'wake', dur: 6.0, fadeIn: 0, fadeOut: 0,
    eyesShut: t => 1 - sm(0.35, 0.95, t), blinks: [3.7],
    enter() {
      showRC(true); rcSquash(1, 1); setJelly(0); jarState(0, 0, 0);
      placeRC(CAT0.x, fl(CAT0.x, CAT0.z), CAT0.z, yawSleep);
      rcSnap('SleepCurl', !RC.real);
      if (!RC.real) RC.anim.play('WakeStretch', 0.5, true);
      walkPrev = 0;
      setMotes(-1.25, 0.0, 0.25, 1.5, 0.7, 1.5, 0.9);
    },
    update(t) {
      if (RC.real && t >= WS_T0 && t < T_WAKE && RC.anim.name === 'SleepCurl') RC.anim.play('WakeStretch', 0.6, true, WS_SKIP);
      const tw = t - T_WAKE, wd = Math.max(0, tw) * WALK_SPEED, u = clamp(wd / dWalk, 0, 1);
      const x = lerp(CAT0.x, HOP.x, u), z = lerp(CAT0.z, HOP.z, u);
      const yaw = lerp(yawSleep, yaw0, sm(T_WAKE - 0.3, T_WAKE + 0.9, t));
      if (tw > 0 && u < 1) {
        if (RC.anim.name !== 'Walk') RC.anim.play('Walk', 0.4, false, 0, RC.real ? 1 : 1.1);
        const e = RC.anim.acts.Walk;
        if (e && animPhaseCross(e, walkPrev, [0.1, 0.35, 0.6, 0.85])) play('catStep', { vol: 0.45 });
        if (e) walkPrev = e.a.time;
      } else if (u >= 1 && RC.anim.name === 'Walk') RC.anim.play('Idle', 0.4);
      placeRC(x, fl(x, z), z, yaw);
      shadowUnder(game.shCat, x, z, yaw, 4.2, 7.0, 0.45);
      // from the front-right: the cat crosses left to right toward the jar; the camera trucks and pans with it
      const k = ease(t / 6);
      const lead = lerp(0.05, 0.36, sm(T_WAKE - 0.4, T_WAKE + 1.5, t)) * (1 - 0.55 * portK());
      camAt(lerp(-0.86, -0.74, k), lerp(0.14, 0.12, k), lerp(1.1, 0.98, k), lerp(x, J.x, lead), 0.1, lerp(z, J.z, lead));
      cam.fov = 34; cam.kw = 0.5; cam.sway = 0.35;
      if (t > 1.2) loopOff('purr', 1.2);
    },
    cues: [[0.4, () => play('catStep', { vol: 0.25 })]],
  });

  // 3. liquid all along: hops into the jar and pours itself in; black liquid with two blinking yellow eyes
  // realcat HopUp: airborne from frame 14 (0.467 s)
  const HOP_T0 = 0.5, HOP_LEAVE = RC.real ? 0.467 : 0.25, HOP_AIR = 0.55, POUR0 = HOP_T0 + HOP_LEAVE + HOP_AIR, POUR1 = POUR0 + 2.1;
  const POUR_P0 = 0.9;     // nose-down pitch when the nose reaches the mouth
  const POUR_DROP = 0.62;  // how far the root slides down while pouring: enough for the tail tip to pass the mouth
  // keep the lowest body point above floorY. Approximation: body centre TILT_Y above the root, half-length RC_L, pitched about the centre.
  const RC_L = 0.18;
  function liftFloor(y, floorY, pitch, syT) {
    const drop = TILT_Y * Math.cos(pitch) + RC_L * Math.abs(Math.sin(pitch));
    const low = y + syT * (TILT_Y - drop);
    return low < floorY ? y + (floorY - low) : y;
  }
  const yawJ = yawTo(HOP.x, HOP.z, J.x, J.z);
  SHOTS.push({
    name: 'pour', dur: 7.2, fadeIn: 0, fadeOut: 0.45,
    tailDroop: t => sm(POUR0 + 0.1, POUR0 + 0.9, t),
    enter() {
      showRC(true); rcSquash(1, 1); setJelly(0); jarState(0, 0, 0);
      placeRC(HOP.x, fl(HOP.x, HOP.z), HOP.z, yawJ);
      rcSnap('Idle');
      setMotes(J.x, 0.0, J.z, 1.2, 0.6, 1.2, 0.9);
      ripU.uRipT.value = 0;
    },
    update(t, dt) {
      const jy = jar.position.y;
      if (t >= HOP_T0 && RC.anim.name === 'Idle' && t < POUR0) RC.anim.play('HopUp', 0.12, true);
      // flight: from the floor beside the jar, arc over the rim, nose-down into the mouth
      const ua = clamp((t - HOP_T0 - HOP_LEAVE) / HOP_AIR, 0, 1);
      let x = lerp(HOP.x, J.x, ua), z = lerp(HOP.z, J.z, ua);
      const y0 = fl(HOP.x, HOP.z), yEnd = jy + JAR_H + 0.03;
      let y = y0 * (1 - ua) + yEnd * ua + 4 * 0.06 * ua * (1 - ua);
      let pitch = POUR_P0 * sm(0.3, 1.0, ua);
      let jl = 0, kc = sm(0.8, 1.0, ua);
      const up = clamp((t - POUR0) / (POUR1 - POUR0), 0, 1);
      if (t >= POUR0) {
        // pouring: it slides nose-first straight down through the mouth at full size. The jar-conform shader squeezes
        // everything below the mouth inside the glass and pools what reaches the bottom into the rising black liquid.
        const e = up < 0.5 ? 2 * up * up : 1 - 2 * (1 - up) * (1 - up);   // eases in, flows, eases out as the tail slips in
        pitch = lerp(POUR_P0, 1.3, sm(0, 0.35, up));
        y = yEnd - POUR_DROP * e;
        jl = FILL * sm(0.1, 0.97, up);
        x = J.x; z = J.z; kc = 1;
      } else y = liftFloor(y, fl(x, z), pitch, 1);
      CU.uCK.value = kc; CU.uCPool.value = Math.max(0.02, jl - 0.004);
      setJelly(0.55 * sm(0.0, 0.5, up));
      RC.fur.U.uWet.value = sm(0.0, 0.4, up);
      showRC(up < 0.995);
      placeRC(x, y, z, yawJ, pitch); rcSquash(1, 1);
      if (t < HOP_T0 + HOP_LEAVE + 0.1) shadowUnder(game.shCat, HOP.x, HOP.z, yawJ, 4.2, 7.0, 0.45 * (1 - ua));
      else game.shCat.visible = false;
      const tEyes = POUR1 + 0.25;
      ripU.uRipT.value += dt;
      const rip = t > POUR0 ? 0.6 * Math.exp(-Math.max(0, t - POUR1) * 0.9) : 0;
      const blink = blinkAt(t, [tEyes + 1.1, tEyes + 2.6, tEyes + 3.4], 0.5);
      jarState(jl, sm(tEyes, tEyes + 0.5, t), rip);
      jEyes.scale.y = blink;
      jarEyesFace(dt, 0);
      // camera: front-right of the jar, a little above the rim so the surface reads; slow push in
      const k = ease(t / 7.2);
      camLerp(k, [J.x + 0.62, 0.33, J.z + 1.04, J.x - 0.1, 0.19, J.z + 0.06], [J.x + 0.43, 0.26, J.z + 0.7, J.x - 0.02, 0.13, J.z + 0.0]);
      CT.y += 0.11 * sm(HOP_T0, HOP_T0 + 0.5, t) * (1 - sm(POUR0 + 0.2, POUR0 + 1.5, t));   // tilt up with the leap
      cam.fov = 34; cam.kw = 0.6; cam.sway = 0.3;
    },
    cues: [
      [HOP_T0 + HOP_LEAVE - 0.05, () => play('whoosh', { vol: 0.25, rate: 1.3 })],
      [POUR0 - 0.05, () => play('jarClink', { vol: 0.7 })],
      [POUR0 + 0.1, () => play('pour', { vol: 0.85 })],
      [POUR1 - 0.4, () => play('bubbles', { vol: 0.6 })],
      [POUR1 + 0.5, () => { play('drip', { vol: 0.4 }); loopOn('purr', { vol: 0.3 }); }],
      [POUR1 + 2.6, () => play('bubbles', { vol: 0.3, rate: 1.2 })],
    ],
    exit() { loopOff('purr', 0.6); RC.fur.U.uWet.value = 0; },
  });

  // 4. a mouse slips out from under the fridge and sniffs around
  const dMouse = Math.hypot(MB.x - MA.x, MB.z - MA.z), M_SPEED = 0.36, M_T0 = 0.5, M_T1 = M_T0 + dMouse / M_SPEED;
  const yawMAB = yawTo(MA.x, MA.z, MB.x, MB.z);
  SHOTS.push({
    name: 'mouse', dur: 5.6, fadeIn: 0.45, fadeOut: 0,
    enter() {
      showRC(false); jarState(FILL, 1, 0); game.shCat.visible = false;
      mouse.visible = true; placeMouse(MA.x, MA.z, yawMAB);
      mAnim.snap('Idle');
      setMotes(-1.5, 0.0, -1.2, 0.9, 0.4, 1.4, 1);
      mouseStepPrev = 0;
    },
    update(t) {
      const u = clamp((t - M_T0) / (M_T1 - M_T0), 0, 1);
      // ease out at the end of the run
      const uu = u < 0.85 ? u : 0.85 + (1 - Math.pow(1 - (u - 0.85) / 0.15, 2)) * 0.15;
      const x = lerp(MA.x, MB.x, uu), z = lerp(MA.z, MB.z, uu);
      let yaw = yawMAB;
      if (t >= M_T0 && u < 1) { if (mAnim.name !== 'Run') mAnim.play('Run', 0.12, false, 0, 1.45); }
      else if (u >= 1) {
        if (t < M_T1 + 1.5) { if (mAnim.name !== 'Sniff') mAnim.play('Sniff', 0.25); }
        else if (mAnim.name !== 'LookAround') mAnim.play('LookAround', 0.3, true);
        yaw = yawMAB + 0.5 * sm(M_T1 + 0.2, M_T1 + 1.2, t);   // turns a little toward the room (and the jar)
      }
      placeMouse(x, z, yaw);
      shadowUnder(game.shMouse, x, z, yaw, 1, 1, 0.45);
      // low, long lens along the cabinet front; pans with the mouse
      const k = ease(t / 5.6);
      camAt(-1.41 + 0.02 * k, 0.028, -0.42 - 0.06 * k, lerp(lerp(MA.x, MB.x, 0.35), x, 0.7), 0.034, lerp(lerp(MA.z, MB.z, 0.35), z, 0.7));
      cam.fov = 18; cam.kw = 0.5; cam.sway = 0.25;
    },
    cues: [
      [M_T0 - 0.1, () => loopOn('mouseScurry', { vol: 0.7 })],
      [M_T1 - 0.1, () => loopOff('mouseScurry', 0.25)],
      [M_T1 + 0.15, () => play('squeak', { vol: 0.6 })],
      [M_T1 + 0.6, () => play('sniff', { vol: 0.6 })],
      [M_T1 + 1.2, () => play('sniff', { vol: 0.5, rate: 1.1 })],
    ],
    exit() { loopOff('mouseScurry', 0.2); },
  });

  // 5. the cat rises out of the jar, hops out and sits; it notices the mouse
  const R_UP0 = 0.5, R_UP1 = 2.0, R_HOP0 = 2.05, R_LAND = R_HOP0 + HOP_LEAVE + 0.5, R_CUT = R_LAND + 0.45;
  const yawOut = yawTo(J.x, J.z, CS.x, CS.z);
  SHOTS.push({
    name: 'reform', dur: 5.2, fadeIn: 0, fadeOut: 0,
    blinks: [R_LAND + 1.05],
    enter() {
      showRC(false); jarState(FILL, 1, 0.15); setJelly(0.5); RC.fur.U.uWet.value = 0.6;
      mouse.visible = true; placeMouse(MC.x, MC.z, yawMC); mAnim.snap('Idle');
      rcSnap('Idle');
      setMotes(J.x - 0.15, 0.0, J.z - 0.15, 1.3, 0.6, 1.3, 0.9);
      ripU.uRipT.value = 0;
    },
    update(t, dt) {
      const jy = jar.position.y;
      const ur = clamp((t - R_UP0) / (R_UP1 - R_UP0), 0, 1), er = ease(ur);
      const uh = clamp((t - R_HOP0 - HOP_LEAVE) / 0.5, 0, 1), eh = ease(uh);
      // the reverse of the pour, at full size: head first, the cat rises out of the liquid straight up the jar's axis.
      // The jar-conform shader keeps whatever is still below the mouth inside the glass and pooled in the draining
      // liquid. It levels out as it clears the mouth and ends perched on the rim, then hops down from there.
      // driven by the hind paws (~12 cm behind the pivot, the lowest point while head-up): they climb from the liquid to
      // the rim while the body levels out, so the cat is always supported by the jar and never hovers above it
      const P0 = -1.25, HB = 0.12;
      const hindY = (yr, p) => yr + TILT_Y * (1 - Math.cos(p)) - HB * Math.abs(Math.sin(p));
      const yLow = jy + 0.006 + FILL - 0.186 - TILT_Y, yRim = jy + JAR_H + 0.004;
      const h = lerp(hindY(yLow, P0), yRim, er);
      let x = J.x, z = J.z, yaw = yawOut;
      let pitch = lerp(P0, -0.06, sm(0.4, 1, ur));
      let y = h - TILT_Y * (1 - Math.cos(pitch)) + HB * Math.abs(Math.sin(pitch));
      let kc = 1;
      showRC(t > R_UP0 + 0.05);
      if (t >= R_HOP0) {
        if (RC.anim.name !== 'HopUp' && t < R_LAND) RC.anim.play('HopUp', 0.1, true);
        x = lerp(J.x, CS.x, eh); z = lerp(J.z, CS.z, eh);
        // realcat HopUp lifts its own root (~9 cm at the peak, ~3 cm tucked), so our arc is lower for it
        const yTop = yRim - TILT_Y * (1 - Math.cos(0.06)) + HB * Math.sin(0.06);   // where the rise ended
        y = lerp(yTop, fl(CS.x, CS.z), eh) + (RC.real ? 0.08 : 0.14) * Math.sin(uh * Math.PI);
        pitch = -0.06 * (1 - sm(0.0, 0.4, uh)) + 0.32 * Math.sin(uh * Math.PI) * sm(0.35, 0.7, uh);
        kc = 1 - sm(R_HOP0, R_HOP0 + HOP_LEAVE, t);
        y = liftFloor(y, fl(x, z) + 0.004, pitch, 1);
      }
      CU.uCK.value = kc; CU.uCPool.value = Math.max(0.02, FILL * (1 - sm(R_UP0, R_UP1 + 0.1, t)) - 0.004);
      if (t >= R_LAND && RC.anim.name === 'HopUp') RC.anim.play('Sit', 0.25, true);
      if (t >= R_LAND + 1.35 && RC.anim.name === 'Sit') RC.anim.play(RC.real ? 'Alert' : 'SitIdle', 0.4, true, RC.real ? 0 : 1.2);
      placeRC(x, y, z, yaw, pitch); rcSquash(1, 1);
      setJelly(0.5 * (1 - sm(R_HOP0, R_LAND + 0.6, t)));
      RC.fur.U.uWet.value = 0.6 * (1 - sm(R_LAND, R_LAND + 1.2, t));
      if (t > R_HOP0 + 0.2) shadowUnder(game.shCat, x, z, yaw, 4.2, 6.0, 0.45 * sm(R_HOP0, R_LAND, t)); else game.shCat.visible = false;
      ripU.uRipT.value += dt;
      jarState(FILL * (1 - sm(R_UP0, R_UP1 + 0.1, t)), 1 - sm(R_UP0 - 0.1, R_UP0 + 0.25, t), 0.5 * (1 - sm(R_UP1, R_UP1 + 1.5, t)));
      jEyes.scale.y = 1;
      jarEyesFace(dt, 0);
      placeMouse(MC.x, MC.z, yawMC);
      shadowUnder(game.shMouse, MC.x, MC.z, yawMC, 1, 1, 0.45);
      if (t < R_CUT) {
        // a: from the front-left, the jar on the right; the cat climbs out and hops away to the left
        const k = ease(t / R_CUT), f = sm(R_HOP0 - 0.2, R_LAND, t);
        const px = dJM.z, pz = -dJM.x;   // front-left
        const bx = lerp(J.x, CS.x, 0.5), bz = lerp(J.z, CS.z, 0.5);
        // the realcat is leggier (head and body sit higher than the chibi stand-in's): frame a touch higher and wider
        const rr = RC.real ? 1 : 0;
        // tilt up and ease back while the full-size cat climbs out and stands on the rim, settle as it hops down
        const lift = sm(R_UP0 + 0.3, R_UP1 - 0.1, t) * (1 - sm(R_HOP0 + HOP_LEAVE, R_LAND + 0.15, t));
        const dd = lerp(0.85, 0.78, k) * (1 + 0.22 * lift);
        camAt(bx + px * dd - dJM.x * 0.22, lerp(0.2, 0.18, k) + 0.02 * rr + 0.1 * lift, bz + pz * dd - dJM.z * 0.22,
          lerp(J.x, CS.x, lerp(0.15, 0.8, f)), 0.13 + 0.02 * rr + 0.17 * lift + (0.06 + 0.03 * rr) * Math.sin(f * Math.PI) * (1 - lift), lerp(J.z, CS.z, lerp(0.15, 0.8, f)));
        cam.fov = 34 + 4 * rr; cam.kw = 0.6; cam.sway = 0.35;
      } else {
        // b: three-quarter front-right of the sitting cat, the mouse in the distance; ears up, it has noticed
        // on tall screens swing round behind the cat so cat and mouse stack in depth instead of side by side
        const k = ease((t - R_CUT) / (5.2 - R_CUT)), P = portK(), rr = RC.real ? 1 : 0;
        const fw = lerp(0.25, -0.12, P), sd = lerp(0.55, 0.36, P) + 0.08 * rr;
        const ox = CS.x + dCM.x * fw - latCM.x * sd, oz = CS.z + dCM.z * fw - latCM.z * sd;
        const tf = 0.6 - 0.06 * rr;
        camAt(ox + latCM.x * 0.03 * k, lerp(0.13, 0.12, k) + 0.03 * P + 0.03 * rr, oz + latCM.z * 0.03 * k,
          lerp(CS.x, MC.x, tf), lerp(0.11, 0.1, k) + 0.025 * rr, lerp(CS.z, MC.z, tf));
        cam.fov = lerp(33, 30, k) + 3 * rr; cam.kw = lerp(0.75, 0.9, P); cam.sway = 0.35;
      }
    },
    cues: [
      [0.25, () => play('bubbles', { vol: 0.5 })],
      [R_UP0, () => play('slurp', { vol: 0.75 })],
      [R_UP1 - 0.3, () => play('reform', { vol: 0.6 })],
      [R_HOP0 + 0.2, () => play('whoosh', { vol: 0.2, rate: 1.4 })],
      [R_LAND, () => play('catLand', { vol: 0.7 })],
      [R_LAND + 0.3, () => play('drip', { vol: 0.35 })],
      [R_LAND + 0.9, () => play('drip', { vol: 0.25, rate: 1.2 })],
      [R_LAND + 1.4, () => play('squeak', { vol: 0.35, pan: -0.3 })],
    ],
    exit() { RC.fur.U.uWet.value = 0; setJelly(0); },
  });

  // 6. eye contact: the cat's eyes (pupils widen) / the mouse's narrowed eyes / the cat's eyes, heartbeat
  const E1 = 2.0, E2 = 3.6;
  SHOTS.push({
    name: 'eyes', dur: 5.6, fadeIn: 0, fadeOut: 0,
    blinks: [0.22],
    enter() {
      showRC(true); setJelly(0); rcSquash(1, 1);
      placeRC(CS.x, fl(CS.x, CS.z), CS.z, yawCM);
      rcSnap(RC.real ? 'SitIdle' : 'SitIdle', !RC.real);
      mouse.visible = true; placeMouse(MC.x, MC.z, yawMC); mAnim.snap('Idle');
      jarState(0, 0, 0);
      setMotes(lerp(CS.x, MC.x, 0.5), 0.0, lerp(CS.z, MC.z, 0.5), 1.0, 0.5, 1.0, 0.8);
    },
    update(t) {
      shadowUnder(game.shCat, CS.x, CS.z, yawCM, 4.2, 5.4, 0.45);
      shadowUnder(game.shMouse, MC.x, MC.z, yawMC, 1, 1, 0.45);
      if (RC.eyeU) RC.eyeU.uPupil.value = t < E1 ? sm(0.5, 1.5, t) : 1;
      if (t < E1 || t >= E2) {
        mouse.visible = false;   // behind the camera in the cat close-ups
        showRC(true);
        faceCam(t < E1 ? 0 : 1, t < E1 ? t : t - E2);
      } else {
        mouse.visible = true;
        mouseCam(t - E1);
      }
      if (t >= E1 && t < E2 && mAnim.name !== 'Idle') mAnim.play('Idle', 0.3);
    },
    cues: [
      [0.35, () => play('heartbeat', { vol: 0.8 })], [1.15, () => play('heartbeat', { vol: 0.8 })],
      [1.9, () => play('heartbeat', { vol: 0.85 })], [2.6, () => play('heartbeat', { vol: 0.85 })],
      [2.75, () => play('squeak', { vol: 0.3, rate: 0.9 })],
      [3.25, () => play('heartbeat', { vol: 0.9 })], [3.85, () => play('heartbeat', { vol: 0.9 })],
      [4.4, () => play('heartbeat', { vol: 0.95 })], [4.9, () => play('heartbeat', { vol: 1 })], [5.35, () => play('heartbeat', { vol: 1 })],
    ],
    exit() { mouse.visible = true; },
  });

  // 7. the anomaly: shimmering rings, it shrinks in wobbly steps, fur turns to jelly, pops into the tiny jelly cat
  const STEPS = [[1.45, 0.7], [2.3, 0.46], [3.05, 0.29]], POP = 3.75;
  const TINY = game.CAT_SCALE;
  SHOTS.push({
    name: 'shrink', dur: 6.6, fadeIn: 0, fadeOut: 0,
    enter() {
      showRC(true); setJelly(0); rcSquash(1, 1);
      placeRC(CS.x, fl(CS.x, CS.z), CS.z, yawCM);
      rcSnap('SitIdle', !RC.real);
      if (RC.eyeU) RC.eyeU.uPupil.value = 1;
      mouse.visible = true; placeMouse(MC.x, MC.z, yawMC); mAnim.snap('Idle');
      tcat.visible = false; placeTiny(CS.x, CS.z, yawCM);
      fxRoot.visible = true; fxRoot.position.set(CS.x, fl(CS.x, CS.z), CS.z);
      jarState(0, 0, 0);
      setMotes(CS.x, 0.0, CS.z, 1.0, 0.5, 1.0, 0.7);
    },
    update(t, dt) {
      // stepped scale with an elastic wobble after each step
      let s = 1, wob = 0;
      for (let i = 0; i < STEPS.length; i++) {
        const [ts, sv] = STEPS[i];
        if (t >= ts) {
          const prevS = i ? STEPS[i - 1][1] : 1, u = t - ts;
          const k = sm(0, 0.18, u);
          s = lerp(prevS, sv, k);
          wob = Math.exp(-u * 5) * Math.sin(u * 26) * 0.14;
        }
      }
      if (t >= STEPS[0][0] && RC.anim.name !== 'Startle' && t < POP) RC.anim.play('Startle', 0.12, true);
      const j = sm(0.9, POP - 0.2, t);
      setJelly(j);
      RC.fur.U.uShim.value = sm(0.6, 1.3, t) * (1 - sm(POP - 0.1, POP + 0.3, t)) * (0.6 + 0.4 * Math.sin(t * 13));
      RC.fur.U.uT.value = t;
      const preWob = t < STEPS[0][0] ? Math.sin(t * 31) * 0.012 * sm(0.6, 1.4, t) : 0;   // trembling before the first step
      const rs = Math.max(s, 0.001);
      placeRC(CS.x + preWob * 0.2, fl(CS.x, CS.z), CS.z, yawCM);
      RC.pivot.scale.set(rs * (1 - wob * 0.6), rs * (1 + wob), rs * (1 - wob * 0.6));
      const popped = t >= POP;
      showRC(!popped);
      // the tiny jelly cat pops out with an overshoot
      tcat.visible = popped;
      if (popped) {
        const u = t - POP;
        const k = 1 + Math.exp(-u * 6) * Math.sin(u * 22 + 0.4) * 0.45 + 0.35 * Math.exp(-u * 9);
        game.catModel.scale.setScalar(TINY * k);
        placeTiny(CS.x, CS.z, yawCM);
        if (tcAnim.name !== 'Shrink' && u < 1.0) tcAnim.play('Shrink', 0.05, true);
        if (u >= 1.0 && tcAnim.name === 'Shrink') tcAnim.play('LookUp', 0.35, true);
        shadowUnder(game.shCat, CS.x, CS.z, yawCM, 1, 1, 0.55);
      } else {
        shadowUnder(game.shCat, CS.x, CS.z, yawCM, 4.2 * rs, 5.4 * rs, 0.45);
      }
      // fx
      const fxA = sm(0.55, 1.2, t) * (1 - sm(POP + 0.8, POP + 2.3, t));
      const size = popped ? 0.06 : 0.2 * Math.max(rs, 0.35);
      ripU2.uT.value = Math.max(0, t - 0.6); ripU2.uA.value = fxA * 1.2; ripU2.uS.value = 1;
      sparkU.uT.value = t; sparkU.uA.value = fxA + (popped ? 1.5 * Math.exp(-(t - POP) * 3) : 0);
      sparkU.uS.value = size * 1.6; sparkU.uBurst.value = popped ? sm(0, 0.8, t - POP) * 0.6 : 0;
      for (let i = 0; i < 3; i++) {
        const ph = t * (0.9 + i * 0.35) + i * 2.1;
        const h = (0.25 + 0.35 * i + 0.12 * Math.sin(ph)) * (popped ? 0.05 : REAL_H * rs);
        const R = (popped ? 0.045 : 0.13 * Math.max(rs, 0.3)) * (1.0 + 0.22 * i + 0.08 * Math.sin(ph * 1.7));
        dummy.position.set(0, h, 0);
        dummy.rotation.set(0.22 * Math.sin(ph * 0.8 + i), ph * 0.3, 0.22 * Math.cos(ph * 0.7 + i * 1.3));
        dummy.scale.setScalar(R);
        dummy.updateMatrix();
        rings.setMatrixAt(i, dummy.matrix);
        const fl_ = fxA * (0.7 + 0.3 * Math.sin(t * 17 + i * 2.3)) * (1 + (popped ? 1.2 * Math.exp(-(t - POP) * 4) : 0));
        tmpCol.copy(ringCols[i]).multiplyScalar(fl_ * 0.9);
        rings.setColorAt(i, tmpCol);
      }
      rings.instanceMatrix.needsUpdate = true; rings.instanceColor.needsUpdate = true;
      // mouse: watching; after the pop it leans in, amused
      placeMouse(MC.x, MC.z, yawMC);
      shadowUnder(game.shMouse, MC.x, MC.z, yawMC, 1, 1, 0.45);
      if (popped && t > POP + 1.2 && mAnim.name !== 'Sniff') mAnim.play('Sniff', 0.3);
      // camera: low behind the mouse, zooming in and lowering as the cat shrinks (uncanny)
      const sCam = popped ? 0.17 : rs;
      const cx = MC.x + dCM.x * 0.28 - latCM.x * 0.1, cz = MC.z + dCM.z * 0.28 - latCM.z * 0.1;
      const ks = sm(0.17, 1, sCam);
      camAt(cx, lerp(0.04, 0.09, ks), cz, CS.x, lerp(0.035, 0.125, ks), CS.z);
      cam.fov = lerp(12, 34, ks) + 1.5 * ease(t / 6.6); cam.kw = 0.6; cam.sway = 0.45;
      if (popped) cam.shake = Math.max(cam.shake, 0.5 * Math.exp(-(t - POP) * 5));
    },
    cues: [
      [0.2, () => play('rumble', { vol: 0.8 })],
      [0.4, () => play('heartbeat', { vol: 0.8 })], [1.0, () => play('heartbeat', { vol: 0.7 })],
      [0.7, () => play('shimmer', { vol: 0.8 })],
      [STEPS[0][0] - 0.05, () => { play('hiss', { vol: 0.55 }); play('shrink', { vol: 0.8, rate: 1.0 }); }],
      [STEPS[1][0] - 0.05, () => play('shrink', { vol: 0.8, rate: 1.15 })],
      [STEPS[2][0] - 0.05, () => play('shrink', { vol: 0.85, rate: 1.3 })],
      [POP, () => { play('pop', { vol: 0.9 }); play('shimmer', { vol: 0.5, rate: 1.3 }); }],
      [POP + 1.4, () => play('squeak', { vol: 0.5, rate: 0.85 })],
    ],
    exit() { fxRoot.visible = false; RC.fur.U.uShim.value = 0; },
  });

  // 8. low behind the tiny cat: the mouse looms, steps closer and lunges -> whoosh to black
  const L_D0 = 0.34, L_D1 = 0.13, L_WALK = 1.7, L_LUNGE = 2.45;
  SHOTS.push({
    name: 'lunge', dur: 4.0, fadeIn: 0, fadeOut: 1.25,
    enter() {
      showRC(false); fxRoot.visible = false;
      jar.visible = false;   // behind the camera; on tall screens the dolly-back would put the lens inside the glass
      tcat.visible = true; placeTiny(CS.x, CS.z, yawCM); game.catModel.scale.setScalar(TINY);
      tcAnim.snap('Idle');
      mouse.visible = true; mAnim.snap('Walk');
      mouseStepPrev = 0;
      setMotes(CS.x, 0.0, CS.z, 0.6, 0.25, 0.6, 0.6);
    },
    update(t) {
      const uw = clamp(t / L_WALK, 0, 1);
      let d = lerp(L_D0, L_D1, 1 - (1 - uw) * (1 - uw));
      if (t < L_WALK) { if (mAnim.name !== 'Walk') mAnim.play('Walk', 0.2, false, 0, 1.6); }
      else if (t < L_LUNGE) { if (mAnim.name !== 'Sniff') mAnim.play('Sniff', 0.2); }
      else if (mAnim.name !== 'Lunge') mAnim.play('Lunge', 0.06, true);
      const lu = sm(L_LUNGE + 0.12, L_LUNGE + 0.32, t);
      if (t >= L_LUNGE) d -= 0.07 * lu;
      const mx = CS.x + dCM.x * d, mz = CS.z + dCM.z * d;
      placeMouse(mx, mz, yawMC);
      shadowUnder(game.shMouse, mx, mz, yawMC, 1, 1, 0.5);
      const e = mAnim.acts.Walk;
      if (t < L_WALK && e && animPhaseCross(e, mouseStepPrev, [0.0, 0.5])) play('mouseStep', { vol: 0.7 });
      if (e) mouseStepPrev = e.a.time;
      // tiny cat trembles
      const tr = Math.sin(t * 40) * 0.004 * sm(0.5, 2.0, t);
      placeTiny(CS.x + latCM.x * tr * 0.1, CS.z + latCM.z * tr * 0.1, yawCM + tr);
      game.catModel.scale.set(TINY * (1 + tr), TINY * (1 - tr * 0.5), TINY * (1 + tr));
      shadowUnder(game.shCat, CS.x, CS.z, yawCM, 1, 1, 0.55);
      // camera on the floor just behind and right of the tiny cat (it sits lower-left), looking up at the mouse's face
      const back = 0.1 - 0.014 * ease(t / 2.4);
      const cx = CS.x - dCM.x * back - latCM.x * 0.045, cz = CS.z - dCM.z * back - latCM.z * 0.045;
      const fx = CS.x + dCM.x * Math.max(d, 0.06), fz = CS.z + dCM.z * Math.max(d, 0.06);
      camAt(cx, 0.018 + 0.006 * lu, cz, lerp(CS.x, fx, 0.8), 0.042 + 0.03 * lu, lerp(CS.z, fz, 0.8));
      cam.fov = 46 + 6 * lu; cam.kw = 0.6; cam.sway = 0.6;
      if (t > L_LUNGE + 0.15) cam.shake = Math.max(cam.shake, 0.8 * (1 - sm(L_LUNGE + 0.15, L_LUNGE + 1.0, t)));
    },
    cues: [
      [0.3, () => play('squeak', { vol: 0.45, rate: 0.8 })],
      [L_WALK + 0.1, () => play('sniff', { vol: 0.7 })],
      [L_LUNGE - 0.2, () => play('squeakAlert', { vol: 0.9 })],
      [L_LUNGE, () => play('mouseLunge', { vol: 1 })],
      [L_LUNGE + 0.22, () => play('whoosh', { vol: 0.9 })],
      [L_LUNGE + 0.55, () => play('thud', { vol: 0.8 })],
    ],
  });

  // ---------------------------------------------------------------- helpers used by shots
  function showRC(v) {
    RC.root.visible = v;
    const j = RC.fur.U.uJelly.value;
    for (const s of RC.shells) s.visible = v && j < 0.98 && furNear;
  }
  let furNear = true;
  function breathe(t, amt, period) {
    if (!RC.chest || !RC.chestBase) return;
    const b = 1 + amt * (0.5 + 0.5 * Math.sin(t * 2 * Math.PI / (period || 3.0)));
    if (RC.real) { RC.chest.scale.x *= b; RC.chest.scale.z *= b; }   // every realcat clip keys the chest: scale on top, X/Z only
    else RC.chest.scale.copy(RC.chestBase).multiplyScalar(b);
  }
  // realcat bone overrides: breathing, blinks (eye bones squashed on Z and pulled 3.5 mm along local -Y; there are
  // no eyelids), pupil dilation. three's PropertyMixer only writes a property when the blended value changes, so
  // overrides left in the scene graph accumulate on constant tracks: render() applies them, draws, then restores.
  const _eyeAx = new V3();
  const ovBones = RC.real ? [RC.chest, RC.eyeL, RC.eyeR, RC.pupL, RC.pupR].filter(Boolean) : [];
  const ovSave = ovBones.map(() => ({ p: new V3(), s: new V3(), on: false }));
  // tail droop: upside down in the jar mouth the tail falls with gravity along the cat's back instead of sticking up
  const tailB = [];
  if (RC.real) { RC.model.traverse(o => { if (o.isBone && /^tail\d+$/i.test(o.name)) tailB.push(o); }); tailB.sort((a, b) => parseInt(a.name.slice(4)) - parseInt(b.name.slice(4))); }
  const tailSave = tailB.map(() => new THREE.Quaternion());
  let tailOn = false;
  const _ta = new V3(), _tb = new V3(), _td = new V3(), _tg = new V3(), _back = new V3();
  const _q = new THREE.Quaternion(), _qp = new THREE.Quaternion(), _qI = new THREE.Quaternion();
  function droopTail(w) {
    for (let i = 0; i < tailB.length; i++) tailSave[i].copy(tailB[i].quaternion);
    tailOn = true;
    RC.root.updateMatrixWorld(true);
    RC.tilt.getWorldQuaternion(_q); _back.set(0, 1, 0).applyQuaternion(_q);
    _tg.set(0, -1, 0).addScaledVector(_back, 0.4).normalize();
    for (let i = 0; i < tailB.length - 1; i++) {
      const b = tailB[i];
      b.updateMatrixWorld(true);
      b.getWorldPosition(_ta); tailB[i + 1].getWorldPosition(_tb);
      _td.subVectors(_tb, _ta).normalize();
      _q.setFromUnitVectors(_td, _tg); _qI.identity().slerp(_q, w * (0.55 + 0.45 * i / (tailB.length - 1)));
      b.parent.getWorldQuaternion(_qp);
      _q.copy(_qp).invert().multiply(_qI).multiply(_qp);
      b.quaternion.premultiply(_q);
    }
  }
  function rcSave() { for (let i = 0; i < ovBones.length; i++) { ovSave[i].p.copy(ovBones[i].position); ovSave[i].s.copy(ovBones[i].scale); ovSave[i].on = true; } }
  function rcRestore() {
    for (let i = 0; i < ovBones.length; i++) if (ovSave[i].on) { ovBones[i].position.copy(ovSave[i].p); ovBones[i].scale.copy(ovSave[i].s); ovSave[i].on = false; }
    if (tailOn) { for (let i = 0; i < tailB.length; i++) tailB[i].quaternion.copy(tailSave[i]); tailOn = false; }
  }
  function blinkK(t, times, len) {
    let k = 0;
    if (times) for (let i = 0; i < times.length; i++) { const d = (t - times[i]) / (len || 0.18); if (d > 0 && d < 1) k = Math.max(k, Math.sin(d * Math.PI)); }
    return k;
  }
  function rcOverrides(shot, t) {
    if (!RC.real || !RC.root.visible) return;
    rcSave();
    const alive = RC.fur.U.uJelly.value < 0.5;
    if (S.i === 0) breathe(t, 0.03, 3.2);
    else if (alive) breathe(t, 0.012, 1.6);
    let k = shot.eyesShut ? shot.eyesShut(t) : 0;
    k = Math.max(k, blinkK(t, shot.blinks));
    if (k > 0.001) for (const e of [RC.eyeL, RC.eyeR]) {
      if (!e) continue;
      e.scale.z *= lerp(1, 0.08, k);
      _eyeAx.set(0, 1, 0).applyQuaternion(e.quaternion);
      e.position.addScaledVector(_eyeAx, -0.0035 * k);
    }
    const pu = RC.eyeU ? RC.eyeU.uPupil.value : 0;
    if (pu > 0.001) for (const p of [RC.pupL, RC.pupR]) if (p) p.scale.x *= 1 + 1.7 * pu;
    const td = shot.tailDroop ? shot.tailDroop(t) : 0;
    if (td > 0.001 && tailB.length > 1) droopTail(td);
  }
  function eyeCenter(out) {
    if (RC.eyeL && RC.eyeR) {
      RC.eyeL.getWorldPosition(out); RC.eyeR.getWorldPosition(tv3); out.add(tv3).multiplyScalar(0.5);
    } else if (RC.head) RC.head.getWorldPosition(out);
    else out.set(RC.root.position.x, 0.18, RC.root.position.z);
    return out;
  }
  function faceCam(which, t) {
    // close-up on the cat's face from the mouse side (slightly below eye level)
    RC.model.updateMatrixWorld(true);
    eyeCenter(tv);
    const dist = which === 0 ? lerp(0.44, 0.37, ease(t / 2)) : lerp(0.34, 0.29, ease(t / 1.9));
    const side = which === 0 ? 0.1 : 0.02;
    CP.set(tv.x + dCM.x * dist + latCM.x * side, tv.y - (which === 0 ? 0.05 : 0.01), tv.z + dCM.z * dist + latCM.z * side);
    CT.set(tv.x, tv.y + (which === 0 ? -0.02 : 0.0), tv.z);
    cam.fov = which === 0 ? 30 : 20; cam.kw = which === 0 ? 0.5 : (RC.real ? 0.55 : 0.85);   // realcat eyes sit closer: keep the ECU tight on phones cam.sway = which === 0 ? 0.4 : 0.5;
  }
  function mouseCam(t) {
    // the mouse from the cat's side, a little above its eye line: narrowed eyes, whiskers twitching
    tv.set(MC.x, fl(MC.x, MC.z) + 0.042, MC.z);
    const dist = lerp(0.24, 0.2, ease(t / 1.6));
    CP.set(tv.x - dCM.x * dist - latCM.x * 0.03, tv.y + 0.03, tv.z - dCM.z * dist - latCM.z * 0.03);
    CT.set(tv.x, tv.y, tv.z);
    cam.fov = 24; cam.kw = 0.5; cam.sway = 0.45;
  }

  // ---------------------------------------------------------------- timeline state
  const S = { i: 0, t: 0, T: 0, cue: 0, fadeEnd: -1, endT: 0 };
  let done = false, raf = 0, last = 0, firstShown = false;

  function enterShot(i) {
    const prev = SHOTS[S.i];
    if (prev && prev.exit && S.i !== i) prev.exit();
    S.i = i; S.t = 0; S.cue = 0;
    CU.uCK.value = 0; CU.uCPool.value = 0.02;
    cam.shake = 0;
    rcRestore();
    RC.anim.update(0);
    // default cast: the game's tiny cat only exists after the shrink; shots opt in
    tcat.visible = false; game.shCat.visible = false;
    mouse.visible = false; game.shMouse.visible = false;
    jar.visible = true;
    if (game.catModel) game.catModel.scale.setScalar(TINY);
    SHOTS[i].enter();
  }
  function nextShot() {
    if (done || S.fadeEnd >= 0) return;
    if (S.i + 1 >= SHOTS.length) { skipAll(); return; }
    enterShot(S.i + 1);
    fireCues(-1, 0);
  }
  function skipAll() {
    if (done || S.fadeEnd >= 0) return;
    S.fadeEnd = 0;
    play('whoosh', { vol: 0.4 });
  }
  function fireCues(t0, t1) {
    const cues = SHOTS[S.i].cues || [];
    while (S.cue < cues.length && cues[S.cue][0] <= t1) {
      if (cues[S.cue][0] > t0 || (t0 < 0 && cues[S.cue][0] <= 0)) cues[S.cue][1]();
      S.cue++;
    }
  }

  function tick(dt) {
    if (done) return;
    S.T += dt;
    // hold to skip
    if (inp.down) {
      inp.holdT += dt;
      holdEl.style.transform = 'scaleX(' + clamp((inp.holdT - 0.15) / (HOLD_SKIP - 0.15), 0, 1).toFixed(3) + ')';
      if (inp.holdT >= HOLD_SKIP) { inp.down = false; holdEl.style.transform = 'scaleX(0)'; skipAll(); }
    }
    rcRestore();
    let shot = SHOTS[S.i];
    const t0 = S.t;
    S.t += dt;
    if (S.t >= shot.dur && S.fadeEnd < 0) {
      if (S.i + 1 < SHOTS.length) { enterShot(S.i + 1); shot = SHOTS[S.i]; fireCues(-1, 0); }
      else { S.t = shot.dur; S.fadeEnd = 0; S.endT = 0.45; }
    } else fireCues(t0, S.t);
    shot.update(Math.min(S.t, shot.dur), dt);
    // animation
    RC.anim.update(RC.root.visible ? dt : 0);
    if (tcat.visible) tcAnim.update(dt);
    if (mouse.visible) mAnim.update(dt);
    if (!RC.real && S.i === 0) breathe(S.t, 0.018);   // realcat: rcOverrides wraps each render instead
    // camera
    applyCamera(dt);
    // fades
    let fade = 0;
    if (shot.fadeIn > 0) fade = Math.max(fade, 1 - S.t / shot.fadeIn);
    if (shot.fadeOut > 0) fade = Math.max(fade, (S.t - (shot.dur - shot.fadeOut)) / shot.fadeOut);
    if (S.fadeEnd >= 0) {
      S.fadeEnd += dt;
      const fd = S.endT || 0.4;
      fade = Math.max(fade, S.fadeEnd / fd);
      if (S.fadeEnd >= fd + 0.15) { setFade(1); finish(); return; }
    }
    setFade(clamp(fade, 0, 1));
    moteU.uT.value = S.T;
    try { sfx.listener(camera.position, fwd.set(0, 0, -1).applyQuaternion(camera.quaternion)); } catch (_) {}
  }
  let fadeShown = -1;
  function setFade(v) {
    if (Math.abs(v - fadeShown) < 0.004 && !(v === 0 && fadeShown !== 0) && !(v === 1 && fadeShown !== 1)) return;
    fadeShown = v; ctx.fadeEl.style.opacity = v.toFixed(3);
  }

  const FOV_MAX = 62;
  // 0 on landscape (>= 1.3), 1 on a tall phone (<= 0.5): shots use it to re-centre two-shots
  function portK() { return clamp((1.3 - (camera.aspect || 1)) / 0.8, 0, 1); }
  function applyCamera(dt) {
    const asp = camera.aspect || 1;
    // keep a part of the 16:9 width visible on narrow screens: widen the fov, then dolly back
    const h169 = Math.atan(Math.tan(cam.fov * D2R / 2) * 16 / 9);
    const keepH = Math.atan(cam.kw * Math.tan(h169));
    const need = 2 * Math.atan(Math.tan(keepH) / asp) / D2R;
    let fov = Math.max(cam.fov, need), back = 1;
    if (fov > FOV_MAX) { back = Math.tan(fov * D2R / 2) / Math.tan(FOV_MAX * D2R / 2); fov = FOV_MAX; }
    camera.position.copy(CP).sub(CT).multiplyScalar(back).add(CT);
    if (camera.position.y < 0.012) camera.position.y = 0.012;
    camera.lookAt(CT);
    // handheld sway (deterministic sums of sines) + impact shake
    const T = S.T, a = cam.sway * D2R;
    const dist = CP.distanceTo(CT);
    camera.rotateY(a * (0.6 * Math.sin(T * 0.71 + 0.3) + 0.3 * Math.sin(T * 1.63 + 1.1) + 0.1 * Math.sin(T * 3.7 + 2.0)));
    camera.rotateX(a * 0.8 * (0.6 * Math.sin(T * 0.53 + 2.2) + 0.3 * Math.sin(T * 1.29 + 0.4) + 0.1 * Math.sin(T * 3.1 + 1.4)));
    camera.rotateZ(a * 0.6 * (0.7 * Math.sin(T * 0.37 + 0.9) + 0.3 * Math.sin(T * 1.1 + 2.7)));
    camera.position.y += dist * 0.004 * Math.sin(T * 0.9 + 0.5) * cam.sway;
    if (cam.shake > 0) {
      const s = cam.shake * 0.012;
      camera.rotateX(s * Math.sin(T * 61)); camera.rotateY(s * Math.sin(T * 53 + 1)); camera.rotateZ(s * 0.5 * Math.sin(T * 47 + 2));
      cam.shake = Math.max(0, cam.shake - dt * 1.5);
    }
    if (Math.abs(camera.fov - fov) > 1e-4) { camera.fov = fov; camera.updateProjectionMatrix(); }
    camera.updateMatrixWorld();
    mats.uSunView.value.copy(mats.sunDir).transformDirection(camera.matrixWorldInverse);
    // point sizes: pixels per metre at 1 m
    const ph = renderer.domElement.height || 800;
    const pxm = ph / (2 * Math.tan(fov * D2R / 2));
    moteU.uPx.value = pxm; sparkU.uPx.value = pxm;
    // fur shells only when close enough to matter
    furNear = dist < 1.6;
    for (const s of RC.shells) s.visible = RC.root.visible && furNear && RC.fur.U.uJelly.value < 0.98;
  }

  function render() {
    // realcat bone overrides exist only for the draw: the mixer (and any action it binds later) never sees them
    const sh = SHOTS[S.i];
    if (RC.real && sh) rcOverrides(sh, Math.min(S.t, sh.dur));
    renderer.render(scene, camera);
    rcRestore();
  }

  function frame(now) {
    raf = requestAnimationFrame(frame);
    let dt = (now - last) / 1000; last = now;
    if (window.__story && window.__story.paused) return;   // testing: step() drives the timeline instead
    if (!(dt > 0)) dt = 0.001; else if (dt > 0.05) dt = 0.05;
    tick(dt);
    if (!done) render();
  }

  // ---------------------------------------------------------------- finish: restore the game's state and resolve
  function finish() {
    if (done) return;
    done = true;
    if (raf) cancelAnimationFrame(raf); raf = 0;
    const cur = SHOTS[S.i]; if (cur && cur.exit) cur.exit();
    loopsOff(0.3);
    removeEventListener('pointerdown', onDown, true); removeEventListener('keydown', onDown, true);
    removeEventListener('pointerup', onUp, true); removeEventListener('pointercancel', onUp, true); removeEventListener('keyup', onUp, true);
    for (const o of added) scene.remove(o);
    // free story-only GPU resources (never the stand-in's geometry: SkeletonUtils.clone shares it with the game cat)
    const shared = new Set([RC.body.geometry]);
    for (const o of [jar, motes, fxRoot]) o.traverse(n => {
      if (n.geometry && !shared.has(n.geometry)) n.geometry.dispose();
      if (n.material) { if (n.material.map && n.material.map !== blobTex) n.material.map.dispose(); n.material.dispose(); }
    });
    blobTex.dispose();
    RC.fur.main.dispose(); RC.fur.shells.forEach(m => m.dispose());
    if (RC.eyes) RC.eyes.material.dispose();
    if (RC.real) RC.root.traverse(n => { if (n.isMesh && n.geometry) n.geometry.dispose(); });
    if (RC.chest && RC.chestBase) RC.chest.scale.copy(RC.chestBase);
    game.catRoot.visible = true; game.mouseRoot.visible = true;
    game.catModel.scale.setScalar(game.CAT_SCALE);
    game.shCat.visible = true; game.shMouse.visible = true;
    game.shCat.scale.set(1, 1, 1); game.shCat.material.opacity = saved.shCatOp;
    game.shMouse.scale.copy(saved.shMouseScale); game.shMouse.material.opacity = saved.shMouseOp;
    camera.near = saved.near; camera.far = saved.far; camera.fov = saved.fov;
    camera.updateProjectionMatrix();
    ctx.onResize();
    // reveal the game from black, retract the letterbox, then remove our DOM
    ui.classList.add('out');
    const fe = ctx.fadeEl;
    fe.style.transition = 'opacity .55s ease';
    requestAnimationFrame(() => { fe.style.opacity = '0'; });
    setTimeout(() => { fe.style.transition = ''; fe.style.opacity = '0'; ui.remove(); style.remove(); }, 800);
    if (window.__story) window.__story.done = true;
    resolve();
  }

  // ---------------------------------------------------------------- start
  window.__story = {
    step(n = 1, dt = 1 / 60) { for (let i = 0; i < n && !done; i++) tick(dt); if (!done) render(); return this.state; },
    get shot() { return SHOTS[S.i] ? SHOTS[S.i].name : ''; }, get i() { return S.i; }, get t() { return S.t; }, get T() { return S.T; },
    get state() { return { i: S.i, shot: SHOTS[S.i] && SHOTS[S.i].name, t: +S.t.toFixed(3), done }; },
    go(i, t = 0) { enterShot(i); fireCues(-1, 0); if (t > 0) this.step(Math.round(t * 60)); return this.state; },
    next: () => nextShot(), skip: () => skipAll(),
    view(p, t, fov) {   // testing: render from a free camera (use with paused)
      camera.position.set(p[0], p[1], p[2]); camera.lookAt(t[0], t[1], t[2]); camera.fov = fov || 35; camera.updateProjectionMatrix();
      camera.updateMatrixWorld(); mats.uSunView.value.copy(mats.sunDir).transformDirection(camera.matrixWorldInverse);
      render(); return renderer.info.render.calls;
    },
    info() { const r = renderer.info.render; return { calls: r.calls, tris: r.triangles, shot: SHOTS[S.i].name, t: +S.t.toFixed(2) }; },
    durations: SHOTS.map(s => [s.name, s.dur]),
    real: RC.real, ctx, RC, done: false, paused: /[?&]storypause/.test(location.search),
  };

  (async () => {
    // compile everything once while the loading bar still covers the canvas
    enterShot(0);
    const vis = [];
    const force = o => { vis.push([o, o.visible]); o.visible = true; };
    [RC.root, ...RC.shells, jar, liquid, liqTop, jEyes, fxRoot, mouse, tcat].forEach(force);
    try { if (renderer.compileAsync) await renderer.compileAsync(scene, camera); } catch (_) {}
    for (const [o, v] of vis) o.visible = v;
    enterShot(0); fireCues(-1, 0);
    tick(0.001);
    render();
    ctx.hideLoad();
    firstShown = true;
    last = performance.now();
    if (!done) raf = requestAnimationFrame(frame);
  })();
}
