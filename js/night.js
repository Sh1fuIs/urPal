'use strict';
/* The end of the page: the same pond at night. Pal is asleep, and the name lies in the water. */
{
  const UP = window.UP, { $, $$, clamp } = UP;
  const host = $('#night'), area = host.parentElement, sign = $('.sign', area);
  UP.near(host, () => {
    const lake = new UP.Lake(host, {
      coat: 1, petals: 8, budget: 1.6e6, words: sign, look: { night: 1, shut: 1, seen: 1, ink: [.80, .70, .68] },
      big: wide => clamp(wide / 520, 1.5, 3),
      sun: wide => {  // beside the name, or above it on a phone
        if (wide < 720) { const r = clamp(wide * .17, 54, 92); return { x: wide - r - 30, y: sign.offsetTop + r * 1.05, r }; }
        const end = $('span', sign).getBoundingClientRect().right - host.getBoundingClientRect().left, r = clamp(Math.min(wide * .092, (wide - end) * .42), 54, 190);
        return { x: Math.min(end + r * 1.28, wide - r - 16), y: sign.offsetTop + sign.offsetHeight * .46, r };
      },
      fish: [[.24, .80, .3, 1, .1], [.62, .72, 2.9, .86, .1], [.86, .94, 3.5, .8, .15], [.42, .95, -.2, .7, .2]],
      pads: wide => { const r = clamp(wide * .05, 28, 78); return [[.0, .74, r, .3], [.05, .69, r * .5, 2], [.99, .99, r * 1.1, 3.4]]; },
      quiet: () => $$('.split > div, .visit', area),
    });
    area.dataset.wet = lake.water.flat ? '' : 'on';
    lake.onPlain = () => { area.dataset.wet = ''; };
    let time = 0;
    lake.each = dt => { time += dt; lake.water.sun = { ...lake.home, r: lake.home.r * (1 + .012 * Math.sin(time)), y: lake.home.y + Math.sin(time) * 4 }; };
  });
}
