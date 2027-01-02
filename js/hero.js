'use strict';
/* The first screen. Pal opens his eyes in the dark, the island opens into a whole pond, and the words come up in the water. Then the pond does what you say. */
{
  const UP = window.UP, { $, $$, clamp, mix, calm } = UP;
  const pool = $('#pool'), hero = pool.parentElement, title = $('h1', hero), lead = $('.lead', hero), tries = $('#tries');

  // the small Pals on the page take the colour you pick in the window, a little calmer than on a button
  const calmer = hex => `rgb(${[1, 3, 5].map((at, i) => Math.round(mix(parseInt(hex.slice(at, at + 2), 16), [214, 96, 74][i], .22))).join(',')})`;
  UP.onLook(look => {
    document.documentElement.style.setProperty('--sun1', calmer(look.from));
    document.documentElement.style.setProperty('--sun2', calmer(look.to));
  });

  const small = () => window.innerWidth < 720;
  /* where Pal lies: on a phone between the headline and the buttons, on a laptop at the lower right */
  const sun = (wide, tall) => {
    const from = title.getBoundingClientRect().bottom - pool.getBoundingClientRect().top, to = lead.offsetTop + lead.offsetParent.offsetTop, edge = Math.max((wide - 1180) / 2, 40);
    if (small()) { const r = clamp((to - from) * .475, 56, wide * .28); return { x: wide - r - 14, y: from + (to - from) * .535, r }; }
    if (tall > wide) { const r = clamp((to - from) * .4, 90, wide * .3); return { x: wide - edge - r, y: from + (to - from) * .52, r }; }  // a tablet held upright
    const r = clamp(Math.min(tall * .235, wide * .135, (tall - from) / 2.42), 90, 250);
    return { x: wide - edge - r * 1.16, y: tall - r * 1.42, r };
  };
  const phone = small();
  const lake = new UP.Lake(pool, {
    words: title, sun, petals: phone ? 7 : 13, budget: phone ? 1.7e6 : 2.7e6,
    big: (wide, tall) => small() ? clamp(wide / 205, 1.6, 2.4) : clamp(Math.min(wide / 480, tall / 262), 1.9, 4.2),
    fish: phone ? [[.16, .60, -.2, 1, 0, 1], [1.02, .38, 2.0, .86, .05, 1], [.52, .99, 3.5, .8, .1, 1], [.72, .10, 2.9, .8, .2, 1]]
      : [[.56, .78, -1.3, 1, 0, 1], [.93, .44, 1.0, .9, .04, 1], [.66, 1.02, 3.3, .86, .06, 1], [.99, .86, 2.2, .92, .04, 1], [.40, .47, -.1, .9, .12, 1], [.26, .60, 2.8, .7, .3, 1]],
    pads: (wide, tall) => small() ? [[.985, .145, 30, 2.4], [.90, .105, 15, 4.2], [.0, .60, 27, .3]] : tall > wide ? [[.985, .30, 52, 2.4], [.925, .262, 27, 4.2], [.0, .56, 46, .3]] : [[.988, .17, clamp(tall * .078, 44, 86), 2.4], [.945, .075, clamp(tall * .042, 24, 46), 4.2], [.008, .95, clamp(tall * .084, 46, 92), .3], [.066, 1.0, clamp(tall * .05, 28, 54), 5.4]],
    quiet: () => [lead, $('.go', hero), $('.count', hero), $('.small', hero)].filter(one => one.offsetWidth),
  });
  const { water } = lake;
  const wet = on => { if (on) hero.dataset.wet = ''; else delete hero.dataset.wet; };
  lake.onPlain = () => wet(false);
  wet(!lake.water.flat);

  /* ---- it opens ---- */
  const PILL = [76, 30], shown = performance.getEntriesByType?.('paint').pop()?.startTime ?? performance.now(), late = performance.now() - shown > 1700 || window.scrollY > window.innerHeight * .4;
  const both = part => part < .5 ? 4 * part ** 3 : 1 - (2 - 2 * part) ** 3 / 2, out = part => 1 - (1 - part) ** 3;
  let time = calm || late ? 9 : 0, opened = false;
  const frame = () => {
    const now = lake.water, mid = Math.min(window.innerHeight, lake.tall) / 2;
    const open = both(clamp((time - .16) / .95)), there = both(clamp((time - .2) / 1.15));
    if (open < 1) {
      const top = mix(mid - PILL[1], 0, open), side = mix(lake.wide / 2 - PILL[0], 0, open), down = mix(lake.tall - mid - PILL[1], 0, open);
      pool.style.clipPath = `inset(${top.toFixed(1)}px ${side.toFixed(1)}px ${down.toFixed(1)}px round ${mix(PILL[1], 40, open).toFixed(1)}px)`;
    } else pool.style.clipPath = 'none';
    now.sun = { x: mix(lake.wide / 2, lake.home.x, there), y: mix(mid, lake.home.y, there), r: mix(90, lake.home.r, there) };
    now.seen = clamp((time - .62) / .4);
    now.loose = (1 - out(clamp((time - .62) / 1.2))) ** 1.4;
    now.drop = (1 - out(clamp((time - .62) / 1))) * 26;
    lake.holds = time < 2.2;
  };

  let blink = 1.1, x = 0, y = 0, shut = 0, rings = 0, wince = 0;
  const gaze = dt => {
    const now = lake.water, { sun: at } = now, hand = lake.hand;
    let to = [0, 0];
    if (time < 1.4) to = [Math.sin(time * 5) * .05, 0];
    else if (hand && now.time - hand.when < 3) to = [hand.x, hand.y];
    else { const near = lake.fish.reduce((a, b) => Math.hypot(a.x - at.x, a.y - at.y) < Math.hypot(b.x - at.x, b.y - at.y) ? a : b); to = [near.x, near.y]; }
    if (time >= 1.4) { const way = [to[0] - at.x, to[1] - at.y], far = Math.hypot(...way) || 1, much = Math.min(1, far / at.r); to = [way[0] / far * .30 * much, way[1] / far * .22 * much - .04]; }
    const ease = 1 - Math.exp(-dt * 6);
    x += (to[0] - x) * ease;
    y += (to[1] - y) * ease;
    now.look = [x, y];
    blink -= dt;
    wince = Math.max(0, wince - dt);
    const wink = blink < .18 ? Math.sin(clamp(blink / .18) * Math.PI) : 0;
    if (blink < 0) blink = 2.2 + Math.random() * 3.4;
    shut += ((lake.nightTo ? 1 : 0) - shut) * (1 - Math.exp(-dt * 3));
    now.shut = Math.max(shut, wink, wince > 0 ? .8 : 0);
  };
  lake.onPress = (px, py) => {  // he's ticklish
    const { sun: at } = lake.water;
    if (Math.hypot(px - at.x, py - at.y) > at.r) return false;
    wince = .5;
    lake.ring(at.x, at.y, at.r * 2, .8, 2.3);
    return true;
  };

  if (calm) {
    frame();
    hero.dataset.run = '';
    lake.settle(6);
    Object.assign(lake.water, { look: [-.14, -.05] });
    lake.water.draw();
    document.fonts?.ready.then(() => { frame(); lake.water.draw(); });
  } else {
    lake.lively = 2.6;
    lake.each = dt => {
      time += dt;
      if (time < 9.1) lake.lively = 1 + 1.6 * (1 - clamp((time - 1) / 2.5));
      if (!opened) {
        if (rings < 1 && time > .3) { rings = 1; lake.ring(lake.wide / 2, Math.min(window.innerHeight, lake.tall) / 2, Math.hypot(lake.wide, lake.tall) * .52, 1, 2.7); }
        if (rings < 2 && time > 1.25) { rings = 2; lake.gather(lake.home.x, lake.home.y, lake.home.r * 1.26, 7, 4, .6); lake.ring(lake.home.x, lake.home.y, lake.home.r * 2.1, .7, 2.3); }
        frame();
        if (time > 2.3) opened = true;
      } else lake.water.sun = { ...lake.home, y: lake.home.y + Math.sin(time * .8) * lake.home.r * .012 };
      gaze(dt);
      if (!('run' in hero.dataset)) { frame(); requestAnimationFrame(() => { hero.dataset.run = ''; }); }
    };
  }

  /* ---- and does what you say ---- */
  const play = new UP.Play(pool);
  const DOES = {
    rain: () => lake.rain(7),
    koi: () => lake.gather(lake.water.sun.x, lake.water.sun.y, lake.water.sun.r * 1.02, 7),
    night: button => {
      lake.nightTo = lake.nightTo ? 0 : 1;
      hero.dataset.night = lake.nightTo ? 'on' : '';
      button.textContent = button.dataset.say = lake.nightTo ? 'Wake up' : 'Good night';
      if (calm) { Object.assign(lake.water, { night: lake.nightTo, shut: lake.nightTo }); lake.water.draw(); }
    },
  };
  async function ask(button, own) {
    play.drop();
    const words = button.dataset.say.split(' '), { island } = UP;
    if (calm) return void DOES[button.dataset.does](button);
    if (UP.stopped) island.go();
    for (let n = 1; n <= words.length; n++) {
      island.words(words.slice(0, n), .6 + .4 * Math.abs(Math.sin(n * 2.3)));
      lake.ring(lake.wide / 2, 26, 130, .34, 1.7);
      await play.wait(own ? .17 : .24);
    }
    await play.wait(.42);
    DOES[button.dataset.does](button);
    island.done('Done');
    await play.wait(2.2);
    island.rest();
  }
  $$('button', tries).forEach(button => {
    if (calm && button.dataset.does !== 'night') button.hidden = true;
    button.addEventListener('click', () => void ask(button, true));
  });
  // the first time it shows you, unless you're already on your way
  if (!calm && !late) play.wait(3.1).then(() => { if (window.scrollY < 60 && !lake.nightTo) void ask($('[data-does=rain]', tries)); });
}
