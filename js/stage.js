'use strict';
/* "Plan Asha's birthday for Saturday": three made-up apps, with urPal's own cursor, tag and receipt at work in them. */
{
  const UP = window.UP, { $, $$, clamp, mix, el, calm } = UP;
  const stage = $('#stage'), desk = $('#desk'), view = desk.parentElement;
  const notes = $('.notes', desk), web = $('.web', desk), address = $('#address'), toast = $('#toast'), days = $('#days'), entry = $('#entry'), small = $('#slip'), big = $('#big-slip');
  const guests = $$('#guests li'), NAMES = ['Mia', 'Ravi', 'Jonas', 'Lin'], BIRTHDAY = 16;
  const SAID = 'Plan Asha’s birthday for Saturday', ASKED = 'Plan Asha’s birthday';
  const isle = new UP.Isle($('#stage-isle')), play = new UP.Play(stage), cursor = new UP.Cursor(desk);

  // January 2027 begins on a Friday
  'MTWTFSS'.split('').forEach(day => days.append(el('li', 'week', day)));
  for (let i = 0; i < 4; i++) days.append(el('li'));
  const dates = Array.from({ length: 31 }, (_, i) => { const day = el('li', '', String(i + 1)); days.append(day); return day; });

  /* ---- as big as there's room; on a phone it stays readable and the picture follows the work ---- */
  let scale = 1, pan = 0, focus = 500, room = 1000;
  const fit = () => {
    room = stage.clientWidth || 1000;
    scale = clamp(room / 1000, .8, 1.06);
    stage.style.setProperty('--s', scale.toFixed(4));
    pan = wanted();
    desk.style.setProperty('--pan', `${pan.toFixed(1)}px`);
  };
  const wanted = () => clamp(room / 2 - focus * scale, room - 1000 * scale, 0);
  fit();
  window.addEventListener('resize', fit);

  const middle = (of, x = .5, y = .5) => {  // in the desk's own pixels
    let left = of.offsetWidth * x, top = of.offsetHeight * y;
    for (let one = of; one && one !== desk; one = one.offsetParent) { left += one.offsetLeft; top += one.offsetTop; }
    return [left, top];
  };

  let paper, began = 0;
  const reset = () => {
    play.drop();
    cursor.calls = [];
    guests.forEach(guest => { guest.lastElementChild.textContent = ''; delete guest.dataset.typing; });
    for (const one of [$('#bold'), $('#notes-title'), $('#lemon'), toast, entry, small, ...dates]) delete one.dataset.on;
    web.dataset.page = '';
    address.textContent = 'bakebook.example';
    entry.firstElementChild.textContent = '';
    dates[BIRTHDAY - 1].querySelector('em')?.remove();
    $$('.dot', desk).forEach(dot => dot.remove());
    big.replaceChildren();
    paper = new UP.Receipt(small, ASKED);
    cursor.show(false);
    cursor.tell('');
    cursor.shape.be('arrow');
  };
  const chip = () => dates[BIRTHDAY - 1].append(el('em', '', '5 pm'));

  const look = at => { focus = at; };
  async function go(x, y, tells, slow) {
    cursor.shape.be('arrow');
    cursor.tell(tells);
    look(x);
    await cursor.go(x, y, slow);
  }
  async function press(x, y, tells, slow) {
    await go(x, y, tells, slow);
    cursor.shape.tap();
    await play.wait(.16);
  }
  async function type(into, text) {
    cursor.shape.be('line');
    for (const letter of text) {
      into.textContent += letter;
      const [x, y] = middle(into, 1, .5);
      cursor.goal = [x + 5, y];
      await play.wait(.034);
    }
  }
  /** One step is done: the koi darts, a dot flies to the slip, and its line is printed. */
  async function did(what) {
    const seconds = play.time - began, dot = el('i', 'dot'), from = [cursor.x, cursor.y];
    isle.did();
    small.dataset.on = '';
    desk.append(dot);
    const to = [small.offsetLeft + 30, small.offsetTop + 20];
    void play.over(.34, part => {
      const t = UP.ease.both(part);
      dot.style.transform = `translate(${mix(from[0], to[0], t)}px,${mix(from[1], to[1], t) - Math.sin(part * Math.PI) * 40}px)`;
    }).then(() => { dot.remove(); paper.add(what, seconds); });
    await play.wait(.2);
  }

  async function run() {
    reset();
    look(500);
    const words = SAID.split(' ');
    isle.close(true);
    await play.wait(.7);
    for (let n = 1; n <= words.length; n++) {
      isle.hears(.5 + .5 * Math.abs(Math.sin(n * 2.1)));
      isle.words(words.slice(0, n));
      await play.wait(.2);
    }
    isle.hears(0);
    await play.wait(.7);
    isle.close();
    began = play.time;
    cursor.at(500, 40);
    cursor.show(true);

    for (const [i, guest] of guests.entries()) {
      const [x, y] = middle(guest, 0, .5);
      if (i) { cursor.tell('Writing the guest list'); cursor.goal = [x + 47, y]; await play.wait(.1); } else await press(x + 47, y, 'Writing the guest list');
      guest.dataset.typing = '';
      await type(guest.lastElementChild, NAMES[i]);
      delete guest.dataset.typing;
    }
    await did('Wrote the guest list');

    await press(...middle($('#notes-title'), .4), 'Selecting the title', .3);
    await press(...middle($('#bold')), 'Clicking Bold', .28);
    $('#bold').dataset.on = $('#notes-title').dataset.on = '';
    await did('Made the title bold');

    cursor.shape.be('tile');
    cursor.tell('Looking for a cake');
    look(504);
    void cursor.go(506, 300, .5);
    await play.wait(1.05);
    await press(...middle($('#lemon'), .55), 'Clicking Lemon cake', .26);
    $('#lemon').dataset.on = '';
    await play.wait(.12);
    web.dataset.page = 'recipe';
    address.textContent = 'bakebook.example/lemon-cake';
    await play.wait(.25);
    await did('Found a cake recipe');

    await press(...middle($('#save')), 'Clicking Save', .3);
    toast.dataset.on = '';
    await did('Saved it as a file');

    await press(...middle(dates[BIRTHDAY - 1]), 'Opening Saturday the 16th', .42);
    dates[BIRTHDAY - 1].dataset.on = '';
    entry.dataset.on = '';
    await play.wait(.12);
    cursor.tell('Writing the birthday in');
    await type(entry.firstElementChild, 'Birthday, 5 pm');
    await play.wait(.16);
    delete entry.dataset.on;
    chip();
    await did('Put it on Saturday');

    cursor.shape.be('tick');
    cursor.tell('');
    await play.wait(.75);
    isle.open('Done', { tick: true });
    cursor.show(false);
    look(500);
    await finish(true);
    await play.wait(2.6);
    isle.close();
  }

  /** The whole slip comes up in the middle. */
  async function finish(moves) {
    const lines = $$('li', small).map(line => [line.firstElementChild.textContent, line.lastElementChild.textContent]);
    const whole = new UP.Receipt(big, ASKED);
    lines.forEach(([what, when]) => { const [m, s] = when.split(':'); whole.add(what, m * 60 + +s, false); });
    delete small.dataset.on;
    if (moves) {
      await play.over(.55, part => {
        const t = UP.ease.out(part);
        big.style.transform = `translate(${mix(330, 0, t)}px,calc(-50% + ${mix(300, 0, t)}px)) rotate(${mix(0, -2, t)}deg) scale(${mix(.8, 1, t)})`;
      });
      big.style.transform = '';
      await play.wait(.22);
    }
    whole.stamp(() => void undo());
  }

  /** Undo: back in the order it came, the last thing first. */
  async function undo() {
    const back = [
      () => dates[BIRTHDAY - 1].querySelector('em')?.remove(), () => { delete toast.dataset.on; }, () => { web.dataset.page = ''; address.textContent = 'bakebook.example'; delete $('#lemon').dataset.on; },
      () => { delete $('#bold').dataset.on; delete $('#notes-title').dataset.on; }, () => guests.forEach(guest => { guest.lastElementChild.textContent = ''; }),
    ];
    delete dates[BIRTHDAY - 1].dataset.on;
    if (calm) return back.forEach(step => step());
    isle.open('Undone');
    for (const step of back) { step(); await play.wait(.16); }
    await play.wait(1.5);
    isle.close();
    await play.over(.45, part => { big.style.transform = `translateY(calc(-50% + ${UP.ease.both(part) * 620}px)) rotate(-2deg)`; });
    big.replaceChildren();
    big.style.transform = '';
  }

  /* before it starts, and with motion off: how it ends */
  const ended = () => {
    reset();
    guests.forEach((guest, i) => { guest.lastElementChild.textContent = NAMES[i]; });
    $('#bold').dataset.on = $('#notes-title').dataset.on = '';
    web.dataset.page = 'recipe';
    address.textContent = 'bakebook.example/lemon-cake';
    chip();
    [['Wrote the guest list', 3], ['Made the title bold', 4], ['Found a cake recipe', 6], ['Saved it as a file', 7], ['Put it on Saturday', 9]].forEach(([what, when]) => paper.add(what, when, false));
    void finish(false);
  };
  ended();
  const start = () => { if (calm) ended(); else void run(); };
  if (!calm) {
    UP.loop(stage, dt => {
      cursor.tick(dt);
      const to = wanted();
      if (Math.abs(to - pan) > .2) { pan += (to - pan) * (1 - Math.exp(-dt * 4.2)); desk.style.setProperty('--pan', `${pan.toFixed(2)}px`); }
    });
    UP.arrives(stage, start, window.innerWidth < 720 ? .55 : .45);
  }
  $('#again').addEventListener('click', start);

  /* the four shapes, under the stage */
  $$('#shapes li').forEach(item => {
    const shape = new UP.Shape(1);
    shape.be(item.dataset.shape);
    item.prepend(shape.canvas);
    if (calm) { for (let i = 0; i < 30; i++) shape.next(.02); } else { for (let i = 0; i < 30; i++) shape.next(.02); UP.loop(item, dt => shape.next(dt)); }
  });
}
