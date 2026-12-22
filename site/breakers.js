// The breaker panel (owner, 12/22/2026): every breaker in its space with the colour it has in the electric x-ray, what it
// feeds, and a switch. A breaker that is off takes its circuit out of the Electric layer and its x-ray. The garage subpanel
// hangs off a breaker in the house panel, so switching that one off leaves the garage without power too.
// Spaces and circuits come from tools/electrical/circuits.py by way of equipment.json (PLANNED, not as built).
import * as THREE from 'three';
import { circuitColour } from './equipment.js';

// room names as people say them, for the model's plan names
const ROOM = { 'Bedroom 1': 'Master bedroom', Bed1: 'Master bedroom', 'Bedroom 2': 'North bedroom', Bed2: 'North bedroom', 'Bedroom 3': 'West bedroom', Bed3: 'West bedroom',
  'Bedroom 4 / study': 'Study', 'Bath 1': 'Master bath', 'Bath 1 shower': 'Master shower', 'Bath 1 toilet': 'Master toilet', 'Bath 2': 'Hall bath', 'Closet 1': 'Master closet',
  'Hall 2': 'Bedroom hall', 'Hall 1': 'Hall by the living room', Hall: 'Hall by the living room', Living: 'Living room', Powder: 'Powder room', Linen: 'Linen closet',
  Entry: 'Entry / family', Family: 'Entry / family' };
const tag = (name, cls, text) => { const e = document.createElement(name); if (cls) e.className = cls; if (text !== undefined) e.textContent = text; return e; };

export function createBreakers({ data, equip, box, onChange, onOpen, onDevice }) {
  const panels = data.panels || {}, off = new Set(), byId = {}, feeds = {}, rows = {};
  const runs = (data.wiring || []).filter((r) => r.spaces);
  runs.forEach((r) => {
    const hex = new THREE.Color(circuitColour(data.wiring.indexOf(r), data.wiring.length));     // the x-ray's own colour for it
    byId[r.circuit] = { ...r, css: '#' + hex.getHexString(), ink: hex.getHSL({}).l > 0.5 ? '#111' : '#fff' };
    for (const d of r.devices || []) (feeds[d] ||= []).push(r.circuit);
  });
  const under = (id) => Object.keys(panels).find((k) => panels[k].feed === id);                 // the subpanel a breaker feeds
  const cut = (c) => { const f = panels[c.panel] && panels[c.panel].feed; return !!f && off.has(f); };     // on, but its panel has no power
  const dead = (id) => !!byId[id] && (off.has(id) || cut(byId[id]));
  const paint = (e, c) => { e.style.setProperty('--c', c.css); e.style.setProperty('--t', c.ink); };
  let sel = null, built = false, scroll, detail, count;

  function build() {
    built = true;
    const head = tag('header'), all = (text, fn) => { const b = tag('button', '', text); b.onclick = fn; return b; };
    const x = all('×', close); x.title = 'Close (Esc)'; x.setAttribute('aria-label', 'Close');
    head.append(tag('h2', '', 'Breaker panel'), all('All on', () => setOff([])), all('All off', () => setOff(Object.keys(byId))), x);
    scroll = tag('div', 'bscroll'); detail = tag('div', 'bdet');
    count = tag('p', 'help'); scroll.append(count);
    for (const [key, p] of Object.entries(panels)) {
      const mine = runs.filter((r) => r.panel === key), used = mine.reduce((n, r) => n + r.spaces.length, 0);
      const h = tag('h3', '', p.name); h.append(tag('span', '', `${p.main} A, ${used} of ${p.spaces} spaces used`));
      const grid = tag('div', 'bgrid'), taken = new Set(mine.flatMap((r) => r.spaces));
      const at = (e, n, col, span = 1) => { e.style.gridColumn = col; e.style.gridRow = `${Math.ceil(n / 2)} / span ${span}`; grid.append(e); };
      for (let n = 1; n <= p.spaces; n++) {
        at(tag('span', 'n', n), n, n % 2 ? 1 : 4);
        if (!taken.has(n)) at(tag('div', 'bk blank'), n, n % 2 ? 2 : 3);
      }
      for (const r of mine) at(breaker(byId[r.circuit]), r.spaces[0], r.spaces[0] % 2 ? 2 : 3, r.spaces.length);
      scroll.append(h, grid);
    }
    box.append(head, scroll, detail);
  }
  function breaker(c) {
    const e = tag('div', 'bk' + (c.spaces[0] % 2 ? '' : ' right')); paint(e, c);
    const sw = tag('button', 'sw'), hd = tag('span', 'hd'), more = tag('button', 'more', '›');
    hd.append(tag('i', '', c.amps)); sw.append(tag('span', 'tag', c.circuit), tag('span', 'nm', c.title), hd);
    sw.onclick = () => { flip(c.circuit); };
    more.title = `What ${c.circuit} feeds`; more.setAttribute('aria-label', more.title); more.onclick = () => select(c.circuit);
    e.append(sw, more); rows[c.circuit] = e;
    return e;
  }
  function flip(id) { if (off.has(id)) off.delete(id); else off.add(id); sel = id; changed(); }
  function setOff(ids) { off.clear(); for (const id of ids) if (byId[id]) off.add(id); changed(); }
  function only(id) {                                  // this one alone, with the feeder it needs and the subpanel it feeds
    const keep = new Set([id, panels[byId[id].panel].feed, ...runs.filter((r) => r.panel === under(id)).map((r) => r.circuit)]);
    setOff(Object.keys(byId).filter((k) => !keep.has(k)));
  }
  function changed() { sync(); onChange(); }
  function select(id) { sel = id; sync(); rows[id].scrollIntoView({ block: 'nearest' }); }

  function sync() {
    if (!built) return;
    for (const [id, e] of Object.entries(rows)) {
      const c = byId[id], sw = e.querySelector('.sw');
      e.classList.toggle('dead', dead(id)); e.classList.toggle('sel', id === sel);
      sw.setAttribute('aria-pressed', !off.has(id));
      sw.title = `${id}, ${c.title}: ${off.has(id) ? 'off, click to turn it on' : cut(c) ? 'no power, its feeder is off' : 'on, click to turn it off'}`;
    }
    const n = Object.keys(byId).filter(dead).length;
    count.textContent = (n ? `${n} of ${runs.length} off and hidden in the electric x-ray.` : 'Click a breaker to turn it off and hide it in the electric x-ray.') + ' The arrow lists what it feeds. Planned layout, not as built.';
    detail.hidden = !sel;
    if (sel) card(byId[sel]);
  }
  function card(c) {
    detail.replaceChildren(); paint(detail, c);
    const h = tag('h4'); h.append(tag('b', '', c.circuit), document.createTextNode(c.title));
    const state = off.has(c.circuit) ? 'Off' : cut(c) ? 'No power, its feeder is off' : 'On';
    const prot = c.protection && c.protection !== '-' ? `, ${c.protection}` : '';
    const row = tag('div', 'row'), b1 = tag('button', '', off.has(c.circuit) ? 'Turn on' : 'Turn off'), b2 = tag('button', '', 'Show only this');
    b1.onclick = () => flip(c.circuit); b2.onclick = () => only(c.circuit); row.append(b1, b2);
    detail.append(h, tag('p', '', `${state}. ${c.amps} A, ${c.poles === 2 ? '240 V' : '120 V'}${prot}, space ${c.spaces.join(' and ')}`), row);
    const dl = tag('dl'), rooms = new Map(), sub = under(c.circuit);
    for (const d of c.devices || []) {
      const it = equip.byId[d]; if (!it) continue;
      const room = ROOM[it.room] || it.room || 'House'; if (!rooms.has(room)) rooms.set(room, []); rooms.get(room).push(it);
    }
    for (const [room, list] of rooms) {
      const dd = tag('dd');
      for (const it of list) { const b = tag('button', '', it.name); b.title = 'Go to it'; b.onclick = () => onDevice(it); dd.append(b); }
      dl.append(tag('dt', '', room), dd);
    }
    if (sub) {
      const dd = tag('dd');
      for (const r of runs.filter((q) => q.panel === sub)) { const b = tag('button', '', `${r.circuit} ${r.title}`); b.onclick = () => select(r.circuit); dd.append(b); }
      dl.append(tag('dt', '', panels[sub].name), dd);
    }
    detail.append(dl);
  }

  function show(id) {
    if (!built) build();
    const was = !box.hidden;
    if (id) sel = id;
    box.hidden = false; document.body.classList.add('brk'); sync();
    if (!was) onOpen();
    if (id) rows[id].scrollIntoView({ block: 'center' });
  }
  function close() { box.hidden = true; document.body.classList.remove('brk'); }
  // On a thing's card: the breaker that feeds it. On a panel's card: a button that opens the panel.
  function addTo(body, it) {
    const ids = it.circuit && byId[it.circuit] ? [it.circuit] : feeds[it.id] || [], isPanel = Object.values(panels).some((p) => p.item === it.id);
    if (!ids.length && !isPanel) return;
    const p = tag('p', 'brk');
    for (const id of ids) {
      const c = byId[id], b = tag('button'), dot = tag('i'); dot.style.background = c.css;
      b.append(dot, `Breaker ${id}, ${c.amps} A${dead(id) ? ' (off)' : ''}`); b.title = c.title; b.onclick = () => show(id); p.append(b);
    }
    if (isPanel) { const b = tag('button', '', 'Open the breaker panel'); b.onclick = () => show(); p.append(b); }
    const h = body.querySelector('.model') || body.querySelector('h2'); h.after(p);
  }
  return { off, dead, setOff, show, close, addTo, toggle: () => (box.hidden ? show() : close()), get open() { return !box.hidden; }, any: runs.length > 0 };
}
