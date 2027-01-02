'use strict';
/* The koi of urPal 0.8.0, taken over from the app's own drawing code (koi-pond.ts and fish.ts), and the dark island it swims in. */
{
  const UP = window.UP, { clamp, mix, el } = UP;
  const TURN = Math.PI * 2, JOINTS = 12;
  const THICK = [.42, .78, .97, 1, .98, .9, .78, .64, .5, .37, .26, .18];  // from nose to tail
  const chance = i => { const v = Math.sin(i * 127.1) * 43758.5453; return v - Math.floor(v); };

  UP.newKoi = () => [80, 68, 72, 58, 62].map((long, i) => ({
    long, size: 1, x: 245, y: 230, turn: 0, speed: 20, beat: i * 3, painted: 1, body: '#fff', red: '#f00',
    joints: Array.from({ length: JOINTS }, (_, j) => [245 - j, 230]),
    spots: Array.from({ length: 4 }, (_, j) => [.12 + j * .22 + chance(i * 9 + j) * .1, (chance(i * 5 + j) - .5) * .9, .35 + chance(i * 3 + j) * .55]),
  }));
  UP.place = (koi, x, y, turn) => {
    Object.assign(koi, { x, y, turn });
    koi.joints = koi.joints.map((_, j) => [x - Math.cos(turn) * j * koi.long * koi.size / JOINTS, y - Math.sin(turn) * j * koi.long * koi.size / JOINTS]);
  };
  UP.follow = koi => {
    const gap = koi.long * koi.size / JOINTS;
    koi.joints[0] = [koi.x, koi.y];
    for (let j = 1; j < JOINTS; j++) {
      const [ax, ay] = koi.joints[j - 1], [bx, by] = koi.joints[j], away = Math.hypot(bx - ax, by - ay) || 1;
      koi.joints[j] = [ax + (bx - ax) / away * gap, ay + (by - ay) / away * gap];
    }
  };
  UP.swimTo = (koi, x, y, speed, dt, agile) => {
    const wanted = Math.atan2(y - koi.y, x - koi.x) - koi.turn, turn = Math.atan2(Math.sin(wanted), Math.cos(wanted));
    koi.speed += (Math.min(speed, Math.hypot(x - koi.x, y - koi.y) * 2.2 + 10) - koi.speed) * Math.min(1, dt * 2.6);
    koi.turn += clamp(turn, -1, 1) * dt * (1.5 + koi.speed * .035) * agile;
    koi.beat += dt * (3 + koi.speed * .13);
    const sway = koi.turn + Math.sin(koi.beat) * .16;
    koi.x += Math.cos(sway) * koi.speed * dt;
    koi.y += Math.sin(sway) * koi.speed * dt;
  };
  UP.drawKoi = (pen, koi) => {
    const long = koi.long * koi.size, { edge } = koi, round = edge ? 1.15 : 1;
    const at = (j, side) => {
      const a = koi.joints[Math.max(0, j - 1)], b = koi.joints[Math.min(JOINTS - 1, j + 1)], away = Math.hypot(a[0] - b[0], a[1] - b[1]) || 1;
      const out = THICK[j] * long * .098 * round * side + Math.sin(koi.beat - j * .55) * j * j * .022 * (long / 80);
      return [koi.joints[j][0] - (a[1] - b[1]) / away * out, koi.joints[j][1] + (a[0] - b[0]) / away * out];
    };
    const body = () => {
      const edge = [...Array.from({ length: JOINTS }, (_, j) => at(j, 1)), ...Array.from({ length: JOINTS }, (_, j) => at(JOINTS - 1 - j, -1))];
      const nose = [koi.joints[0][0] + Math.cos(koi.turn) * long * .05, koi.joints[0][1] + Math.sin(koi.turn) * long * .05];
      pen.beginPath();
      pen.moveTo(...nose);
      for (let j = 0; j < edge.length - 1; j++) pen.quadraticCurveTo(...edge[j], (edge[j][0] + edge[j + 1][0]) / 2, (edge[j][1] + edge[j + 1][1]) / 2);
      pen.quadraticCurveTo(...edge[edge.length - 1], ...nose);
      pen.closePath();
    };
    const tail = () => {
      const end = at(11, 0), before = at(9, 0), reach = long * .27 * round;
      const a = Math.atan2(end[1] - before[1], end[0] - before[0]) + Math.sin(koi.beat - 6.4) * .35;
      const from = (turn, far) => [end[0] + Math.cos(turn) * reach * far, end[1] + Math.sin(turn) * reach * far];
      pen.beginPath();
      pen.moveTo(...at(10, 0));
      for (const side of [-1, 1]) {
        pen.quadraticCurveTo(...from(a + side * .75, .5), ...from(a + side * .42, 1));
        pen.quadraticCurveTo(...from(a, .62), ...from(a, .5));
      }
      pen.closePath();
      pen.fill();
      if (edge) pen.stroke();
    };
    const fins = () => {
      for (const [j, big] of [[3, .17], [7, .09]]) for (const side of [-1, 1]) {
        const root = at(j, side * .85), a = koi.turn + Math.PI - side * (.9 + .25 * Math.sin(koi.beat * .7 + j)), reach = long * big * round;
        const from = (turn, far) => [root[0] + Math.cos(turn) * reach * far, root[1] + Math.sin(turn) * reach * far];
        pen.beginPath();
        pen.moveTo(...root);
        pen.quadraticCurveTo(...from(a - side * .55, .9), ...from(a, 1));
        pen.quadraticCurveTo(...from(a + side * .6, .7), ...at(j + 1, side * .8));
        pen.fill();
        if (edge) pen.stroke();
      }
    };
    if (edge) {
      pen.strokeStyle = edge;
      pen.lineWidth = 1.1 * koi.size;
    } else if (koi.shade) {
      pen.save();  // its shadow on the ground
      pen.translate(7 * koi.size, 13 * koi.size);
      pen.fillStyle = koi.shade;
      body();
      pen.fill();
      tail();
      pen.restore();
    }
    pen.fillStyle = koi.fins || 'rgba(255,246,232,.62)';
    fins();
    tail();
    body();
    if (edge) {
      pen.lineWidth = 2.5 * koi.size;
      pen.stroke();
    }
    pen.fillStyle = koi.body;
    pen.fill();
    pen.save();  // its spots, and the light and shade along it
    pen.clip();
    pen.fillStyle = koi.red;
    for (const [along, side, big] of koi.spots) {
      const [x, y] = at(Math.round(along * 11), side * .7);
      pen.beginPath();
      pen.ellipse(x, y, long * .144 * big, long * .102 * big, koi.turn + side, 0, TURN);
      pen.fill();
    }
    if (!edge) {
      pen.strokeStyle = koi.rim || 'rgba(170,50,25,.28)';
      pen.lineWidth = 2.6 * koi.size;
      body();
      pen.stroke();
      pen.strokeStyle = koi.shine || 'rgba(255,255,255,.55)';
      pen.lineWidth = 1.3 * koi.size;
      pen.beginPath();
      pen.moveTo(...at(2, -.25));
      for (let j = 3; j < 9; j++) pen.lineTo(...at(j, -.25));
      pen.stroke();
    }
    pen.restore();
    for (const side of [-1, 1]) {
      pen.fillStyle = '#3d120e';
      pen.beginPath();
      pen.arc(...at(1, side * .72), long * .013 + .35 * koi.size, 0, TURN);
      pen.fill();
    }
  };

  /* ---------- the small dark island (fish.ts, fish-view.tsx) ---------- */
  const SIZE = { width: 104, height: 34 }, OPEN = { width: 360, height: 42 }, BESIDE = 70, RING_S = 1;
  const SPOTS = [[.16, .1, .95], [.42, -.45, .8], [.62, .35, .6], [.84, -.1, .55]];
  const toned = (colour, to, part) => `rgb(${[1, 3, 5].map(at => Math.round(mix(parseInt(colour.slice(at, at + 2), 16), to, part))).join(',')})`;
  const MIC = '<svg viewBox="0 0 24 24" aria-hidden="true" class="isle-mic"><rect x="9" y="2" width="6" height="13" rx="3"/><path d="M19 10v1a7 7 0 0 1-14 0v-1M12 18v4"/></svg>';
  const TICK = '<svg viewBox="0 0 24 24" aria-hidden="true" class="isle-tick"><path d="M4 12.5l5.5 5.5L20 6.5"/></svg>';

  /** The island. `scale` is how big one of its pixels is; everything about it grows along (CSS: --u). */
  UP.Isle = class {
    constructor(box) {
      this.box = box;
      this.canvas = el('canvas');
      this.canvas.setAttribute('aria-hidden', 'true');
      this.line = el('div', 'isle-line');
      box.append(this.canvas, this.line);
      box.insertAdjacentHTML('beforeend', MIC);
      this.pen = this.canvas.getContext('2d');
      this.koi = UP.newKoi().slice(0, 2).map(koi => Object.assign(koi, { long: 56, size: .5, body: '#fff', spots: SPOTS }));
      this.ways = [0, Math.PI].map(at => ({ at, dart: 0, x: 0, y: 0, ring: RING_S }));
      Object.assign(this, { count: 1, beside: false, tall: false, slow: false, wide: SIZE.width, middle: SIZE.height / 2, level: 0, loud: 0 });
      this.koi.forEach((koi, i) => { const [x, y] = this.spot(i); UP.place(koi, x, y, Math.PI / 2 + this.ways[i].at); });
      UP.onLook(look => {
        [look.from, look.second].forEach((colour, i) => Object.assign(this.koi[i], { red: colour, edge: toned(colour, 0, .2), fins: toned(colour, 255, .78) }));
        this.draw();
      });
      if (!UP.calm) UP.loop(box, dt => this.tick(dt));
      this.close();
    }
    spot(i) {
      const at = this.ways[i].at;
      return [this.wide / 2 + (this.wide / 2 - 20) * Math.cos(at), this.middle + 7.5 * Math.sin(at)];
    }
    /** Something is done, by the first or the second of them: it darts off and leaves a ring. */
    did(who = 0) {
      const way = this.ways[who], [x, y] = this.koi[who].joints[0];
      Object.assign(way, { dart: 1, ring: 0, x, y });
    }
    /** How loud somebody speaks, 0 to 1: it swims faster. */
    hears(level) { this.level = level; }
    agents(count) {
      if (count > 1 && this.count < 2) this.koi[1].size = .1;  // it comes up out of the deep
      this.count = count;
      if (UP.calm) this.still();
    }
    /** Only the koi; with the mic beside it while it listens. */
    close(mic = false) {
      this.box.dataset.open = '';
      this.box.dataset.mic = mic ? 'on' : '';
      this.line.replaceChildren();
      Object.assign(this, { beside: mic, tall: false });
      this.box.style.width = `calc(${SIZE.width} * var(--u))`;
      if (UP.calm) this.still();
    }
    /** With words beside it. more: what stands behind them, like a button. */
    open(text, { small = '', tick = false, more = [] } = {}) {
      const step = el('span', 'isle-step', text);
      if (tick) step.insertAdjacentHTML('beforeend', TICK);
      this.fill([step, ...(small ? [el('small', '', small)] : []), ...more]);
    }
    /** What somebody says, one word after the other. */
    words(all) {
      const now = this.line.querySelector('.isle-heard');
      if (!now) {
        const heard = el('span', 'isle-heard');
        all.forEach(word => heard.append(el('span', '', word + ' ')));
        return this.fill([heard]);
      }
      all.slice(now.childElementCount).forEach(word => now.append(el('span', '', word + ' ')));
      this.fit();
    }
    fill(parts) {
      this.line.replaceChildren(...parts);
      this.box.dataset.open = 'on';
      this.box.dataset.mic = '';
      Object.assign(this, { beside: true, tall: true });
      this.fit();
      if (UP.calm) this.still();
    }
    fit() {
      this.box.style.width = `${Math.ceil(this.line.offsetWidth) + 2}px`;
      const heard = this.line.querySelector('.isle-heard');
      if (!heard) return;
      heard.scrollLeft = heard.scrollWidth;
      heard.dataset.long = heard.scrollWidth > heard.clientWidth + 2 ? 'on' : '';
    }
    still() {
      this.wide = this.beside ? BESIDE : SIZE.width;
      this.middle = (this.tall ? OPEN : SIZE).height / 2;
      this.koi.forEach((koi, i) => {
        const way = i ? -1 : 1;
        koi.size = .5;
        UP.place(koi, this.wide / 2 + way * koi.long * koi.size / 2, this.middle - (this.count > 1 ? way * 7.5 : 0), i * Math.PI);
      });
      this.draw();
    }
    tick(dt) {
      const ease = 1 - Math.exp(-dt * 7);
      this.wide += ((this.beside ? BESIDE : SIZE.width) - this.wide) * ease;
      this.middle += ((this.tall ? OPEN : SIZE).height / 2 - this.middle) * ease;
      this.loud += (this.level - this.loud) * (1 - Math.exp(-dt * (this.level > this.loud ? 17 : 3.6)));
      this.ways.forEach((way, i) => {
        const koi = this.koi[i];
        way.dart = Math.max(0, way.dart - dt * 1.5);
        way.ring += dt;
        const fast = (this.slow ? .4 : .85) + way.dart * 3.2 + this.loud * 1.6;
        way.at += dt * fast;
        koi.beat += dt * (4 + fast * 4.5);
        koi.size += (.5 - koi.size) * ease;
        const [x, y] = this.spot(i);
        if (Math.hypot(x - koi.x, y - koi.y) > .01) koi.turn = Math.atan2(y - koi.y, x - koi.x);
        Object.assign(koi, { x, y });
        UP.follow(koi);
      });
      this.box.style.setProperty('--loud', this.loud.toFixed(2));
      this.draw();
    }
    draw() {
      const { pen, canvas } = this;
      if (!pen) return;
      const big = (canvas.clientWidth || SIZE.width) / SIZE.width, sharp = clamp((window.devicePixelRatio || 1) * big, 2, 6);
      const wide = Math.round(SIZE.width * sharp), tall = Math.round(OPEN.height * sharp);
      if (canvas.width !== wide || canvas.height !== tall) { canvas.width = wide; canvas.height = tall; }
      pen.setTransform(sharp, 0, 0, sharp, 0, 0);
      pen.clearRect(0, 0, SIZE.width, OPEN.height);
      for (const [i, { x, y, ring }] of this.ways.slice(0, this.count).entries()) {
        if (ring < RING_S) {
          const part = ring / RING_S;
          pen.beginPath();
          pen.ellipse(x, y, 3 + part * 17, 2 + part * 11, 0, 0, TURN);
          pen.lineWidth = 1;
          pen.strokeStyle = `rgba(255,255,255,${.42 * (1 - part) ** 1.6})`;
          pen.stroke();
        }
        UP.drawKoi(pen, this.koi[i]);
      }
    }
  };
}
