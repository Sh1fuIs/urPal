'use strict';
/* urPal's main window (main-window.tsx): seven big words; the one you click travels up and becomes the title of its page. */
{
  const UP = window.UP, { $, $$, calm } = UP;
  const TRAVEL = 480, BACK = 420, LINE = 24, LINES = 14, EASE = 'cubic-bezier(.22,1,.36,1)';
  const win = $('#uw'), all = $('.all', win), says = Object.fromEntries($$('[data-says]', win).map(one => [one.dataset.says, one]));
  const glide = (what, from, to, long, more = {}) => what.animate?.([from, to], { duration: calm ? 1 : long, easing: EASE, fill: 'backwards', ...more });
  let inside = null, word = null, leaving = false;

  const way = (from, to) => {  // from the big word to the small title over its page
    const a = from.getBoundingClientRect(), b = to.getBoundingClientRect(), size = of => parseFloat(getComputedStyle(of).fontSize);
    return `translate(${a.left - b.left}px,${a.top + a.height / 2 - b.top - b.height / 2}px) scale(${size(from) / size(to)})`;
  };
  function enter(button) {
    if (inside) return;
    word = $('strong', button);
    word.style.transform = 'none';
    inside = $(`[data-inside=${button.dataset.page}]`, win);
    inside.hidden = false;
    $('.scroll', inside).scrollTop = 0;
    all.inert = true;
    const title = $('h3', inside), from = way(word, title);
    word.style.visibility = 'hidden';
    glide(inside, { background: 'rgb(0 0 0/0)' }, { background: '#000' }, 260);
    glide(title, { transform: from }, { transform: 'none' }, TRAVEL);
    glide($('.back', inside), { opacity: 0 }, { opacity: 1 }, 300, { delay: 160 });
    [...$('.rows', inside).children].slice(0, LINES).forEach((line, at) => glide(line, { opacity: 0, transform: 'translateY(12px)' }, { opacity: 1, transform: 'none' }, 360, { delay: 130 + at * LINE }));
    $('.back', inside).focus({ preventScroll: true });
  }
  async function leave() {
    if (!inside || leaving) return;
    leaving = true;
    const title = $('h3', inside), rows = $('.rows', inside), back = $('.back', inside), stay = { fill: 'forwards' };
    const moves = [glide(rows, { opacity: 1 }, { opacity: 0 }, 140, stay), glide(back, { opacity: 1 }, { opacity: 0 }, 140, stay), glide(inside, { background: '#000' }, { background: 'rgb(0 0 0/0)' }, 300, stay), glide(title, { transform: 'none' }, { transform: way(word, title) }, BACK, stay)];
    await moves[3]?.finished.catch(() => {});
    word.style.visibility = word.style.transform = '';
    inside.hidden = true;
    moves.forEach(move => move?.cancel());
    all.inert = false;
    word.closest('button').focus({ preventScroll: true });
    inside = null;
    leaving = false;
  }
  $$('button', all).forEach(button => button.addEventListener('click', () => enter(button)));
  $$('.back', win).forEach(button => button.addEventListener('click', () => void leave()));
  win.addEventListener('keydown', event => {
    if (event.key === 'Escape' && inside) { event.preventDefault(); void leave(); }
    const step = !inside && (event.key === 'ArrowDown' ? 1 : event.key === 'ArrowUp' ? -1 : 0);
    if (!step) return;
    event.preventDefault();
    const list = $$('button', all);
    list[(list.indexOf(document.activeElement) + step + list.length) % list.length].focus();
  });

  /* switches, and choices beside each other */
  $$('.sw', win).forEach(one => one.addEventListener('click', () => {
    const on = one.getAttribute('aria-checked') !== 'true';
    one.setAttribute('aria-checked', String(on));
    const note = one.closest('.row').querySelector('[data-note]');
    if (note) note.textContent = on ? note.dataset.on : note.dataset.off;
  }));
  $$('[data-seg]', win).forEach(seg => $$('button', seg).forEach(button => button.addEventListener('click', () => {
    $$('button', seg).forEach(one => one.setAttribute('aria-pressed', String(one === button)));
    if (seg.dataset.seg) says[seg.dataset.seg].textContent = button.dataset.word;
  })));
  $('#uw-less').addEventListener('click', event => {
    const less = event.currentTarget.getAttribute('aria-checked') === 'true';
    $$('[data-less]', win).forEach(line => { if (less) line.dataset.no = ''; else delete line.dataset.no; $('path', line).setAttribute('d', less ? 'M5 12h14' : 'M20 6 9 17l-5-5'); });
    says.privacy.textContent = less ? 'Sharing less' : 'Sharing the normal way';
  });

  /* look: the colour goes for the whole page */
  const dots = $('#uw-dots');
  let cursor = 'Shifter';
  const told = () => { says.look.textContent = `${UP.look.name}, ${cursor}`; };
  UP.LOOKS.forEach(look => {
    const dot = UP.el('button');
    dot.type = 'button';
    dot.title = look.name;
    dot.setAttribute('role', 'radio');
    dot.setAttribute('aria-label', look.name);
    dot.style.background = `linear-gradient(90deg,${look.from},${look.to})`;
    dot.addEventListener('click', () => UP.setLook(look.id));
    dots.append(dot);
  });
  UP.onLook(look => { [...dots.children].forEach((dot, i) => dot.setAttribute('aria-checked', String(UP.LOOKS[i] === look))); told(); });
  $$('#uw-cursors button').forEach(button => button.addEventListener('click', () => {
    $$('#uw-cursors button').forEach(one => one.setAttribute('aria-checked', String(one === button)));
    cursor = button.dataset.word;
    told();
  }));

  /* home: Undo, and the box to ask in */
  $$('[data-undo]', win).forEach(button => button.addEventListener('click', () => {
    button.textContent = 'Undone';
    button.disabled = true;
  }));
  $('#uw-ask').addEventListener('submit', event => {
    event.preventDefault();
    const box = event.target.elements.what, said = $('#uw-ask-said');
    said.textContent = box.value.trim() ? 'On your PC it would start now. This window is only a demo.' : 'Write something first.';
    box.value = '';
  });

  /* privacy: what it remembers, and forgetting it all */
  $('#uw-note button').addEventListener('click', event => {
    const line = event.currentTarget.parentElement, gone = 'gone' in line.dataset;
    if (gone) delete line.dataset.gone; else line.dataset.gone = '';
    event.currentTarget.textContent = gone ? 'Forget' : 'Put it back';
  });
  const forget = $('#uw-forget');
  forget.addEventListener('click', event => {
    const does = event.target.closest('button')?.textContent;
    const button = text => { const made = UP.el('button', 'btn', text); made.type = 'button'; return made; };
    if (does === 'Forget everything') { forget.replaceChildren(button('Yes, all of it'), button('Keep it')); forget.firstElementChild.focus(); }
    if (does === 'Keep it') { forget.replaceChildren(button('Forget everything')); forget.firstElementChild.focus(); }
    if (does === 'Yes, all of it') forget.replaceChildren(UP.el('span', 'state', 'Forgotten'));
  });

  /* voice: the microphone's level, made up */
  const bars = $$('#uw-level i');
  bars.forEach((bar, i) => { bar.style.transform = `scaleY(${[.3, .55, .8, 1, .7, .45, .25][i]})`; });
  let time = 0;
  if (!calm) UP.loop($('#uw-level'), dt => {
    time += dt;
    const loud = Math.max(0, Math.sin(time * 1.1)) * (.6 + .4 * Math.sin(time * 9));
    bars.forEach((bar, i) => { bar.style.transform = `scaleY(${(.18 + .82 * loud * (1 - Math.abs(i - 3) * .2) * (.7 + .3 * Math.sin(time * 13 + i * 2))).toFixed(3)})`; });
  });
}
