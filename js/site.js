'use strict';
/* What belongs to the whole page: the island at the top, Stop, the downloads, the card, the button names, and the receipt of this visit. */
{
  const UP = window.UP, { $, $$, el, calm } = UP;
  const root = document.documentElement;

  /* ---- the island at the top of the screen ---- */
  const home = $('#isle'), isle = new UP.Isle(home), sections = $$('[data-tells]');
  let here = sections[0], open = false, closing = 0;
  const started = performance.now(), since = () => (performance.now() - started) / 1000;
  const NAMES = { top: 'Watching the koi', voice: 'Listening to you', see: 'Planning a birthday', how: 'Looking up names', window: 'Showing its window', agents: 'Comparing headphones', safe: 'Waiting for your yes', get: 'Ready when you are' };
  const stop = el('button', '', 'Stop');
  stop.type = 'button';
  stop.dataset.stop = '';
  const tells = () => {
    stop.textContent = UP.stopped ? 'Go on' : 'Stop';
    isle.open(UP.stopped ? 'Everything is still' : NAMES[here.id || 'top'] || NAMES.top, { small: UP.minutes(since()), more: calm ? [] : [stop] });
  };
  const show = on => { if (open === on) return; open = on; if (on) tells(); else isle.close(); place(); };
  home.addEventListener('pointerenter', event => { if (event.pointerType === 'mouse') { clearTimeout(closing); show(true); } });
  home.addEventListener('pointerleave', event => { if (event.pointerType === 'mouse') closing = setTimeout(() => show(false), 260); });
  home.addEventListener('click', event => { if (!event.target.closest('button')) show(!open || matchMedia('(hover: hover)').matches); });
  home.addEventListener('focusin', () => { clearTimeout(closing); show(true); });
  home.addEventListener('focusout', () => { closing = setTimeout(() => show(false), 260); });
  /* as in the app, it dives when something is under it: while you read on, and at rest over words. Scroll back a little and it's there again. */
  const others = new Set(), under = new Set();
  const sort = (entries, into) => entries.forEach(entry => entry.isIntersecting ? into.add(entry.target) : into.delete(entry.target));
  let was = window.scrollY, way = 0, wish = '', rest = 0;
  const place = () => {
    const away = !open && window.scrollY > 40 && (others.size > 0 || wish === 'down' || wish !== 'up' && under.size > 0);
    home.dataset.away = away ? 'on' : '';
  };
  const settle = () => { wish = ''; place(); };
  window.addEventListener('scroll', () => {
    const step = window.scrollY - was;
    was += step;
    way = step * way > 0 ? way + step : step;
    if (way > 12) wish = 'down'; else if (way < -24) wish = 'up';
    clearTimeout(rest);
    rest = setTimeout(settle, wish === 'up' ? 1900 : 260);
    place();
  }, { passive: true });
  document.addEventListener('pointerdown', event => { if (open && !home.contains(event.target)) show(false); });
  setInterval(() => { const time = open && $('small', home); if (time) time.textContent = UP.minutes(since()); }, 1000);

  /* ---- Stop: everything on the page holds still, until you let it go on ---- */
  const hold = on => {
    UP.stopped = on;
    if (on) root.dataset.stopped = ''; else delete root.dataset.stopped;
    $$('.plain[data-stop]').forEach(button => { button.textContent = on ? 'Let it move again' : 'Stop the motion'; });
    if (open) tells();
  };
  document.addEventListener('click', event => { if (event.target.closest('[data-stop]')) { event.stopPropagation(); hold(!UP.stopped); } });
  if (calm) $$('.plain[data-stop]').forEach(button => { button.hidden = true; });

  /** What the first screen says to it. */
  UP.island = {
    words(all, level) { if (all.length < 2) isle.close(true); isle.hears(level); isle.words(all); },
    done(text) { isle.hears(0); isle.did(); isle.open(text, { tick: true }); },
    rest() { isle.hears(0); if (open) tells(); else isle.close(); },
    go() { if (UP.stopped) hold(false); },
  };

  /* ---- where you are: the koi darts, and a line goes onto the slip ---- */
  const passed = new Map(), corner = new UP.Receipt($('#corner'), 'Show me around'), visit = $('#visit');
  let away = 0;
  const reach = section => {
    if (section === here && passed.has(section)) return;
    here = section;
    if (open) tells();
    if (passed.has(section)) return;
    passed.set(section, since());
    isle.did();
    if (passed.size < 2) return void corner.add(section.dataset.tells, since());
    corner.add(section.dataset.tells, since());
    $('#corner').dataset.on = '';
    clearTimeout(away);
    away = setTimeout(() => { delete $('#corner').dataset.on; }, 2400);
  };
  const print = () => {
    const slip = new UP.Receipt(visit, 'Show me around'), order = [...passed].sort((a, b) => a[1] - b[1]);
    clearTimeout(away);
    delete $('#corner').dataset.on;
    order.forEach(([section, when]) => slip.add(section.dataset.tells, when, false));
    const last = slip.add('Found the download', since());
    setTimeout(() => slip.stamp(() => setTimeout(() => window.scrollTo({ top: 0, behavior: calm ? 'auto' : 'smooth' }), 900)), calm ? 0 : 620);
    return last;
  };
  reach(sections[0]);
  const overview = new UP.Receipt(visit, 'Show me around');
  sections.forEach(section => overview.add(section.dataset.tells, 0, false));
  if (UP.watch) {
    const watch = UP.watch(entries => entries.forEach(entry => { if (entry.isIntersecting) reach(entry.target); }), { rootMargin: '-45% 0px -45%' });
    sections.forEach(section => watch.observe(section));
    UP.arrives(visit, print, .3);
    // a demo has an island of its own: then this one goes up, out of the way
    const own = UP.watch(entries => { sort(entries, others); place(); }, { rootMargin: '-4% 0px -30%', threshold: .9 });
    ['#big-isle', '#stage-isle', '#pair-isle'].forEach(name => own.observe($(name)));
    // and it knows what lies under it: the words of the page, and the boxes that are drawn from apps
    const solid = '.app, .uw-frame, .card, .visit';
    const words = $$('main *, footer *').filter(one => one.matches(solid) || !one.closest(`${solid}, svg, .isle, .stage`) && [...one.childNodes].some(node => node.nodeType === 3 && node.data.trim()));
    let strip = null, size = '';
    const look = () => {
      const now = `${window.innerWidth} ${window.innerHeight}`;
      if (now === size) return;
      size = now;
      strip?.disconnect();
      under.clear();
      const beside = Math.max(0, Math.floor((window.innerWidth - 124) / 2)), below = Math.max(0, window.innerHeight - home.offsetTop - 44);
      strip = UP.watch(entries => { sort(entries, under); place(); }, { rootMargin: `0px -${beside}px -${below}px` });
      words.forEach(one => strip.observe(one));
    };
    look();
    let later = 0;
    window.addEventListener('resize', () => { clearTimeout(later); later = setTimeout(look, 200); });
  }

  /* ---- downloads: GitHub's own count, every version together ---- */
  const ticket = $('[data-downloads]'), digits = $('.digits', ticket), REPO = 'https://api.github.com/repos/Sh1fuIs/urPal/releases?per_page=100&page=', KEPT = 'urpal-downloads', FRESH = 10 * 60e3;
  const said = count => count.toLocaleString('en-US');
  let shown = +ticket.dataset.downloads;
  /* each digit rolls to its place, as on an old counter */
  const roll = (from, to, each = 0) => {
    if (calm || from.length !== to.length) return void (digits.textContent = to);
    digits.textContent = to;  // each column is as wide as its last digit, so the number ends up set like the type around it
    const range = document.createRange(), em = digits.offsetHeight;
    const wide = [...to].map((_, i) => { range.setStart(digits.firstChild, i); range.setEnd(digits.firstChild, i + 1); return range.getBoundingClientRect?.().width / em; });
    digits.replaceChildren(...[...to].map((digit, i) => {
      const column = el('span');
      if (wide[i] > 0 && wide[i] < 2 && document.fonts?.status !== 'loading') column.style.width = `${wide[i]}em`;
      if (from[i] === digit || !/\d/.test(digit)) { column.textContent = digit; return column; }
      for (let n = +from[i]; ; n = (n + 1) % 10) { column.append(el('i', '', String(n))); if (n === +digit) break; }
      column.style.transitionDelay = `${i * each}ms`;
      requestAnimationFrame(() => requestAnimationFrame(() => { column.style.transform = `translateY(-${column.childElementCount - 1}em)`; }));
      return column;
    }));
  };
  const live = count => {
    const from = said(shown), to = said(count);
    shown = count;
    if (rolled && from !== to) setTimeout(() => roll(from, to), 1300); else if (!rolled) digits.textContent = to;
    $('[data-count-said]').textContent = `${to} downloads so far, live from GitHub`;
    $('[data-count-words]').textContent = `${to} downloads so far`;
    const note = $('.count-note', ticket);
    note.textContent = 'live from GitHub';
    note.dataset.live = '';
  };
  let rolled = calm || window.scrollY > 60;
  if (!rolled) setTimeout(() => { rolled = true; roll(said(shown).replace(/\d/g, '0'), said(shown), 110); }, Math.max(0, 1150 - performance.now()));
  async function count() {
    try {
      const kept = JSON.parse(localStorage.getItem(KEPT) || 'null');
      if (kept && Date.now() - kept.when < FRESH) return kept.count;
    } catch { /* private window: it's simply asked again */ }
    let all = 0;
    for (let page = 1; page < 20; page++) {
      const answer = await fetch(REPO + page, { headers: { Accept: 'application/vnd.github+json' } });
      if (!answer.ok) throw new Error(`GitHub said ${answer.status}`);
      const releases = await answer.json();
      for (const release of releases) for (const file of release.assets) all += file.download_count;
      if (releases.length < 100) break;
    }
    try { localStorage.setItem(KEPT, JSON.stringify({ count: all, when: Date.now() })); } catch { /* as above */ }
    return all;
  }
  count().then(all => { if (all > 0) live(all); }, () => { /* no answer: the last number we know stays */ });

  /* ---- the card: your yes or your no ---- */
  const card = $('#card'), after = $('#card-after');
  const ask = () => { after.replaceChildren(); delete card.dataset.gone; card.inert = false; };
  card.addEventListener('click', event => {
    const answer = event.target.closest('[data-answer]')?.dataset.answer;
    if (!answer) return;
    card.dataset.gone = answer;
    card.inert = true;
    isle.did();
    const again = el('button', 'plain', 'Ask me again');
    again.type = 'button';
    again.addEventListener('click', () => { ask(); $('[data-answer=yes]', card).focus({ preventScroll: true }); });
    setTimeout(() => after.replaceChildren(el('p', '', answer === 'yes' ? 'Sent, after you said yes.' : 'You pressed Cancel, so nothing was sent.'), again), calm ? 0 : 320);
  });

  /* ---- what Windows calls it ---- */
  const mail = $('.mail'), parts = $$('[data-name]', mail), ring = el('i', 'ring');
  mail.append(ring);
  const point = part => {
    let left = 0, top = 0;
    for (let one = part; one && one !== mail; one = one.offsetParent) { left += one.offsetLeft; top += one.offsetTop; }
    Object.assign(ring.style, { transform: `translate(${left - 3}px,${top - 3}px)`, width: `${part.offsetWidth + 6}px`, height: `${part.offsetHeight + 6}px` });
    $('#found-name').textContent = part.dataset.name;
    $('#found-kind').textContent = part.dataset.kind;
  };
  let turn = 3, wait = 2;
  point(parts[turn]);
  window.addEventListener('resize', () => point(parts[turn]));
  document.fonts?.ready.then(() => point(parts[turn]));
  parts.forEach((part, i) => part.addEventListener('pointerenter', () => { turn = i; wait = 4; point(part); }));
  if (!calm) UP.loop(mail, dt => { if ((wait -= dt) < 0) { wait = 1.9; turn = (turn + 1) % parts.length; point(parts[turn]); } });
}
