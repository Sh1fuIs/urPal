'use strict';
/* A pond with koi in it. Painted by the graphics chip where there is one (water.js); where there isn't, the same pond in plain strokes. */
{
  const UP = window.UP, { $, clamp, mix, el } = UP;
  const TURN = Math.PI * 2, rgb = hex => [1, 3, 5].map(at => parseInt(hex.slice(at, at + 2), 16) / 255);

  /** The plain pond: the same calls as UP.Water, but the words stay with the page. */
  class Flat {
    constructor(canvas) {
      this.pen = canvas.getContext('2d');
      Object.assign(this, { canvas, flat: true, finer: 1, time: 0, wide: 1, tall: 1, scale: 1, rings: [], fish: [], pads: [], petals: [], sun: { x: 0, y: 0, r: 100 }, look: [0, 0], shut: 0, up: 1, warm: 1, plum: 1, night: 0, seen: 0, loose: 0, drop: 0, from: rgb('#ff7a30'), to: rgb('#ff5478') });
    }
    resize(wide, tall) {
      this.scale = Math.min(window.devicePixelRatio || 1, 2);
      Object.assign(this, { wide, tall });
      this.canvas.width = Math.round(wide * this.scale);
      this.canvas.height = Math.round(tall * this.scale);
    }
    say() {}
    ring(x, y, far = 120, much = .6, long = 2.1) { if (this.rings.length < 60) this.rings.push({ x, y, far, much, long, age: 0 }); }
    tick(dt) {
      this.time += dt;
      for (let i = this.rings.length; i--;) if ((this.rings[i].age += dt) > this.rings[i].long) this.rings.splice(i, 1);
    }
    draw() {
      const { pen, wide, tall, sun, time, night, up } = this, said = colour => `rgb(${colour.map(v => Math.round(v * 255 * mix(1, .4, night))).join(',')})`;
      if (!pen) return;
      pen.setTransform(this.scale, 0, 0, this.scale, 0, 0);
      const bed = pen.createLinearGradient(0, 0, wide * .5, tall);
      bed.addColorStop(0, '#0a262b');
      bed.addColorStop(1, this.plum ? '#1e0f19' : '#0a1d22');
      pen.fillStyle = bed;
      pen.fillRect(0, 0, wide, tall);
      if (up) {
        const { x, y, r } = sun, skin = pen.createLinearGradient(x - r, y, x + r, y);
        skin.addColorStop(0, said(this.from));
        skin.addColorStop(1, said(this.to));
        pen.globalAlpha = up;
        pen.fillStyle = skin;
        pen.beginPath(); pen.arc(x, y, r, 0, TURN); pen.fill();
        pen.fillStyle = '#1d0f1c';  // low down the water breaks him up
        for (const [dx, dy, long, high] of [[.3, .64, .8, .02], [-.28, .76, 1.1, .028], [.34, .86, .9, .024]]) { pen.beginPath(); pen.ellipse(x + dx * r, y + dy * r, r * long / 2, r * high, 0, 0, TURN); pen.fill(); }
        pen.fillStyle = skin;
        for (const [dx, dy, long] of [[-.08, .97, .9], [.12, 1.07, .62], [-.03, 1.17, .34]]) { pen.beginPath(); pen.ellipse(x + dx * r, y + dy * r, r * long / 2, r * .02, 0, 0, TURN); pen.fill(); }
        pen.fillStyle = '#fff6ee';
        const high = mix(.175, .016, this.shut) * r;
        for (const side of [-1, 1]) { pen.beginPath(); (pen.roundRect || pen.rect).call(pen, x + (this.look[0] + side * .205 - .09) * r, y + this.look[1] * r - high, r * .18, high * 2, Math.min(high, r * .09)); pen.fill(); }
        pen.globalAlpha = 1;
      }
      for (const koi of this.fish) {
        pen.globalAlpha = 1 - .8 * (koi.deep || 0);
        const [body, red] = koi.coat;
        Object.assign(koi, { body, red, shade: 'rgba(3,12,14,.34)', fins: 'rgba(239,226,211,.42)', rim: 'rgba(110,38,24,.3)', shine: 'rgba(255,250,242,.34)' });
        UP.drawKoi(pen, koi);
      }
      pen.globalAlpha = 1;
      for (const { x, y, r, a } of this.pads) {
        const sway = a + Math.sin(time * .5 + a) * .05;
        pen.fillStyle = 'rgba(3,12,14,.3)';
        pen.beginPath(); pen.arc(x + r * .16, y + r * .24, r, 0, TURN); pen.fill();
        pen.fillStyle = '#234b3e';
        pen.beginPath(); pen.moveTo(x, y); pen.arc(x, y, r, sway + .17, sway + TURN - .17); pen.closePath(); pen.fill();
      }
      for (const { x, y, r, a, flat } of this.petals) { pen.fillStyle = '#d99a97'; pen.beginPath(); pen.ellipse(x, y, r * .9, r * .55 * flat, a, 0, TURN); pen.fill(); }
      for (const { x, y, far, much, long, age } of this.rings) {
        const part = age / long;
        pen.strokeStyle = `rgba(214,236,228,${.5 * much * (1 - part) ** 1.6})`;
        pen.lineWidth = 1.6;
        pen.beginPath(); pen.arc(x, y, 4 + far * (1 - (1 - part) ** 2), 0, TURN); pen.stroke();
      }
    }
  }

  /** set: fish [[x, y, turn, size, deep, under the words]], big(w, h), pads, petals, sun(w, h), quiet() (boxes the koi dive under), words (an element), look (what the water is like). Places go from 0 to 1. */
  UP.Lake = class {
    constructor(host, set) {
      Object.assign(this, { host, set, raining: 0, drops: 0, nightTo: set.look?.night || 0, call: null, lively: 1, quiet: [], paused: false });
      this.canvas = $('canvas', host);
      try { this.water = new UP.Water(this.canvas, { budget: set.budget }); this.water.onGone = () => this.plain(); } catch { this.plain(); }
      Object.assign(this.water, set.look);
      const made = set.fish.map((_, i) => ({ ...UP.newKoi()[i % 5], coat: UP.COATS[(i + (set.coat || 0)) % UP.COATS.length], seed: 3.3 + i * 7.7 + (set.coat || 0) }));
      this.fish = this.water.fish = made;
      this.measure();
      made.forEach((koi, i) => {
        const [x, y, turn, , deep = 0, low = deep > .3] = set.fish[i];
        UP.place(koi, x * this.wide, y * this.tall, turn);
        Object.assign(koi, { deep, rest: deep, under: !!low, until: 3 + i * 1.3, wake: 1 + i * .7, goal: [koi.x + Math.cos(turn) * 400, koi.y + Math.sin(turn) * 400], speed: 40 });
      });
      UP.onLook(look => { Object.assign(this.water, { from: rgb(look.from), to: rgb(look.to) }); if (UP.calm) this.water.draw(); });
      let later = 0;
      const again = () => { clearTimeout(later); later = setTimeout(() => this.measure(), 60); };
      window.addEventListener('resize', again);
      if ('ResizeObserver' in window) new ResizeObserver(() => { if (Math.abs(host.clientHeight - this.tall) > 1 || Math.abs(host.clientWidth - this.wide) > 1) this.measure(); }).observe(host);
      document.fonts?.ready.then(() => this.measure());
      if (!UP.calm) { UP.loop(host, dt => this.tick(dt)); this.feel(host.parentElement); }
    }
    plain() {  // no graphics chip, or it was taken away
      const fresh = el('canvas'), old = this.water;
      fresh.id = this.canvas.id;
      this.canvas.replaceWith(fresh);
      this.canvas = fresh;
      this.water = new Flat(fresh);
      if (old) for (const key of ['fish', 'pads', 'petals', 'sun', 'look', 'up', 'warm', 'plum', 'night', 'from', 'to']) this.water[key] = old[key];
      if (this.wide) this.water.resize(this.wide, this.tall);
      this.onPlain?.();
    }
    measure() {
      const { host, set, water } = this, wide = host.clientWidth || 1280, tall = host.clientHeight || 720, was = [this.wide, this.tall];
      Object.assign(this, { wide, tall });
      water.resize(wide, tall);
      const big = set.big(wide, tall), at = host.getBoundingClientRect();
      this.fish?.forEach((koi, i) => {
        koi.size = big * set.fish[i][3];
        if (was[0] && (was[0] !== wide || was[1] !== tall)) { const x = koi.x / was[0] * wide, y = koi.y / was[1] * tall; UP.place(koi, x, y, koi.turn); koi.goal = [x, y]; }
      });
      if (set.sun && !this.holds) water.sun = set.sun(wide, tall);
      this.home = set.sun?.(wide, tall);
      water.pads = (set.pads?.(wide, tall) || []).map(([x, y, r, a]) => ({ x: x * wide, y: y * tall, r, a }));
      water.petals = Array.from({ length: set.petals || 0 }, (_, i) => ({ x: (i * .381 + .07) % 1 * wide, y: (i * .618 + .13) % 1 * tall, r: clamp(wide * .0072, 7, 11) * (.8 + i * 7 % 5 * .09), a: i * 2.1, flat: .8 + .2 * Math.sin(i * 5) }));
      this.quiet = (set.quiet?.() || []).map(one => { const box = one.getBoundingClientRect(); return { x: box.left - at.left, y: box.top - at.top, x2: box.right - at.left, y2: box.bottom - at.top }; });
      if (set.words && !water.flat) {
        water.say([...set.words.querySelectorAll('[data-wet]')].map(one => {
          const box = one.getBoundingClientRect(), style = getComputedStyle(one), size = parseFloat(style.fontSize) || 60;
          return { text: one.textContent.trim(), x: box.left - at.left, y: box.top - at.top, wide: box.width, tall: box.height, size, font: `${style.fontWeight} ${size}px ${style.fontFamily}`, space: parseFloat(style.letterSpacing) || 0 };
        }));
      }
      if (UP.calm || UP.stopped) water.draw();
    }
    ring(...how) { this.water.ring(...how); }
    /** Rain for so many seconds. */
    rain(long) { this.raining = long; }
    /** They come here and swim round it: all of them, or the first few. */
    gather(x, y, round = 60, long = 4, few = 99, pace = 1.15) { this.call = { x, y, round, long, few, pace, age: 0 }; }
    /** Where to swim next: round Pal's face, never across his eyes. */
    round(koi) {
      const { sun, up } = this.water, x = koi.x - sun.x, y = koi.y - sun.y, far = Math.hypot(x, y) || 1, edge = sun.r + koi.long * koi.size * .2;
      if (!up || !this.home || far > edge * 1.3) return koi.goal;
      const [gx, gy] = koi.goal;
      if ((gx - koi.x) * x + (gy - koi.y) * y > 0) return koi.goal;  // on its way out already
      const side = Math.cos(koi.turn) * -y + Math.sin(koi.turn) * x > 0 ? 1 : -1, out = clamp((edge - far) / edge * 3, -.2, 1.4);
      return [koi.x + (-y * side + x * out) / far * 300, koi.y + (x * side + y * out) / far * 300];
    }
    wander(koi) {
      const { wide, tall, quiet } = this;
      for (let n = 0; n < 9; n++) {
        const x = wide * (.03 + Math.random() * .94), y = tall * (.05 + Math.random() * .9);
        koi.goal = [x, y];
        if (this.home && Math.hypot(x - this.home.x, y - this.home.y) < this.home.r * 1.2) continue;
        if (!quiet.some(box => x > box.x - 60 && x < box.x2 + 60 && y > box.y - 50 && y < box.y2 + 50)) break;
      }
      koi.until = 6 + Math.random() * 5;
    }
    tick(dt) {
      if (this.paused) return;
      const { water, call, fish } = this;
      this.each?.(dt);
      if (this.raining > 0) {
        this.raining -= dt;
        this.drops += dt * clamp(this.wide * this.tall / 42e3, 9, 30) * Math.min(1, this.raining * .7);
        for (; this.drops > 1; this.drops--) water.ring(Math.random() * this.wide, Math.random() * this.tall, 26 + Math.random() * 58, .34 + Math.random() * .3, 1.1 + Math.random() * .5);
      }
      water.night += (this.nightTo - water.night) * (1 - Math.exp(-dt * 2.2));
      const calling = call && call.age < call.long;
      if (calling) call.age += dt;
      fish.forEach((koi, i) => {
        const called = calling && i < call.few;
        const long = koi.long * koi.size, slow = mix(1, .45, water.night);
        koi.until -= dt;
        if (called) { const a = Math.atan2(koi.y - call.y, koi.x - call.x) + .55; koi.goal = [call.x + Math.cos(a) * call.round, call.y + Math.sin(a) * call.round]; koi.until = 0; }
        else if (koi.until < 0 || Math.hypot(koi.goal[0] - koi.x, koi.goal[1] - koi.y) < long * .6) this.wander(koi);
        UP.swimTo(koi, ...(called ? koi.goal : this.round(koi)), (called ? long * call.pace * (.86 + i * .05) : long * (.26 + i % 3 * .05) * this.lively) * slow, dt, called ? .95 : .36);
        UP.follow(koi);
        const under = this.quiet.some(box => koi.joints.some(([x, y], j) => !(j % 4) && x > box.x - 26 && x < box.x2 + 26 && y > box.y - 20 && y < box.y2 + 20));
        koi.deep += ((under ? .74 : mix(koi.rest, Math.max(koi.rest, .3), water.night)) - koi.deep) * (1 - Math.exp(-dt * (under ? 3.4 : 1.4)));
        if ((koi.wake -= dt) < 0) { koi.wake = 2.6 + Math.random() * 3.4; if (koi.deep < .3) water.ring(...koi.joints[0], long * .36, .26, 1.9); }
      });
      for (const petal of water.petals) {
        petal.x += (7 + Math.sin(petal.a * 3) * 3) * dt;
        petal.y += Math.sin(water.time * .3 + petal.a) * 3 * dt;
        petal.a += dt * .07;
        if (petal.x > this.wide + 20) petal.x = -20;
      }
      water.tick(dt);
      this.steady(dt);
      water.draw();
    }
    /** Time goes by without a picture: for people who want it still. */
    settle(secs) {
      this.settled = true;
      if (this.home) this.gather(this.home.x, this.home.y, this.home.r * 1.26, 99, 4, .6);
      this.water.draw = () => {};
      for (let n = secs * 30; n-- > 0;) this.tick(1 / 30);
      delete this.water.draw;
    }
    /** Too slow here? Then a little coarser, as long as that helps. */
    steady() {
      const now = performance.now(), took = now - (this.before || now);
      this.before = now;
      if (this.holds || this.settled || this.water.flat || took > 250 || !took) return;
      this.took = (this.took || 0) + took;
      if ((this.count = (this.count || 0) + 1) < 45) return;
      const mean = this.took / this.count;
      Object.assign(this, { took: 0, count: 0 });
      if (this.slow && mean > this.slow * .88) { this.water.finer /= .72; this.settled = true; }
      else if (mean < 22 || this.water.finer < .45) { this.settled = mean < 22 ? (this.good = (this.good || 0) + 1) > 3 : true; this.slow = 0; return; }
      else { this.slow = mean; this.water.finer *= .72; }
      this.water.resize(this.wide, this.tall);
    }
    /** Your pointer on the water. */
    feel(area) {
      let last = [0, 0];
      const at = event => { const box = this.canvas.getBoundingClientRect(); return [event.clientX - box.left, event.clientY - box.top]; };
      area.addEventListener('pointermove', event => {
        const [x, y] = at(event);
        this.hand = { x, y, when: this.water.time };
        if (event.pointerType !== 'mouse' || Math.hypot(x - last[0], y - last[1]) < 64) return;
        last = [x, y];
        this.ring(x, y, 62, .26, 1.5);
      }, { passive: true });
      area.addEventListener('pointerdown', event => {
        if (event.target.closest('button, a')) return;
        const [x, y] = at(event);
        this.hand = { x, y, when: this.water.time };
        this.ring(x, y, 190, .62, 2.2);
        if (!this.onPress?.(x, y)) this.gather(x, y, 50, 3);
      });
    }
  };

  /** Runs once, when the element is about to come into view, or earlier when there's nothing else to do. */
  UP.near = (element, run) => {
    let done = false;
    const once = () => { if (!done) { done = true; watch?.disconnect(); run(); } };
    const watch = UP.watch?.(entries => { if (entries.some(entry => entry.isIntersecting)) once(); }, { rootMargin: '700px 0px' });
    if (!watch) return void once();
    watch.observe(element);
    window.addEventListener('load', () => setTimeout(() => 'requestIdleCallback' in window ? window.requestIdleCallback(once, { timeout: 4000 }) : once(), 5000));
  };
}
