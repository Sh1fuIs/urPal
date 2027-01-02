'use strict';
/* urPal's cursor, taken over from the app (Shifter.cs, Tag.cs, Buddy.cs): an arrow that goes and clicks, a thin line that types,
   a tile that tumbles while it thinks, a tick when it's done. And the small dark tag that goes along with it. */
{
  const UP = window.UP, { clamp, el } = UP;
  const POINTS = 72, TURNS = .2, REST = 1, TUMBLE = .62, RING = .5, DIP = .28, BIG = 1.12, BEFORE = 20, AFTER = 33, GLIDE = .06;
  const SHADOW = [5, 4.2, 3.4, 2.6, 1.8, 1, .2], DONE = '#1fa79b';
  const spread = (...corners) => {
    const count = corners.length / 2, sides = [];
    let whole = 0;
    for (let i = 0; i < count; i++) {
      const j = (i + 1) % count;
      whole += sides[i] = Math.hypot(corners[j * 2] - corners[i * 2], corners[j * 2 + 1] - corners[i * 2 + 1]);
    }
    return Array.from({ length: POINTS }, (_, n) => {
      let at = whole * n / POINTS, side = 0;
      while (at > sides[side] && side < count - 1) at -= sides[side++];
      const end = (side + 1) % count, part = at / sides[side];
      return [corners[side * 2] + (corners[end * 2] - corners[side * 2]) * part, corners[side * 2 + 1] + (corners[end * 2 + 1] - corners[side * 2 + 1]) * part];
    });
  };
  const SHAPES = {
    arrow: spread(1.4, 1.4, 7.9, 19, 10.2, 10.2, 19, 7.9),
    line: spread(-.5, -9, .5, -9, .5, 9, -.5, 9),
    tile: spread(4.6, 4.6, 15.4, 4.6, 15.4, 15.4, 4.6, 15.4),
    tick: spread(2.6, 10.2, 4, 8.8, 8.4, 13.2, 17.4, 3.4, 18.9, 4.7, 8.5, 16.2),
  };
  const paired = (now, goal) => {  // every point goes the shortest way
    let best = 0, least = Infinity;
    for (let turn = 0; turn < POINTS; turn++) {
      let far = 0;
      for (let n = 0; n < POINTS; n += 3) { const other = goal[(n + turn) % POINTS]; far += (now[n][0] - other[0]) ** 2 + (now[n][1] - other[1]) ** 2; }
      if (far < least) { least = far; best = turn; }
    }
    return now.map((_, n) => goal[(n + best) % POINTS]);
  };
  const eased = UP.ease.both;

  /** One shape on a canvas of its own, turning into the next one. */
  UP.Shape = class {
    constructor(scale = 1) {
      this.canvas = el('canvas', 'shape');
      this.canvas.setAttribute('aria-hidden', 'true');
      this.pen = this.canvas.getContext('2d');
      this.scale = scale;
      Object.assign(this, { act: 'arrow', shown: 'arrow', points: SHAPES.arrow, from: SHAPES.arrow, to: SHAPES.arrow, turned: 1, age: 0, tapped: 9, drawn: '', colour: null });
      const size = Math.ceil((BEFORE + AFTER) * scale);
      this.canvas.style.width = this.canvas.style.height = `${size}px`;
      const sharp = clamp(window.devicePixelRatio || 1, 2, 3);
      this.canvas.width = this.canvas.height = Math.ceil(size * sharp);
      this.k = this.canvas.width / size * scale;
      UP.onLook(() => { this.drawn = ''; this.next(0); });
    }
    /** arrow, line, tile or tick */
    be(what) { this.act = what; }
    tap() { this.tapped = 0; }
    next(dt) {
      if (this.act !== this.shown) Object.assign(this, { from: this.points, to: paired(this.points, SHAPES[this.act]), shown: this.act, turned: 0, age: 0 });
      this.age += dt;
      this.tapped += dt;
      this.turned = Math.min(1, this.turned + dt / TURNS);
      const part = eased(this.turned), rounds = this.age / TUMBLE;
      const turn = this.act === 'tile' ? (Math.floor(rounds) % 4 + eased(clamp((rounds % 1) * 1.5))) * Math.PI / 2 * part : 0;
      const pressed = this.tapped / DIP, dip = pressed < 1 ? Math.sin(pressed * Math.PI) : 0, ring = Math.min(1, this.tapped / RING);
      const colour = this.act === 'tick' ? DONE : this.colour || UP.look.from;
      const look = [this.act, this.turned.toFixed(3), turn.toFixed(3), dip.toFixed(3), ring.toFixed(3), colour].join();
      if (look === this.drawn) return;
      this.drawn = look;
      const cos = Math.cos(turn), sin = Math.sin(turn);
      this.points = this.from.map(([fx, fy], n) => {
        const x = fx + (this.to[n][0] - fx) * part - 10, y = fy + (this.to[n][1] - fy) * part - 10;
        return [10 + x * cos - y * sin, 10 + x * sin + y * cos];
      });
      this.draw(dip, ring, colour);
    }
    draw(dip, ring, colour) {
      const { pen, k: scale } = this;
      if (!pen) return;
      const k = scale * BIG * (1 - dip * .16), tip = BEFORE * scale;
      const path = down => {
        pen.beginPath();
        this.points.forEach(([x, y], n) => pen[n ? 'lineTo' : 'moveTo'](tip + x * k, tip + y * k + down));
        pen.closePath();
      };
      const edge = (colour, width) => { pen.strokeStyle = colour; pen.lineWidth = width; pen.stroke(); };
      pen.lineJoin = 'round';
      pen.clearRect(0, 0, this.canvas.width, this.canvas.height);
      path(2 * scale);
      SHADOW.forEach(far => edge('rgba(0,0,0,.05)', 6.4 * k + far * 2 * scale));
      if (ring < 1) {
        pen.beginPath();
        pen.arc(tip, tip, (2 + 15 * (1 - (1 - ring) ** 3)) * scale, 0, Math.PI * 2);
        pen.globalAlpha = 1 - ring;
        edge(colour, 2.2 * (1 - ring * .6) * scale);
        pen.globalAlpha = 1;
      }
      path(0);
      edge('#fff', 6.4 * k);
      edge(colour, 3 * k);
      pen.fillStyle = colour;
      pen.fill();
    }
  };

  /** The cursor on a stage: it glides with the app's own spring, and its words slide along. */
  UP.Cursor = class {
    constructor(stage, { colour = null, scale = 1 } = {}) {
      this.box = el('div', 'cur');
      this.shape = new UP.Shape(scale);
      this.shape.colour = colour;
      this.scale = scale;
      this.stage = stage;
      this.tag = el('div', 'tag');
      this.box.append(this.shape.canvas, this.tag);
      this.box.hidden = true;
      stage.append(this.box);
      Object.assign(this, { x: 0, y: 0, vx: 0, vy: 0, goal: [0, 0], calls: [], wide: 0, room: 9999 });
    }
    at(x, y) { Object.assign(this, { x, y, vx: 0, vy: 0, goal: [x, y] }); this.move(); }
    show(on) { this.box.hidden = !on; }
    /** Goes there; resolves as it arrives. slow: how many seconds its way takes, more or less. */
    go(x, y, slow = .42) {
      this.goal = [x, y];
      this.slow = slow;
      return new Promise(done => this.calls.push(done));
    }
    move() {
      this.box.style.transform = `translate3d(${this.x.toFixed(2)}px,${this.y.toFixed(2)}px,0)`;
      const over = this.tag.dataset.on ? Math.max(0, this.x + 20 + this.wide + 26 - this.room) : 0;  // near the edge the tag gives way
      this.tag.style.transform = over ? `translateX(${-over.toFixed(1)}px)` : '';
    }
    tick(dt) {
      const omega = 2 / ((this.slow || .42) * .42 + GLIDE);
      const spring = (at, speed, to) => {  // critically damped, as in Buddy.cs (Glide)
        const x = omega * dt, decay = 1 / (1 + x + .48 * x * x + .235 * x * x * x), off = at - to, push = (speed + omega * off) * dt;
        return [to + (off + push) * decay, (speed - omega * push) * decay];
      };
      [this.x, this.vx] = spring(this.x, this.vx, this.goal[0]);
      [this.y, this.vy] = spring(this.y, this.vy, this.goal[1]);
      this.move();
      this.shape.next(dt);
      if (this.calls.length && Math.hypot(this.x - this.goal[0], this.y - this.goal[1]) < 1.2) this.calls.splice(0).forEach(done => done());
    }
    /** What it's doing, on the tag. Nothing: the tag goes. */
    tell(text) {
      if (!text) { this.tag.dataset.on = ''; return; }
      const old = this.tag.lastElementChild;
      if (old && old.textContent === text && this.tag.dataset.on) return;
      const words = el('span', 'tag-words', text);
      if (old && this.tag.dataset.on) { old.classList.add('tag-gone'); while (this.tag.childElementCount > 1) this.tag.firstElementChild.remove(); } else this.tag.replaceChildren();
      this.tag.append(words);
      this.wide = Math.ceil(words.offsetWidth);
      this.room = this.stage.clientWidth || 9999;
      this.tag.style.width = `${this.wide}px`;
      this.tag.dataset.on = 'on';
    }
  };
}
