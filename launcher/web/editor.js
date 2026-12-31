// Pokopia Editor's page in the Recompia launcher. The launcher loads this file from the editor's own package, so page and
// backend (launcher/backend) are always of one version, and gives it `host`:
//   ui             the launcher's controls (src/ui/index.js)
//   t(text)        its translations, for words the editor's own files do not have
//   language       the language it shows, as a tag such as "pt-BR"
//   send(m)        a message to the backend
//   pickFolder()   asks for a folder; null when closed
// mount(root, host) returns { receive(buffer), focus(), dispose() }; receive takes every message of the backend.
import { page as advanced } from './advanced.js';
import { page as bag } from './bag.js';
import { page as collection } from './collection.js';
import { mark } from './icons.js';
import { changes, clicks, dialog, esc, morph } from './kit.js';
import { page as map } from './map.js';
import { readMessage } from './messages.js';
import { page as moves } from './moves.js';
import { page as overview } from './overview.js';
import { page as photos } from './photos.js';
import { page as quests } from './quests.js';
import { page as residents } from './residents.js';
import { page as wardrobe } from './wardrobe.js';

const PAGES = [overview, bag, map, residents, quests, collection, wardrobe, moves, photos, advanced];
/** Every text of the pages. The backend answers with them in the player's language (data/lang). */
export const TEXTS = [...new Set(['Undo', 'Redo', 'Save', 'Changes to be written', 'Back up and overwrite', 'Nothing has been changed.',
  'A full backup of the save folder is made before writing.', 'Reload from disk', 'Filter by name', ...PAGES.flatMap((p) => [p.name, ...p.texts])])];

export function mount(root, host) {
  const { ui, t } = host;
  let texts = {}, state = { edited: false, edits: 0 }, gone = false, now = null, asked = 0;
  const waiting = new Map();     // answers that are not here yet: id -> [done, failed]
  const made = new Map();        // pages opened so far: id -> { el, page }
  root.classList.add('pe');
  root.innerHTML = `<div class="pe-work" inert><nav class="pe-side"></nav><div class="pe-main"></div></div><div class="pe-said" role="status" hidden></div><div class="pe-cover" role="status"></div>`;
  const $ = (s) => root.querySelector(s);
  const work = $('.pe-work'), cover = $('.pe-cover');
  const T = (s) => texts[s] ?? s;

  // ---------------------------------------------------------------- the cover: nothing can be used before all of it is there
  function pause(text, part = null) {
    work.inert = true;
    cover.hidden = false;
    const pct = part == null ? null : Math.round(part * 100);
    morph(cover, `<div class="pe-load"><p>${esc(text)}</p>${ui.progress(pct, { label: text })}</div>`);
  }

  function goOn() {
    work.inert = false;
    cover.hidden = true;
  }

  /** Instead of the editor: why it cannot go on, with a button when it can be tried again. */
  function stop(text, again = null) {
    pause(text);
    cover.innerHTML = `<div class="pe-load"><p>${esc(text)}</p><div class="acts">${again ? ui.button(t('Try again'), { variant: 'primary', attrs: { 'data-again': true } }) : ''}
      ${ui.button(t('Close'), { attrs: { 'data-close': true } })}</div></div>`;
    cover.querySelector('[data-again]')?.addEventListener('click', again);
    cover.querySelector('[data-close]')?.addEventListener('click', () => { goOn(); show('overview'); });
  }

  // ---------------------------------------------------------------- questions to the backend
  function ask(what, args = {}) {
    return new Promise((done, failed) => { waiting.set(++asked, [done, failed]); host.send({ t: 'ask', id: asked, what, args }); });
  }

  /** Something that changes the save. Says what was done, or why it was not; every page then shows the new state. */
  async function change(what, args) {
    try {
      const r = await ask(what, args);
      state = r;
      if (r.said) say(r.said);
      for (const { page } of made.values()) page.changed?.();
      side();
      await made.get(now)?.page.refresh();
      return true;
    } catch (e) {
      ui.toast(e.message, 'error');
      await made.get(now)?.page.refresh();      // the control goes back to what the save says
      return false;
    }
  }

  /** What was done, for a moment at the bottom. One line that never takes a click, as edits follow each other quickly. */
  function say(text, wrong = false) {
    const line = $('.pe-said');
    line.classList.toggle('wrong', wrong);
    line.textContent = text;
    line.hidden = false;
    clearTimeout(say.timer);
    say.timer = setTimeout(() => { line.hidden = true; }, 2600);
  }

  const app = {
    say, ui, t, T, ask, pause, goOn, stop, unlocked: false, send: host.send, pickFolder: host.pickFolder,
    start: {},
    change,
    edit: (name, args = {}) => change('edit', { do: name, args }),
    undo: () => state.undo && change('undo'),
    redo: () => state.redo && change('redo'),
    save, open: show,
    state: () => state,
    picture: (path, cls = '') => (path ? `<img class="pe-pic ${cls}" src="${esc(new URL(path, import.meta.url).href)}" alt="" loading="lazy" decoding="async">` : `<i class="pe-pic none ${cls}"></i>`),
    /** Every item of the game version with its categories, and the paint colours: asked for once. */
    items: () => (app.itemList ??= ask('items').then((d) => ({ ...d, byId: new Map(d.items.map((i) => [i.id, i])) }))),
    itemPicture: (i, cls = '') => (i?.thumb ? `<img class="pe-pic ${cls}" src="${i.thumb}" alt="">` : i?.picture ? app.picture(i.picture, cls) : `<i class="pe-pic none glyph ${cls}">${esc(i?.glyph ?? '')}</i>`),
    date: (iso, time = false) => (iso ? new Date(iso).toLocaleDateString(host.language, { day: 'numeric', month: 'short', year: 'numeric', ...(time ? { hour: '2-digit', minute: '2-digit' } : {}) }) : ''),
    sort: (list, by = (x) => x.name) => { const c = new Intl.Collator(host.language); return [...list].sort((a, b) => c.compare(by(a), by(b))); },
    number: (n) => n.toLocaleString(host.language),
    /** A button of the editor: `act` names what it does (clicks in kit.js). Every edit can be undone, so no click has to be slowed down. */
    button: (label, act, o = {}) => ui.button(label, { ...o, attrs: { 'data-act': act, 'data-any-click': true, ...o.attrs } }),
    toggle: (id, on, label, act, attrs = {}, more = {}) => ui.toggleSwitch(id, on, { label, ...more, attrs: { 'data-act': act, 'data-any-click': true, ...attrs } }),
  };

  // ---------------------------------------------------------------- saving
  async function save() {
    if (!state.edited) return;
    const { lines } = await ask('review');
    const yes = await dialog({
      title: T('Changes to be written'), wide: true,
      body: `<p>${esc(T('A full backup of the save folder is made before writing.'))}</p>${changes(lines, T('Nothing has been changed.'))}`,
      answers: [['', t('Cancel'), 'quiet'], ['ok', T('Back up and overwrite'), 'primary']],
      ready: (d) => d.querySelector('[data-answer="ok"]').focus(),
    });
    if (!yes) return;
    pause(T('Save'));
    await change('save');
    goOn();
  }

  // ---------------------------------------------------------------- pages
  function side() {
    const entry = (p) => `<button type="button" data-act="page" data-any-click data-key="${p.id}" data-page="${p.id}" title="${esc(T(p.name))}" ${p.id === now ? 'aria-current="page"' : ''}>
      ${mark(p.icon) || ui.icon(p.icon)}<span>${esc(T(p.name))}</span></button>`;
    const history = (what, name, key) => ui.iconButton('rotate-ccw', state[what] ? `${T(name)}: ${state[what]} (${key})` : T(name), { disabled: !state[what], attrs: { 'data-act': what, 'data-any-click': true, 'data-key': what } });
    morph($('.pe-side'), `<div class="pe-nav">${PAGES.map(entry).join('')}</div><div class="pe-history">${history('undo', 'Undo', 'Ctrl+Z')}${history('redo', 'Redo', 'Ctrl+Y')}</div>
      ${app.button(T('Save'), 'save', { variant: 'primary', icon: 'save', disabled: !state.edited, attrs: { title: `${T('Save')} (Ctrl+S)`, 'data-key': 'save' } })}`);
  }

  async function show(id) {
    if (gone) return;
    if (now !== id) made.get(now)?.page.hide?.();
    now = id;
    side();
    for (const [k, { el }] of made) el.hidden = k !== id;
    if (!made.has(id)) {
      const el = document.createElement('section');
      el.className = `pe-page pe-at-${id}`;
      $('.pe-main').append(el);
      made.set(id, { el, page: PAGES.find((p) => p.id === id).mount(el, app) });
    }
    try { await made.get(id).page.refresh(); } catch (e) { console.error('save editor page', id, e); ui.toast(e.message, 'error'); }
  }

  clicks($('.pe-side'), { page: (b) => show(b.dataset.page), undo: () => app.undo(), redo: () => app.redo(), save });

  function keys(e) {
    if (gone || work.inert || !(e.ctrlKey || e.metaKey) || e.altKey || document.querySelector('dialog[open]')) return;
    const typing = e.target.matches?.('input:not([type="range"]), textarea'), k = e.key.toLowerCase();
    if (k === 's') save();
    else if (k === 'z' && !typing) (e.shiftKey ? app.redo : app.undo)();
    else if (k === 'y' && !typing) app.redo();
    else if (k === 'f' && root.querySelector('.pe-page:not([hidden]) .search input')) root.querySelector('.pe-page:not([hidden]) .search input').focus();
    else return;
    e.preventDefault();
    e.stopPropagation();
  }
  document.addEventListener('keydown', keys, true);

  // ---------------------------------------------------------------- the backend
  function receive(buffer) {
    const m = readMessage(buffer);
    if (!m || gone) return;
    if (m.t === 'start') {
      texts = m.texts;
      app.start = m;
      ask('state').then((s) => { state = s; goOn(); return show('overview'); });
    } else if (m.t === 'answer') {
      const [done, failed] = waiting.get(m.id) ?? [];
      waiting.delete(m.id);
      if (m.error != null) failed?.(new Error(m.error));
      else done?.(m.data);
    } else if (m.t === 'state') {      // an edit on the map
      state = { ...state, ...m };
      side();
    } else made.get('map')?.page.receive(m);
  }

  pause(t('Starting the save editor'));
  host.send({ t: 'hello', texts: TEXTS });
  return {
    receive,
    focus: () => root.querySelector('.pe-side [aria-current]')?.focus({ preventScroll: true }),
    dispose() {
      gone = true;
      clearTimeout(say.timer);
      document.removeEventListener('keydown', keys, true);
      document.querySelectorAll('dialog.pe-dlg').forEach((d) => d.close(''));
      for (const { page } of made.values()) page.dispose?.();
      root.classList.remove('pe');
      root.innerHTML = '';
    },
  };
}
