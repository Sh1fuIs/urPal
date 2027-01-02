'use strict';
/* The receipt (Receipt.cs): a line for each thing that's finished, a stamp at the end, and an Undo that strikes them out again. */
{
  const UP = window.UP, { el } = UP;
  const things = count => `${count} ${count === 1 ? 'thing' : 'things'}`;

  UP.Receipt = class {
    constructor(place, ask) {
      this.slip = el('div', 'slip');
      this.paper = el('div', 'slip-paper');
      this.list = el('ul');
      this.foot = el('div', 'slip-foot');
      this.sum = el('p', 'slip-sum');
      this.count = el('span', '', things(0));
      this.took = el('span', '', '0:00');
      this.sum.append(this.count, this.took);
      this.undoes = el('button', 'slip-undo', 'Undo');
      this.undoes.type = 'button';
      this.undoes.hidden = true;
      this.foot.append(this.sum, this.undoes);
      this.paper.append(el('h4', '', 'urPal'), el('p', 'slip-ask', ask), this.list, this.foot);
      this.slip.append(this.paper);
      place.replaceChildren(this.slip);
    }
    add(what, seconds, fresh = true) {
      const line = el('li');
      if (fresh && !UP.calm) line.dataset.new = '';
      line.append(el('span', '', what), el('time', '', UP.minutes(seconds)));
      this.list.append(line);
      this.count.textContent = things(this.list.childElementCount);
      this.took.textContent = UP.minutes(seconds);
      return line;
    }
    /** At the end: the stamp, and Undo. */
    stamp(onUndo) {
      this.mark('DONE');
      this.undoes.hidden = false;
      this.undoes.onclick = () => {
        this.undoes.hidden = true;
        [...this.list.children].reverse().forEach((line, n) => { line.style.setProperty('--n', n * 2); line.dataset.struck = ''; });
        this.mark('UNDONE').dataset.undone = '';
        onUndo();
      };
    }
    mark(word) {
      this.foot.querySelector('.stamp')?.remove();
      const mark = el('b', 'stamp', word);
      this.foot.append(mark);
      return mark;
    }
  };
}
