'use strict';
/* Two agents compare a pair of headphones. One of them is told to look somewhere else, the other carries on. */
{
  const UP = window.UP, { $, $$, calm } = UP;
  const pair = $('#pair'), change = $('#change'), answer = $('#answer'), isle = new UP.Isle($('#pair-isle')), play = new UP.Play(pair);
  const [orange, pink] = ['orange', 'pink'].map(who => {
    const shop = $(`[data-who=${who}]`, pair), cursor = new UP.Cursor(pair, { colour: who === 'orange' ? '#ff8a45' : '#ff6f8c', scale: .95 });
    return { shop, cursor, goods: $('.goods', shop), lines: $$('dl div', shop), values: $$('dd', shop) };
  });
  const place = $('#pink-shop');
  isle.agents(2);

  const spot = (of, x = .5) => {
    let left = of.offsetWidth * x, top = of.offsetHeight * .55;
    for (let one = of; one && one !== pair; one = one.offsetParent) { left += one.offsetLeft; top += one.offsetTop; }
    return [left, top];
  };
  const seal = agent => { const [x, y] = spot(agent.shop); return [x - 11, y + agent.shop.offsetHeight * .45 - 12]; };  // done: the tick sits on the lower edge, off the numbers
  const clear = agent => { agent.values.forEach(value => { value.dataset.off = ''; }); agent.lines.forEach(line => delete line.dataset.read); };
  /** Reads one line of the page: goes there, and the number is in. */
  async function read(agent, line, tells, slow) {
    agent.cursor.shape.be('arrow');
    agent.cursor.tell(tells);
    await agent.cursor.go(...spot(agent.lines[line], .55), slow);
    agent.cursor.shape.tap();
    agent.lines[line].dataset.read = '';
    delete agent.values[line].dataset.off;
    isle.did(agent === orange ? 0 : 1);
    await play.wait(.3);
    delete agent.lines[line].dataset.read;
  }
  const think = async (agent, tells, long) => { agent.cursor.shape.be('tile'); agent.cursor.tell(tells); await play.wait(long); };

  let changed = null;
  async function run() {
    play.drop();
    [orange, pink].forEach(agent => { clear(agent); agent.cursor.calls = []; agent.cursor.show(true); agent.cursor.at(...spot(agent.shop, .4)); agent.cursor.tell(''); });
    answer.dataset.off = '';
    place.textContent = 'Flipkart';
    change.removeAttribute('aria-disabled');
    const turned = new Promise(done => { changed = done; });
    isle.close(true);
    const first = 'Compare these headphones on Amazon and Flipkart'.split(' ');
    for (let n = 1; n <= first.length; n++) { isle.words(first.slice(0, n)); isle.hears(.7); await play.wait(.16); }
    isle.hears(0);
    await play.wait(.5);
    isle.open('Two jobs at once');
    const one = (async () => {
      await think(orange, 'Looking for the headphones', 1.1);
      await read(orange, 0, 'Reading the price');
      await think(orange, 'Waiting for delivery prices', 2.6);
      await read(orange, 1, 'Reading the delivery price');
      await read(orange, 2, 'Adding it up', .3);
      orange.cursor.shape.be('tick');
      orange.cursor.goal = seal(orange);
      orange.cursor.tell('');
    })();
    const other = (async () => {
      void think(pink, 'Looking for the headphones', 1);
      await turned;
      pink.goods.dataset.off = '';
      pink.cursor.tell('Going to Croma');
      await play.wait(.5);
      place.textContent = 'Croma';
      delete pink.goods.dataset.off;
      await play.wait(.3);
      await read(pink, 0, 'Reading the price');
      await read(pink, 1, 'Reading the delivery price');
      await read(pink, 2, 'Adding it up', .3);
      pink.cursor.shape.be('tick');
      pink.cursor.goal = seal(pink);
      pink.cursor.tell('');
    })();
    void play.wait(3.4).then(() => say());  // nobody pressed it: it's said all the same
    await Promise.all([one, other]);
    await play.wait(.5);
    isle.open('Croma is ₹90 cheaper', { tick: true });
    delete answer.dataset.off;
    await play.wait(3.4);
    isle.close();
    change.removeAttribute('aria-disabled');
    change.textContent = 'Play it again';
  }
  async function say() {
    if (!changed) return;
    const go = changed;
    changed = null;
    change.setAttribute('aria-disabled', 'true');
    const words = 'Check Croma instead of Flipkart'.split(' ');
    isle.line.replaceChildren();
    for (let n = 1; n <= words.length; n++) { isle.words(words.slice(0, n)); isle.hears(.8); await play.wait(.14); }
    isle.hears(0);
    go();
    await play.wait(.9);
    isle.open('Two jobs at once');
  }
  change.addEventListener('click', () => {
    if (calm) return;
    if (changed) void say(); else { change.textContent = '“Check Croma instead of Flipkart”'; void run(); }
  });
  if (calm) { isle.open('Croma is ₹90 cheaper', { tick: true }); change.hidden = true; } else {
    UP.loop(pair, dt => { orange.cursor.tick(dt); pink.cursor.tick(dt); });
    UP.arrives(pair, () => void run(), .5);
  }
  window.addEventListener('resize', () => [orange, pink].forEach(agent => { if (agent.cursor.shape.act === 'tick') agent.cursor.goal = seal(agent); }));
}
