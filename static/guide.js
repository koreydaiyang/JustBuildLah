/* HomeSteps scene guide (Developer B, added with A's agreement; self-contained).

   Puts the child's guide inside the real photo: it comes into the scene, walks to an
   object and points at it. A guide moves in one of two ways, chosen by an adult at review
   (`character.motion`):
     "poses"  Google AI drew the guide in several gestures (`character.poses`); the right
              picture is shown at the right moment (wave, point left/right, think, cheer,
              talk). This is the default for a generated guide.
     "rig"    the standing picture was cut into a body and limb layers (`character.rig`);
              each limb turns on its hinge. Offered when the figure is simple enough.
   Anything else moves as one piece.

   Motion follows the lesson: "standard" sensory mode gets hops and bounces, "calm"
   gets slow glides and fades, and a device set to reduced motion gets a still guide
   that is simply placed where it should be. Nothing here loops for ever. */

import { el } from './components.js';

const CSS = `
.hsg-layer { position: absolute; inset: 0; pointer-events: none; }
.hsg-puppet { position: absolute; left: 0; top: 0; pointer-events: none; will-change: translate; }
.hsg-figure {
  position: absolute; inset: 0; transform-origin: 50% 100%;
  filter: drop-shadow(0 3px 5px rgba(32, 30, 29, 0.38));
}
.hsg-figure img {
  position: absolute; inset: 0; width: 100%; height: 100%; display: block;
  user-select: none; -webkit-user-drag: none;
}
.hsg-figure img.hsg-pose { inset: auto; bottom: 0; opacity: 0; }
.hsg-figure img.hsg-pose.is-shown { opacity: 1; }
.hsg-figure--sticker img {
  object-fit: cover; border-radius: 50%; box-sizing: border-box;
  border: 4px solid var(--color-neutral-100, #f9f4ed); background: var(--color-neutral-100, #f9f4ed);
}
.hsg-shadow {
  position: absolute; left: 20%; right: 20%; bottom: -2.5%; height: 6%;
  border-radius: 50%; background: rgba(32, 30, 29, 0.3); filter: blur(3px);
}
.hsg-spot {
  position: absolute; box-sizing: border-box; opacity: 0; transition: opacity 0.35s ease;
  border: 4px solid var(--color-accent, #c67139); border-radius: var(--radius-md, 16px);
  box-shadow: 0 0 0 4px rgba(249, 244, 237, 0.85);
}
.hsg-spot.is-on { opacity: 1; }
.hsg-spot-chip {
  position: absolute; left: 50%; bottom: calc(100% + 8px); translate: -50% 0;
  padding: 4px 14px; border-radius: 999px; white-space: nowrap;
  font: 800 16px/1.3 var(--font-body, system-ui, sans-serif);
  background: var(--color-accent, #c67139); color: var(--color-neutral-100, #f9f4ed);
  box-shadow: 0 1px 2px rgba(32, 30, 29, 0.3);
}
`;

export function ensureStyles(id, css) {
  if (document.getElementById(id)) return;
  const style = document.createElement('style');
  style.id = id;
  style.textContent = css;
  document.head.appendChild(style);
}

/** "none" (device asks for reduced motion), "gentle" (calm sensory mode) or "full".
    The child's own choice on this device (Child > Settings) can only make it calmer. */
export function motionFor(sensoryMode) {
  try {
    if (window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches) return 'none';
  } catch {}
  let own = 'lesson';
  try { own = JSON.parse(localStorage.getItem('hs-child-prefs') || '{}').motion || 'lesson'; } catch {}
  if (own === 'still') return 'none';
  if (own === 'calm') return 'gentle';
  return sensoryMode === 'standard' ? 'full' : 'gentle';
}

const clamp = (v, lo, hi) => Math.min(hi, Math.max(lo, v));

export const EASE = {
  linear: (k) => k,
  inOut: (k) => (k < 0.5 ? 2 * k * k : 1 - ((-2 * k + 2) ** 2) / 2),
  out: (k) => 1 - (1 - k) ** 3,
  outBack: (k) => 1 + 2.2 * (k - 1) ** 3 + 1.2 * (k - 1) ** 2,
};

/** One pausable timeline. Everything that moves (guide, film camera, scene timers)
    runs on a clock, so "pause" freezes all of it at once and resumes without a jump. */
export function createClock() {
  let now = 0;
  let last = null;
  let raf = 0;
  let paused = false;
  let stopped = false;
  const tweens = new Set();
  const painters = new Set();

  const tick = (ts) => {
    raf = 0;
    if (stopped) return;
    if (last !== null && !paused) now += Math.min(80, ts - last);
    last = ts;
    for (const tw of [...tweens]) tw.step(now);
    let wanted = tweens.size > 0;
    for (const paint of painters) wanted = paint(now) || wanted;
    if (wanted && !paused) raf = requestAnimationFrame(tick);
    else last = null;
  };
  // While paused a kick still repaints once (time stands still), so a resize or a new
  // layout is drawn in the right place straight away.
  const kick = () => {
    if (!raf && !stopped) raf = requestAnimationFrame(tick);
  };

  /** A group of tweens that can be cancelled together without touching the others. */
  const scope = () => {
    const mine = new Set();
    const tween = (ms, update, ease = EASE.inOut) => new Promise((resolve) => {
      if (stopped) { resolve(false); return; }
      if (ms <= 0) { update(1); kick(); resolve(true); return; }
      const start = now;
      const tw = {
        step(t) {
          const k = clamp((t - start) / ms, 0, 1);
          update(ease(k));
          if (k >= 1) { tweens.delete(tw); mine.delete(tw); resolve(true); }
        },
        cancel() { tweens.delete(tw); mine.delete(tw); resolve(false); },
      };
      tweens.add(tw);
      mine.add(tw);
      kick();
    });
    return {
      tween,
      wait: (ms) => tween(ms, () => {}, EASE.linear),
      cancel: () => { for (const tw of [...mine]) tw.cancel(); },
    };
  };

  return {
    scope,
    kick,
    time: () => now,
    isPaused: () => paused,
    /** `paint(now)` runs every frame; return true to ask for another frame. */
    onFrame(paint) { painters.add(paint); kick(); return () => painters.delete(paint); },
    pause() { paused = true; },
    resume() { if (paused) { paused = false; last = null; kick(); } },
    stop() {
      stopped = true;
      if (raf) cancelAnimationFrame(raf);
      for (const tw of [...tweens]) tw.cancel();
      painters.clear();
    },
  };
}

const ARMS = ['arm_l', 'arm_r'];
const LEGS = ['leg_l', 'leg_r'];
const RAISE = { arm_l: 1, arm_r: -1 }; // which way each arm turns to go up (degrees, clockwise positive)

/** The guide as a puppet. Positions are fractions of its layer (the photo), so it stays
    in place when the page is resized. `x, y` is where its feet are. */
export function createPuppet(character, clock) {
  ensureStyles('hsg-styles', CSS);
  const rig = character && character.rig ? character.rig : null;
  const way = character && character.motion; // undefined on guides made before the choice existed
  const poseSet = way === 'poses' && character.poses && character.poses.idle ? character.poses : null;
  const parts = !poseSet && way !== 'still' && rig && rig.body_url && Array.isArray(rig.parts) ? rig.parts : [];
  const standing = poseSet ? poseSet.idle : rig;
  const aspect = standing && standing.width && standing.height ? standing.width / standing.height : 1;

  const node = el('div', { className: 'hsg-puppet', 'aria-hidden': 'true' });
  const shadow = el('div', { className: 'hsg-shadow' });
  const figure = el('div', { className: 'hsg-figure' });
  const limbs = {};
  const pictures = {}; // gesture name -> <img>, in "poses" mode
  let shownPose = '';
  if (poseSet) {
    const footX = poseSet.idle.foot_x ?? 0.5;
    const add = (name, pose, mirrored) => {
      if (!pose || !pose.url || pictures[name]) return;
      // Every gesture is drawn at the size of the standing picture, feet on the same spot.
      const wide = ((pose.scale || 1) * (pose.width / pose.height)) / aspect;
      const foot = mirrored ? 1 - (pose.foot_x ?? 0.5) : (pose.foot_x ?? 0.5);
      const img = el('img', { className: 'hsg-pose', src: pose.url, alt: '', draggable: 'false' });
      Object.assign(img.style, {
        width: `${wide * 100}%`,
        height: `${(pose.scale || 1) * 100}%`,
        left: `${(footX - foot * wide) * 100}%`,
        transform: mirrored ? 'scaleX(-1)' : '',
      });
      pictures[name] = img;
      figure.appendChild(img);
    };
    for (const name of ['idle', 'wave', 'point_left', 'point_right', 'think', 'cheer', 'talk']) add(name, poseSet[name], false);
    // One pointing picture is enough: the other side is its mirror image.
    add('point_left', poseSet.point_right, true);
    add('point_right', poseSet.point_left, true);
  } else if (parts.length) {
    for (const name of [...LEGS, ...ARMS]) {
      const part = parts.find((p) => p.name === name);
      if (!part) continue;
      const img = el('img', { src: part.url, alt: '', draggable: 'false' });
      img.style.transformOrigin = `${part.pivot[0] * 100}% ${part.pivot[1] * 100}%`;
      limbs[name] = { img, part };
      figure.appendChild(img);
    }
    figure.appendChild(el('img', { src: rig.body_url, alt: '', draggable: 'false' }));
  } else if (rig && rig.sprite_url) {
    figure.appendChild(el('img', { src: rig.sprite_url, alt: '', draggable: 'false' }));
  } else {
    figure.classList.add('hsg-figure--sticker');
    figure.appendChild(el('img', { src: character.avatar_url, alt: '', draggable: 'false' }));
  }
  node.append(shadow, figure);

  const s = {
    x: 0.14, y: 0.97, size: 0.34, opacity: 0,
    hop: 0, lean: 0, squash: 0, walk: 0, walkHop: 0, walkSwing: 0,
    arm_l: 0, arm_r: 0, leg_l: 0, leg_r: 0,
    idle: 0, talk: false, pose: 'idle',
  };
  let lively = false; // only "standard" sensory mode gets a bobbing head or a moving mouth
  let W = 0;
  let H = 0;
  let sizedResolve = null;
  const sized = new Promise((resolve) => { sizedResolve = resolve; });
  let tweens = clock.scope();
  let generation = 0;

  const heightPx = () => Math.max(64, s.size * H);

  const paint = (now) => {
    if (!W || !H) return false;
    const h = heightPx();
    const w = h * aspect;
    const stride = Math.sin(s.walk * Math.PI);
    const hopPx = (s.hop + Math.abs(stride) * s.walkHop) * h;
    const breathe = s.idle ? Math.sin(now / 900) * 0.012 * s.idle : 0;
    const talk = s.talk && lively && !poseSet ? Math.sin(now / 140) * 0.018 : 0;
    node.style.width = `${w}px`;
    node.style.height = `${h}px`;
    node.style.translate = `${s.x * W - w / 2}px ${s.y * H - h}px`;
    node.style.opacity = String(s.opacity);
    figure.style.transform =
      `translateY(${-hopPx}px) rotate(${s.lean}deg) scale(${1 + s.squash - breathe}, ${1 - s.squash + breathe + talk})`;
    shadow.style.transform = `scale(${1 - Math.min(0.45, (hopPx / h) * 2.5)})`;
    for (const name of LEGS) {
      if (limbs[name]) limbs[name].img.style.transform = `rotate(${s[name] + stride * s.walkSwing * (name === 'leg_l' ? 1 : -1)}deg)`;
    }
    for (const name of ARMS) {
      if (limbs[name]) limbs[name].img.style.transform = `rotate(${s[name] - stride * s.walkSwing * 0.5 * (name === 'arm_l' ? 1 : -1)}deg)`;
    }
    if (poseSet) {
      // While talking and not busy with another gesture the talking picture is shown; in
      // lively mode the mouth also opens and closes by switching with the standing one.
      let want = pictures[s.pose] ? s.pose : 'idle';
      if (s.talk && want === 'idle' && pictures.talk) want = !lively || Math.floor(now / 230) % 2 ? 'talk' : 'idle';
      if (want !== shownPose) {
        if (pictures[shownPose]) pictures[shownPose].classList.remove('is-shown');
        pictures[want].classList.add('is-shown');
        shownPose = want;
      }
    }
    return Boolean(s.idle || (s.talk && lively));
  };
  const setPose = (name) => { s.pose = pictures[name] ? name : 'idle'; clock.kick(); };
  const stopPainting = clock.onFrame(paint);

  const to = (target, ms, ease) => {
    const from = {};
    for (const key of Object.keys(target)) from[key] = s[key];
    return tweens.tween(ms, (k) => {
      for (const key of Object.keys(target)) s[key] = from[key] + (target[key] - from[key]) * k;
    }, ease);
  };

  /** Where to stand to point at a box [x, y, w, h]: beside it, on the roomier side,
      never on top of it when there is room. No box means the resting corner. */
  const spotFor = (bbox) => {
    const gh = s.size;
    const gw = W && H ? (heightPx() * aspect) / W : gh * aspect;
    const rest = { x: clamp(gw * 0.5 + 0.03, 0, 1), y: 0.975 };
    if (!Array.isArray(bbox) || bbox.length !== 4) return rest;
    const [bx, by, bw, bh] = bbox;
    const roomLeft = bx;
    const roomRight = 1 - (bx + bw);
    const onRight = roomRight >= gw * 0.9 ? (roomRight >= roomLeft || roomLeft < gw * 0.9) : roomRight > roomLeft && roomLeft < gw * 0.9;
    // A little to the side and mostly below, so it points up at the object and its
    // head does not hide the things next to it.
    const x = onRight ? bx + bw + gw * 0.38 : bx - gw * 0.38;
    return {
      x: clamp(x, gw * 0.5, 1 - gw * 0.5),
      y: clamp(by + bh + gh * 0.86, Math.min(gh + 0.01, 0.985), 0.985),
    };
  };

  /** The box the guide covers when standing at a spot (for framing a camera). */
  const boxAt = (spot) => {
    const gh = s.size;
    const gw = W && H ? (heightPx() * aspect) / W : gh * aspect;
    return [spot.x - gw / 2, spot.y - gh, gw, gh];
  };

  /** Which arm reaches toward a point, and how far it has to turn. */
  const aim = (tx, ty) => {
    const side = tx < s.x ? 'arm_l' : 'arm_r';
    const limb = limbs[side] || limbs[side === 'arm_l' ? 'arm_r' : 'arm_l'];
    if (!limb || !W || !H) return null;
    const h = heightPx();
    const w = h * aspect;
    const [px, py] = limb.part.pivot;
    const [qx, qy] = limb.part.tip;
    const ox = s.x * W - w / 2 + px * w;
    const oy = s.y * H - h + py * h;
    const rest = Math.atan2((qy - py) * h, (qx - px) * w);
    const want = Math.atan2(ty * H - oy, tx * W - ox);
    const turn = ((((want - rest) * 180) / Math.PI + 540) % 360) - 180;
    return { name: limb.part.name, angle: clamp(turn, -150, 150) };
  };

  const relaxed = { arm_l: 0, arm_r: 0, leg_l: 0, leg_r: 0, lean: 0, squash: 0, hop: 0 };

  const puppet = {
    node,
    state: s,
    hasArms: Boolean(limbs.arm_l || limbs.arm_r),
    way: poseSet ? 'poses' : parts.length ? 'rig' : 'still',
    spotFor,
    boxAt,
    /** How much may move: "full" lets the head bob or the mouth move while talking. */
    setMotion(motion) { lively = motion === 'full'; clock.kick(); },

    setLayer(width, height) {
      W = width;
      H = height;
      if (W && H && sizedResolve) { sizedResolve(); sizedResolve = null; }
      clock.kick();
    },
    whenSized: () => sized,

    /** Start a new sequence; whatever the guide was doing stops where it is. */
    begin() {
      generation += 1;
      tweens.cancel();
      s.walk = 0;
      s.walkHop = 0;
      s.walkSwing = 0;
      return generation;
    },
    isCurrent: (token) => token === generation,
    wait: (ms) => tweens.wait(ms),

    place(spot) {
      Object.assign(s, relaxed, { x: spot.x, y: spot.y, opacity: 1 });
      clock.kick();
    },

    async enter(spot, motion) {
      Object.assign(s, relaxed, { x: spot.x });
      setPose('idle');
      if (motion === 'none') { this.place(spot); return true; }
      if (motion === 'gentle') {
        Object.assign(s, { y: spot.y + 0.03, opacity: 0 });
        return to({ y: spot.y, opacity: 1 }, 800, EASE.out);
      }
      // Jump up into the picture from below it, arms up, and land with a small squash.
      Object.assign(s, { y: 1 + s.size + 0.1, opacity: 1, arm_l: 70, arm_r: -70 });
      if (!(await to({ y: spot.y }, 620, EASE.outBack))) return false;
      s.squash = 0.12;
      return to({ squash: 0, arm_l: 0, arm_r: 0 }, 320, EASE.out);
    },

    async moveTo(spot, motion) {
      const dx = (spot.x - s.x) * (W || 1);
      const dy = (spot.y - s.y) * (H || 1);
      const far = Math.hypot(dx, dy) / Math.max(1, heightPx());
      if (far < 0.08) return to({ x: spot.x, y: spot.y, lean: 0 }, motion === 'none' ? 0 : 160);
      setPose('idle');
      if (motion === 'none') { Object.assign(s, relaxed, { x: spot.x, y: spot.y }); clock.kick(); return true; }
      if (!(await to({ arm_l: 0, arm_r: 0, lean: 0 }, motion === 'full' ? 180 : 320))) return false;
      const full = motion === 'full';
      const ms = clamp(380 + far * 300, 520, 1500) * (full ? 1 : 1.5);
      const steps = Math.max(2, Math.round(ms / (full ? 250 : 420)));
      Object.assign(s, { walk: 0, walkHop: full ? 0.07 : 0, walkSwing: full ? 17 : 7 });
      const lean = full ? clamp(dx / Math.max(1, heightPx()), -1, 1) * 5 : 0;
      const moved = await Promise.all([
        to({ x: spot.x, y: spot.y }, ms, EASE.inOut),
        to({ walk: steps }, ms, EASE.linear),
        to({ lean }, ms * 0.3, EASE.out),
      ]);
      Object.assign(s, { walk: 0, walkHop: 0, walkSwing: 0 });
      if (!moved[0]) return false;
      return to({ lean: 0 }, 160, EASE.out);
    },

    /** Point at the middle of a box with the nearer arm (or lean toward it). */
    async pointAt(bbox, motion) {
      const tx = bbox[0] + bbox[2] / 2;
      const ty = bbox[1] + bbox[3] / 2;
      const ms = motion === 'none' ? 0 : motion === 'full' ? 460 : 850;
      if (poseSet) {
        setPose(tx < s.x ? 'point_left' : 'point_right');
        if (motion !== 'full') return to({ lean: 0 }, ms, EASE.out);
        return (await to({ squash: 0.05 }, 120, EASE.out)) && to({ squash: 0 }, 260, EASE.outBack);
      }
      const pose = aim(tx, ty);
      if (!pose) return to({ lean: tx < s.x ? -7 : 7 }, ms, EASE.out);
      const other = pose.name === 'arm_l' ? 'arm_r' : 'arm_l';
      return to({ [pose.name]: pose.angle, [other]: 0, lean: 0 }, ms, motion === 'full' ? EASE.outBack : EASE.inOut);
    },

    relax(motion) {
      setPose('idle');
      return to({ arm_l: 0, arm_r: 0, leg_l: 0, leg_r: 0, lean: 0 }, motion === 'none' ? 0 : motion === 'full' ? 260 : 500);
    },

    async wave(motion) {
      if (poseSet && pictures.wave) {
        setPose('wave');
        if (motion === 'full') {
          for (let i = 0; i < 2; i += 1) {
            if (!(await to({ lean: 4 }, 190, EASE.inOut))) return false;
            if (!(await to({ lean: -3 }, 190, EASE.inOut))) return false;
          }
          if (!(await to({ lean: 0 }, 160, EASE.inOut))) return false;
        } else if (!(await tweens.wait(motion === 'none' ? 900 : 1500))) return false;
        setPose('idle');
        return true;
      }
      if (motion === 'none') return true;
      const arm = limbs.arm_r ? 'arm_r' : limbs.arm_l ? 'arm_l' : null;
      if (!arm) {
        if (motion !== 'full') return true;
        return (await to({ hop: 0.08 }, 180, EASE.out)) && to({ hop: 0 }, 220, EASE.inOut);
      }
      const up = RAISE[arm];
      const beat = motion === 'full' ? 170 : 420;
      if (!(await to({ [arm]: up * 105 }, beat * 2, EASE.out))) return false;
      for (let i = 0; i < (motion === 'full' ? 2 : 1); i += 1) {
        if (!(await to({ [arm]: up * 135 }, beat, EASE.inOut))) return false;
        if (!(await to({ [arm]: up * 105 }, beat, EASE.inOut))) return false;
      }
      return to({ [arm]: 0 }, beat * 2, EASE.inOut);
    },

    async cheer(motion) {
      if (poseSet && pictures.cheer) {
        setPose('cheer');
        if (motion !== 'full') return true;
        for (let i = 0; i < 3; i += 1) {
          if (!(await to({ hop: 0.13 }, 170, EASE.out))) return false;
          if (!(await to({ hop: 0 }, 190, EASE.inOut))) return false;
        }
        return true;
      }
      if (motion === 'none') { Object.assign(s, { arm_l: 105, arm_r: -105 }); clock.kick(); return true; }
      if (!(await to({ arm_l: 110, arm_r: -110 }, motion === 'full' ? 300 : 900, EASE.out))) return false;
      if (motion !== 'full') return true;
      for (let i = 0; i < 3; i += 1) {
        if (!(await to({ hop: 0.13 }, 170, EASE.out))) return false;
        if (!(await to({ hop: 0 }, 190, EASE.inOut))) return false;
      }
      return true;
    },

    /** Not sure, or sending the child to a grown-up: hand on chin, or a small tilt. */
    think(motion) {
      if (poseSet && pictures.think) { setPose('think'); return to({ lean: 0 }, 0); }
      return to({ arm_l: 0, arm_r: 0, lean: -5 }, motion === 'none' ? 0 : motion === 'full' ? 300 : 600, EASE.out);
    },

    /** A slight living sway while standing still; only in "standard" sensory mode. */
    setIdle(on) { s.idle = on ? 1 : 0; clock.kick(); },
    setTalking(on) { s.talk = Boolean(on); clock.kick(); },

    destroy() {
      generation += 1;
      tweens.cancel();
      stopPainting();
      node.remove();
    },
  };
  return puppet;
}

/** The things a guide can point at on one photo: the objects these steps use, once each,
    in the order the steps need them. Only objects with a reviewed location are returned. */
export function sceneTargets(steps, scan, photoId) {
  const objects = new Map(((scan && scan.objects) || []).map((o) => [o.id, o]));
  const seen = new Set();
  const targets = [];
  for (const step of steps || []) {
    for (const id of (step && step.object_ids) || []) {
      const obj = objects.get(id);
      if (!obj || seen.has(id) || obj.photo_id !== photoId || !Array.isArray(obj.bbox)) continue;
      seen.add(id);
      targets.push({ bbox: obj.bbox, label: obj.label });
    }
  }
  return targets;
}

/** Keep the guide inside a photo stage that the page rebuilds on every render.

    `memory` is a plain object the page keeps for as long as it is mounted. The same
    puppet is moved into each new stage, so a re-render never restarts what the guide is
    doing; only a new `key` (a new step or phase) gives it something new to do.

    mode: "tour"  walk to each target in turn and point at it, with its name (once)
          "point" stand beside the first target and point at it
          "cheer" both arms up
    targets: [{ bbox: [x, y, w, h], label }] in the photo's own 0..1 coordinates. */
export function syncGuide(memory, stage, { character, key, targets = [], mode = 'point', motion = 'gentle' }) {
  ensureStyles('hsg-styles', CSS);
  const host = stage ? stage.querySelector('.hs-bbox-layer') : null;
  if (memory.observer) { memory.observer.disconnect(); memory.observer = null; }
  if (!host || !character) {
    if (memory.puppet) memory.puppet.node.remove();
    memory.key = null; // when the photo comes back the guide takes its place again
    return;
  }

  if (!memory.puppet || memory.characterId !== character.id) {
    if (memory.destroy) memory.destroy();
    const clock = createClock();
    memory.clock = clock;
    memory.puppet = createPuppet(character, clock);
    memory.characterId = character.id;
    memory.entered = false;
    memory.key = null;
    memory.spot = null;
    memory.destroy = () => {
      if (memory.observer) memory.observer.disconnect();
      memory.puppet.destroy();
      clock.stop();
      memory.puppet = null;
      memory.destroy = null;
    };
  }
  const puppet = memory.puppet;
  puppet.setMotion(motion);

  const spotEl = el('div', { className: 'hsg-spot' }, el('span', { className: 'hsg-spot-chip' }));
  const layer = el('div', { className: 'hsg-layer', 'aria-hidden': 'true' }, spotEl, puppet.node);
  host.appendChild(layer);
  const showSpot = (target) => {
    memory.spot = target;
    if (!spotEl.isConnected) return;
    spotEl.classList.toggle('is-on', Boolean(target));
    if (!target) return;
    const [x, y, w, h] = target.bbox;
    Object.assign(spotEl.style, { left: `${x * 100}%`, top: `${y * 100}%`, width: `${w * 100}%`, height: `${h * 100}%` });
    spotEl.firstChild.textContent = target.label || '';
    spotEl.firstChild.style.display = target.label ? '' : 'none';
  };
  memory.showSpot = showSpot;
  showSpot(memory.spot);

  const measure = () => puppet.setLayer(layer.clientWidth, layer.clientHeight);
  if (typeof ResizeObserver !== 'undefined') {
    memory.observer = new ResizeObserver(measure);
    memory.observer.observe(layer);
  }
  measure();

  if (memory.key === key) return;
  memory.key = key;
  const boxed = targets.filter((t) => Array.isArray(t.bbox) && t.bbox.length === 4);

  // `again` is for coming back to this step after something else borrowed the guide
  // (an answer in a talk): it takes its place again without repeating the whole tour.
  const run = async (again) => {
    const token = puppet.begin();
    const alive = () => puppet.isCurrent(token);
    const spot = (target) => { if (alive()) memory.showSpot(target); };
    await puppet.whenSized();
    if (!alive()) return;
    puppet.setIdle(false);
    spot(null);
    if (!memory.entered) {
      memory.entered = true;
      const start = puppet.spotFor(mode === 'point' && boxed[0] ? boxed[0].bbox : null);
      if (!(await puppet.enter(start, motion))) return;
      if (mode !== 'point' && !(await puppet.wave(motion))) return;
    }
    if (mode === 'cheer') {
      if (!(await puppet.moveTo(puppet.spotFor(null), motion))) return;
      await puppet.cheer(motion);
      return;
    }
    if (mode === 'tour' && motion !== 'none' && !again) {
      for (const target of boxed) {
        spot(null);
        if (!(await puppet.moveTo(puppet.spotFor(target.bbox), motion))) return;
        spot(target);
        if (!(await puppet.pointAt(target.bbox, motion))) return;
        if (!(await puppet.wait(motion === 'full' ? 2200 : 3000))) return;
      }
      spot(null);
      if (!(await puppet.relax(motion))) return;
      if (!(await puppet.moveTo(puppet.spotFor(null), motion))) return;
    } else if (mode === 'point' && boxed[0]) {
      if (!(await puppet.moveTo(puppet.spotFor(boxed[0].bbox), motion))) return;
      if (!(await puppet.pointAt(boxed[0].bbox, motion))) return;
    } else {
      if (!(await puppet.relax(motion))) return;
      if (!(await puppet.moveTo(puppet.spotFor(null), motion))) return;
    }
    if (alive()) puppet.setIdle(motion === 'full');
  };
  memory.resume = () => run(true);
  run(false);
}
