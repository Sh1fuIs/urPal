'use strict';
/* Voice mode on the water: the island hears a sentence, and the koi of the pond come to your finger. */
{
  const UP = window.UP, { $, $$, clamp } = UP;
  const box = $('#big-isle'), deep = $('#deep'), isle = new UP.Isle(box), play = new UP.Play(box);
  let lake = null;
  UP.near(deep, () => {
    const here = '.pond-words h2, .pond-words .lead, .say-list, .say .small';
    lake = new UP.Lake(deep, {
      coat: 2, petals: 6, budget: 1.7e6, look: { up: 0, warm: 0, plum: 0 },
      big: wide => clamp(wide / 560, 1.45, 2.7),
      fish: [[.20, .46, .2, 1, 0], [.84, .40, 2.8, .9, 0], [.66, .62, 3.3, .84, .1], [.34, .64, -.4, .8, .15], [.93, .70, 3.6, .74, .2]].slice(0, window.innerWidth < 720 ? 4 : 5),
      pads: wide => { const r = clamp(wide * .05, 30, 76); return [[.0, .30, r, .4], [.045, .40, r * .55, 2.2], [1, .24, r * 1.1, 2.6], [.955, .15, r * .5, 3.4], [.985, .80, r * .8, 5]]; },
      quiet: () => $$(here),
    });
  });

  /* what's said */
  const buttons = $$('.say-list button');
  const atIsle = () => lake?.ring(box.offsetLeft + box.offsetWidth * .5, box.offsetTop + box.offsetHeight / 2, box.offsetWidth * .5 + 150, .62, 2.4);
  let now = -1;
  async function hear(which, own) {
    play.drop();
    now = which;
    const button = buttons[which], words = button.dataset.say.split(' ');
    buttons.forEach(one => one.setAttribute('aria-pressed', String(one === button)));
    if (UP.calm) { isle.close(); return void isle.words(words); }
    isle.close(true);
    await play.wait(own ? .25 : .9);
    for (let n = 1; n <= words.length; n++) {
      isle.hears(.45 + .55 * Math.abs(Math.sin(n * 2.3)));
      isle.words(words.slice(0, n));
      if (n % 3 === 1) atIsle();
      await play.wait(.13 + words[n - 1].length * .022);
    }
    isle.hears(0);
    await play.wait(.55);
    isle.open('One moment');
    await play.wait(.9);
    isle.close();
    for (let step = 0; step < +button.dataset.steps; step++) {
      await play.wait(.72);
      isle.did();
      atIsle();
    }
    await play.wait(.7);
    isle.open('Done', { tick: true });
    await play.wait(2.6);
    isle.close(true);
    await play.wait(4);
    hear((which + 1) % buttons.length);
  }
  buttons.forEach((button, i) => button.addEventListener('click', () => void hear(i, true)));
  UP.arrives(box, () => { if (now < 0) void hear(0); }, .9);
}
