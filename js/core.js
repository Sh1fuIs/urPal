'use strict';
/* The page's own clock. Everything that moves runs on it, only while it's on screen, and the island's Stop holds all of it. */
window.UP = {};
{
  const UP = window.UP;
  UP.$ = (what, where = document) => where.querySelector(what);
  UP.$$ = (what, where = document) => [...where.querySelectorAll(what)];
  UP.clamp = (value, low = 0, high = 1) => Math.max(low, Math.min(high, value));
  UP.mix = (a, b, t) => a + (b - a) * t;
  UP.calm = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  UP.stopped = false;

  /** Makes an element: el('p', 'note', 'Words') */
  UP.el = (tag, name, text) => {
    const made = document.createElement(tag);
    if (name) made.className = name;
    if (text !== undefined) made.textContent = text;
    return made;
  };
  UP.minutes = seconds => `${Math.floor(seconds / 60)}:${String(Math.floor(seconds % 60)).padStart(2, '0')}`;

  /** Watches what comes into view. The page is named as the place to watch from, so the margins also count when it sits in a frame. */
  UP.watch = 'IntersectionObserver' in window ? (run, how = {}) => {
    try { return new IntersectionObserver(run, { root: document, ...how }); } catch { return new IntersectionObserver(run, how); }
  } : null;

  /* ---- loops ---- */
  const loops = new Map();   // element -> its loops, and whether it's on screen
  let last = 0;
  const seen = UP.watch ? UP.watch(entries => {
    for (const entry of entries) loops.get(entry.target).on = entry.isIntersecting;
  }, { rootMargin: '80px' }) : null;
  /** Calls run(seconds since the last picture) while the element is on screen. */
  UP.loop = (element, run) => {
    if (!loops.has(element)) { loops.set(element, { on: !seen, runs: [] }); if (seen) seen.observe(element); }
    loops.get(element).runs.push(run);
  };
  const turn = now => {
    window.requestAnimationFrame(turn);
    const dt = Math.min(.05, (now - (last || now)) / 1000);
    last = now;
    if (UP.stopped || !dt) return;
    for (const { on, runs } of loops.values()) if (on) runs.forEach(run => run(dt));
  };
  window.requestAnimationFrame(turn);

  /* ---- a little play: waits and moves on that clock; begun again, whatever was still waiting is dropped ---- */
  UP.Play = class {
    constructor(element) {
      this.jobs = [];
      this.time = 0;
      UP.loop(element, dt => this.tick(dt));
    }
    tick(dt) {
      this.time += dt;
      for (const job of [...this.jobs]) {
        job.past += dt;
        const part = UP.clamp(job.past / job.long);
        if (job.each) job.each(part);
        if (part >= 1) { this.jobs = this.jobs.filter(one => one !== job); job.done(); }
      }
    }
    over(long, each) { return new Promise(done => this.jobs.push({ past: 0, long: Math.max(.001, long), each, done })); }
    wait(long) { return this.over(long); }
    drop() { this.jobs = []; }
  };
  UP.ease = {
    out: part => 1 - (1 - part) ** 3,
    both: part => part < .5 ? 2 * part * part : 1 - (2 - 2 * part) ** 2 / 2,
  };

  /* ---- the four looks of the app (looks.ts) ---- */
  UP.LOOKS = [
    { id: 'sunset', name: 'Sunset', from: '#ff7a30', to: '#ff5478', second: '#ff5478' },
    { id: 'citrus', name: 'Citrus pop', from: '#ff8c00', to: '#ff8c00', second: '#2a1200' },
    { id: 'tangerine', name: 'Tangerine dusk', from: '#ff8c00', to: '#ff5e62', second: '#ff5e62' },
    { id: 'peach', name: 'Peach pop', from: '#ff9628', to: '#ff708c', second: '#ff708c' },
  ];
  UP.look = UP.LOOKS[0];
  const wanting = [];
  UP.onLook = run => { wanting.push(run); run(UP.look); };
  UP.setLook = id => {
    UP.look = UP.LOOKS.find(one => one.id === id) || UP.look;
    const root = document.documentElement.style;
    root.setProperty('--on', UP.look.from);
    root.setProperty('--on2', UP.look.to);
    wanting.forEach(run => run(UP.look));
  };

  /** Runs once, as the element comes into view. */
  UP.arrives = (element, run, part = .35) => {
    if (!UP.watch) return void run();
    const watch = UP.watch(entries => {
      if (!entries.some(entry => entry.isIntersecting)) return;
      watch.disconnect();
      run();
    }, { threshold: part });
    watch.observe(element);
  };
}
