import { clicks, dialog, esc, morph } from './kit.js';

const TYPES = '.jpg,.jpeg,.png,.webp,.bmp,.gif,.tif,.tiff';     // PICTURES in pokopia_photos.py

/** The bytes of a file as base64. */
const read = (file) => new Promise((done, failed) => {
  const r = new FileReader();
  r.onload = () => done(r.result.slice(r.result.indexOf(',') + 1));
  r.onerror = () => failed(r.error);
  r.readAsDataURL(file);
});

export const page = {
  id: 'photos', name: 'Photos', icon: 'image',
  texts: ['Reading the photo album…', 'The album is empty.', 'Export this photo…', 'Export all…', 'Previous (←)', 'Next (→)', 'Folder to export photos into',
    'Exports are the original 1920 × 1080 JPEG files, not re-compressed.', 'Add pictures…', 'Add pictures', 'Put your own pictures into the in-game album',
    'Photos in the game are wide (16:9). How should pictures of another shape fit?', 'Crop to fill', 'Black borders',
    'In the game, inspect a photo frame or television to show them', 'The album has room for {0} more'],
  mount(root, app) {
    const { ui, T } = app;
    let small = null, old = true, room = 0, at = 0;
    async function show(n) {
      at = Math.max(0, Math.min(small.length - 1, n));
      const mine = at;
      root.querySelectorAll('.pe-film [data-n]').forEach((b, i) => b.setAttribute('aria-pressed', String(i === at)));
      root.querySelector(`.pe-film [data-n="${at}"]`)?.scrollIntoView({ block: 'nearest' });
      root.querySelector('.pe-photo-n').textContent = `${at + 1} / ${small.length}`;
      root.querySelector('[data-act="prev"]').disabled = at === 0;
      root.querySelector('[data-act="next"]').disabled = at === small.length - 1;
      const { photo } = await app.ask('photo', { n: at });
      if (mine === at) root.querySelector('.pe-photo').src = photo;
    }
    async function save(n) {
      const folder = await app.pickFolder(T('Folder to export photos into'));
      if (!folder) return;
      try { ui.toast((await app.ask('export_photos', { folder, n })).said, 'ok'); } catch (e) { ui.toast(e.message, 'error'); }
    }
    /** The files go to the backend one by one; there they become one edit. */
    async function add(files) {
      if (!files.length) return;
      if (files.length > room) { ui.toast(T('The album has room for {0} more').replace('{0}', room), 'error'); return; }
      let wide = true;
      app.pause(T('Add pictures'), 0);
      try {
        for (const [n, f] of files.entries()) {
          wide = (await app.ask('picture_in', { name: f.name, data: await read(f), first: n === 0 })).wide && wide;
          app.pause(T('Add pictures'), (n + 1) / files.length);
        }
      } catch (e) { ui.toast(e.message, 'error'); return; } finally { app.goOn(); }
      const fit = wide ? 'crop' : await dialog({
        title: T('Add pictures'), body: `<p>${esc(T('Photos in the game are wide (16:9). How should pictures of another shape fit?'))}</p>`,
        answers: [['', app.t('Cancel'), 'quiet'], ['pad', T('Black borders')], ['crop', T('Crop to fill'), 'primary']],
      });
      if (!fit) return;
      at = Infinity;        // the newest is shown
      app.pause(T('Add pictures'));
      await app.change('add_pictures', { crop: fit === 'crop' });
      app.goOn();
    }
    function pick() {
      const i = document.createElement('input');
      Object.assign(i, { type: 'file', multiple: true, accept: TYPES });
      i.addEventListener('change', () => add([...i.files]));
      i.click();
    }
    clicks(root, { add: pick, photo: (b) => show(+b.dataset.n), prev: () => show(at - 1), next: () => show(at + 1), one: () => save(at), all: () => save(null) });
    root.addEventListener('keydown', (e) => {
      const step = { ArrowLeft: -1, ArrowRight: 1 }[e.key];
      if (!step || !small?.length) return;
      e.preventDefault();
      e.stopPropagation();
      show(at + step);
    });
    return {
      async refresh() {
        if (!old) return;
        old = false;
        if (!small) morph(root, `<p class="pe-empty">${esc(T('Reading the photo album…'))}</p>`);
        ({ photos: small, room } = await app.ask('photos'));
        const button = app.button(T('Add pictures…'), 'add', { variant: 'primary', icon: 'plus', disabled: !room, attrs: { title: T('Put your own pictures into the in-game album') } });
        if (!small.length) { morph(root, `<div class="pe-empty"><p>${esc(T('The album is empty.'))}</p>${button}</div>`); return; }
        morph(root, `<div class="pe-split"><section class="pe-film">${button}${small.map((s, n) => `<button type="button" data-act="photo" data-any-click data-n="${n}" aria-label="${n + 1}"><img src="${s}" alt=""></button>`).join('')}</section>
          <section class="pe-card pe-viewer"><div class="pe-card-head"><h3 class="pe-photo-n"></h3>${ui.iconButton('chevron-left', T('Previous (←)'), { attrs: { 'data-act': 'prev', 'data-any-click': true } })}
            ${ui.iconButton('chevron-right', T('Next (→)'), { attrs: { 'data-act': 'next', 'data-any-click': true } })}${app.button(T('Export this photo…'), 'one', { icon: 'download' })}${app.button(T('Export all…'), 'all')}</div>
            <img class="pe-photo" alt=""><p>${esc(T('In the game, inspect a photo frame or television to show them'))}<br>${esc(T('Exports are the original 1920 × 1080 JPEG files, not re-compressed.'))}</p></section></div>`);
        await show(at);
      },
      changed() { old = true; },
    };
  },
};
