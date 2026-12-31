"""The open save and what the page asks of it. Slow work runs in one worker thread; only the newest request counts."""
import base64
import json
import os
import shutil
import threading
import traceback

import pages
import pokopia_extras as px
import pokopia_island as pi
import pokopia_photos as pp
import pokopia_save as ps
import scene
import tools
from gui import i18n
from gui import models3d as md
from gui.i18n import tr


BACKUPS = 5          # copies kept of the save as it was before each saving
THUMB = (240, 135)


def _text(s):
    """A text of the page in the player's language. Some are translated for the editor's captions in capitals only."""
    t = tr(s)
    return t[:1] + t[1:].lower() if len(t) > 3 and t.isupper() and not s.isupper() else t


class Session:
    def __init__(self, wire, save, state, romfs):
        self.wire, self.romfs, self.state = wire, romfs, state
        self.album = None
        self.incoming = []      # pictures on their way into the album: (name, picture)
        self.save = ps.SaveFolder(save)
        self.files = self.save.stage_files()
        self.prefs_path = os.path.join(state, 'launcher.json')
        self.prefs = self._read_prefs()
        self.newest = 0             # number of the scene the page wants
        self.shown = None           # (island, zone) it has or is getting
        self.tools = tools.Tools(self)
        self.told = None            # the undo state the page knows
        self.labels = None          # the names on the map it has
        self.job = None             # a request that waits for the worker
        self.lid_y = None           # a lid height that waits
        self.wake = threading.Condition()
        self.closing = False
        self.worker = threading.Thread(target=self._work, daemon=True)
        self.worker.start()

    # ---------------------------------------------------------------- settings of this version
    def _read_prefs(self):
        try:
            with open(self.prefs_path, encoding='utf-8') as f:
                p = json.load(f)
            return p if isinstance(p, dict) else {}
        except (OSError, ValueError):
            return {}

    def _keep(self, **new):
        self.prefs.update(new)
        try:
            with open(self.prefs_path + '.new', 'w', encoding='utf-8') as f:
                json.dump(self.prefs, f)
            os.replace(self.prefs_path + '.new', self.prefs_path)
        except OSError as e:
            print('settings not kept:', e)

    # ---------------------------------------------------------------- from the page
    def on(self, m):
        handler = getattr(self, 'on_' + str(m.get('t')), None)
        if handler is None:
            return print('unknown message:', m.get('t'))
        handler(m)

    def on_hello(self, m):
        """The page is there: its texts in the player's language, and the islands of the save."""
        areas = [{'id': n, 'name': tr(ps.name_of(ps.AREA_NAMES, n, 'Area'))} for n in self.files]
        last = self.prefs.get('area')
        self.wire.message(t='start', language=i18n.LANG, texts={s: _text(s) for s in m.get('texts', []) if isinstance(s, str)},
                          areas=areas, area=last if last in self.files else next(iter(self.files), None),
                          view=self.prefs.get('view') or {})

    def on_ask(self, m):
        """{id, what, args}: answered with {id, data} or {id, error}. Edits, undo and saving come this way too."""
        n, what, args = m['id'], m['what'], m.get('args') or {}
        try:
            data = getattr(self, 'do_' + what)(args) if hasattr(self, 'do_' + what) else pages.PAGES[what](self.save, args)
        except (ValueError, ps.FormatError, OSError) as e:
            return self.wire.message(t='answer', id=n, error=tr(str(e) or type(e).__name__))
        except Exception as e:      # a mistake of the editor: the page must not wait for ever
            traceback.print_exc()
            return self.wire.message(t='answer', id=n, error=f'{type(e).__name__}: {e}')
        self.wire.message(t='answer', id=n, data=data)

    # ---------------------------------------------------------------- edits, undo, saving
    def state_now(self, **more):
        """What the bar at the top shows; tells the launcher too, which asks before it closes an edited save."""
        s = self.save
        undo, redo = s.next_undo(), s.next_redo()
        self.told = self._steps()
        self.wire.message(t='edited', edited=bool(s.edited))
        return {'edited': bool(s.edited), 'edits': len(s.history()), 'undo': tr(undo) if undo else None,
                'redo': tr(redo) if redo else None, **more}

    def _steps(self):
        s = self.save
        return bool(s.edited), len(s.order), s.next_undo(), s.next_redo()

    def do_state(self, a):
        return self.state_now()

    def do_edit(self, a):
        label = pages.run(self.save, a['do'], a.get('args') or {})
        self.push_map()
        return self.state_now(said=tr(label) if label else None)

    def do_undo(self, a):
        r = self.save.undo()
        self._island_changed(r and r[0])
        return self.state_now(said=tr(f'Undone: {r[1]}') if r else None, part=r and r[0])

    def do_redo(self, a):
        r = self.save.redo()
        self._island_changed(r and r[0])
        return self.state_now(said=tr(f'Redone: {r[1]}') if r else None, part=r and r[0])

    def do_save(self, a):
        """Writes the edits into the save, after a copy of it as it was."""
        if not self.save.edited:
            raise ValueError('Nothing to save.')
        root, islands = os.path.join(self.state, 'backups'), self.save.edited_islands()
        self.save.write(in_place=True, backup_root=root)
        for old in sorted(os.listdir(root))[:-BACKUPS]:
            shutil.rmtree(os.path.join(root, old), ignore_errors=True)
        for isl in islands:
            isl.written()
        self._open_again()
        return self.state_now(said=tr('Saved and verified.'))

    def do_reload(self, a):
        """Reads the save from the disk again; unsaved edits are lost (the page asks first)."""
        self._open_again()
        return self.state_now()

    def _open_again(self):
        fresh = ps.SaveFolder(self.save.folder)
        fresh.islands = {k: i for k, i in self.save.islands.items() if not i.edited and not i.changed_on_disk()}
        self.save, self.album = fresh, None
        if self.shown and self.shown[0] not in fresh.islands.values():
            self.tools.goto = {'open': True}
        self.push_map()

    # ---------------------------------------------------------------- the map's tools
    def _on_map(self):
        """Whether the page has an island its tools can work on."""
        return self.tools.view_data is not None and self.shown is not None and self.job is None and self.tools.isl() is self.shown[0]

    def _island_changed(self, part):
        """Undo or redo changed the common save ('c') or an island."""
        if self._on_map() and part == self.tools.area:
            self.tools.after_edit()
        self.push_map()

    def push_map(self, **more):
        """Sends the page's map what is different now."""
        if not self._on_map():
            return
        n = self.newest
        bufs, m = self.tools.reply()
        steps = self._steps()
        if steps != self.told or 'edited' in m:
            names, pics = scene.labels(self.save.common, self.tools.area, *self.shown)
            if (names, pics) != self.labels:
                self.labels = names, pics
                m['labels'], bufs['portraits'] = names, pics
            if steps != self.told:
                self.wire.message(t='state', **self.state_now())
        for name, data in bufs.items():
            self.wire.data(n, name, data)
        self.wire.message(t='map', scene=n, **m, **more)

    def _tool(self, work):
        """One thing done with the tools; an edit that cannot be made is taken back and said."""
        try:
            work()
        except Exception as e:          # whatever it is: nothing half done may stay on the island
            isl = self.tools.isl()
            if isl is not None:
                isl.rollback()
                self.tools.after_edit()
            self.tools.drag = None
            if not isinstance(e, (ValueError, ps.FormatError, OSError)):
                traceback.print_exc()
            self.tools.say(str(e) or type(e).__name__, 'err')

    def on_point(self, m):
        """{scene, n, kind, ray, shift, ctrl, distance, looking}: the pointer over the map; answered with 'map' and n."""
        if int(m['scene']) != self.newest or not self._on_map():
            return
        t = self.tools
        t.distance = float(m.get('distance') or 100)
        self._look(m)
        try:
            ray = t.to_world(m['ray']) if m.get('ray') else None
            self._tool(lambda: t.point(m['kind'], ray, bool(m.get('shift')), bool(m.get('ctrl'))))
        finally:
            self.push_map(n=m.get('n'))         # the page sends nothing more before this one is answered

    def _look(self, m):
        """Where the camera looks, in world cells: Find starts there."""
        if m.get('looking') and self.tools.zone:
            ox, oz = self.tools.zone.box[:2]
            self.tools.looking = m['looking'][0] + ox, m['looking'][1] + oz

    def beside(self, tag, bufs):
        """Data that belongs to the answer to a question of the map page, which gave it this tag; sent before the answer."""
        for name, data in bufs.items():
            self.wire.data(self.newest, f'beside {int(tag)} {name}', data)

    def do_map(self, a):
        """{act or get, ...}: a button of the map's panels, or a list for one of them."""
        if not self._on_map():
            raise ValueError('Open an island first.')
        t = self.tools
        self._look(a)
        if a.get('get'):
            return getattr(t, 'get_' + a['get'])(a)
        self._tool(lambda: getattr(t, 'act_' + a['act'])(a))
        self._tool(t.look_again)
        self.push_map()
        return {}

    # ---------------------------------------------------------------- bag presets, kept as files of the editor
    def _kept(self, folder, name=None):
        """The folder of kept files, or the path of the one called `name`."""
        d = os.path.join(self.state, folder)
        os.makedirs(d, exist_ok=True)
        if name is None:
            return d
        name = ''.join(c for c in str(name) if c.isprintable() and c not in '<>:"/\\|?*').strip(' .')[:60]
        if not name:
            raise ValueError('Give it a name first.')
        return os.path.join(d, name + '.json')

    def do_presets(self, a):
        out = []
        for f in sorted(os.listdir(self._kept('presets')), key=str.lower):
            try:
                with open(os.path.join(self._kept('presets'), f), encoding='utf-8') as fh:
                    entries = json.load(fh)
                if isinstance(entries, list):
                    out.append({'name': os.path.splitext(f)[0], 'entries': entries})
            except (OSError, ValueError):
                continue
        return {'presets': out}

    def do_keep_preset(self, a):
        """{name, folder or None}: the bag as it is now, among the kept presets or into a folder of the player."""
        path = self._kept('presets', a['name'])
        if a.get('folder'):
            path = os.path.join(a['folder'], os.path.basename(path))
        with open(path + '.new', 'w', encoding='utf-8') as f:
            json.dump(self.save.common.export_bag(), f, indent=1, ensure_ascii=False)
        os.replace(path + '.new', path)
        return {'said': tr(f'Preset saved: {path if a.get("folder") else os.path.splitext(os.path.basename(path))[0]}')}

    def do_drop_preset(self, a):
        os.remove(self._kept('presets', a['name']))
        return {}

    # ---------------------------------------------------------------- photos
    def _photos(self):
        if self.album is None:
            path = self.save.photo_file()
            self.album = px.PhotoAlbum(path) if path else ()
            self.save.album = self.album if path else None
        return self.album

    @staticmethod
    def _jpeg(data):
        return 'data:image/jpeg;base64,' + base64.b64encode(data).decode('ascii')

    def do_photos(self, a):
        import io
        album = self._photos()
        if album == ():
            return {'photos': [], 'room': 0}
        for i, p in enumerate(album.items):
            if p.thumb is None:
                im = album.image(i)
                im.draft('RGB', (THUMB[0] * 2, THUMB[1] * 2))
                im = im.convert('RGB')
                im.thumbnail(THUMB)
                f = io.BytesIO()
                im.save(f, 'JPEG', quality=82)
                p.thumb = self._jpeg(f.getvalue())
        return {'photos': [p.thumb for p in album.items], 'room': album.room or 0}

    def do_picture_in(self, a):
        """{name, data (base64), first}: one picture file of the player's, kept until add_pictures. Says whether it is wide."""
        if a.get('first'):
            self.incoming = []
        im = pp.open_picture(a['name'], base64.b64decode(a['data']))
        self.incoming.append((a['name'], im))
        return {'wide': pp.is_wide(im)}

    def do_add_pictures(self, a):
        """{crop}: the pictures sent before go into the album, as one step."""
        new, self.incoming = self.incoming, []
        album = self._photos()
        if not new or album == ():
            return self.state_now()
        label = album.label([name for name, _ in new])
        album.add([pp.to_photo(im, a.get('crop', True)) for _, im in new], label)
        self.save.note_commit('p')
        return self.state_now(said=tr(label))

    def do_photo(self, a):
        return {'photo': self._jpeg(self._photos().photos[a['n']])}

    def do_export_photos(self, a):
        """{folder, n or None for all}"""
        files = self._photos().export(a['folder'], None if a.get('n') is None else [a['n']])
        n = len(files)
        return {'said': tr(f'{n} photo{"s" if n != 1 else ""} exported to {a['folder']}')}

    # ---------------------------------------------------------------- the island map
    def on_open(self, m):
        """{scene, area, zone, models}: send this area. The page waits until 'scene' or 'scene_failed' comes."""
        with self.wake:
            self.newest = int(m['scene'])
            self.job, self.lid_y = m, None
            self.wake.notify()

    def on_lid(self, m):
        """{scene, y}: the lid for looking inside at this height; of several in a row only the last counts."""
        with self.wake:
            if int(m['scene']) == self.newest:
                self.lid_y = int(m['y'])
                self.wake.notify()

    def on_view(self, m):
        """The page's view options, kept for the next time."""
        if isinstance(m.get('view'), dict):
            self._keep(view=m['view'])

    def close(self):
        with self.wake:
            self.closing, self.newest = True, -1
            self.wake.notify()

    # ---------------------------------------------------------------- the worker
    def _work(self):
        while True:
            with self.wake:
                while not (self.closing or self.job or self.lid_y is not None):
                    self.wake.wait()
                if self.closing:
                    return
                job, y = self.job, self.lid_y
                self.job, self.lid_y = None, None
            n = int(job['scene']) if job else self.newest
            try:
                if job:
                    self._scene(n, job)
                if y is not None and self.shown:
                    data, w, d = scene.lid(*self.shown, y)
                    self.wire.data(n, f'lid {y} {w} {d}', data)
            except scene.Stopped:
                pass
            except Exception as e:      # say it in the page; the editor goes on
                traceback.print_exc()
                if job and n == self.newest:
                    self.shown = None
                    self.wire.message(t='scene_failed', scene=n, text=tr(f'Cannot read this island:\n{e}'))

    def _check(self, n):
        if n != self.newest:
            raise scene.Stopped

    def _say(self, n, text, part):
        """How far it is, 0..1; None: not known."""
        self._check(n)
        self.wire.message(t='loading', scene=n, text=tr(text), part=part)

    def _scene(self, n, m):
        area = int(m['area'])
        isl = self.save.islands.get(area)
        if isl is None:
            import pokopia_island as pi
            self._say(n, f'Reading {ps.name_of(ps.AREA_NAMES, area, "the island")}…', None)
            isl = pi.load(self.files[area], area)
            # one island takes about 140 MB: besides the edited ones only the last one stays
            for old in [k for k, i in self.save.islands.items() if not (i.edited or i.can_redo)][:-1]:
                del self.save.islands[old]
            self.save.islands[area] = isl
        zones = isl.zones
        zone = zones[m['zone']] if isinstance(m.get('zone'), int) and 0 <= m['zone'] < len(zones) else zones[0]
        self.shown = (isl, zone)
        lib, problem = self._models(n) if m.get('models', True) else (None, None)
        last = [-1]

        def step(f):
            self._check(n)
            if int(f * 20) != last[0]:
                last[0] = int(f * 20)
                self._say(n, 'Building the 3D view…', f)
        shown = scene.Scene(isl, zone, lib)
        bufs, info = shown.all(step)
        names, bufs['portraits'] = scene.labels(self.save.common, area, isl, zone)
        for name, data in bufs.items():
            self._check(n)
            self.wire.data(n, name, data)
        self.labels = names, bufs['portraits']
        self._keep(area=area)
        self.tools.show(shown, area)
        self.wire.message(t='scene', scene=n, area=area, zone=zones.index(zone), problem=problem, labels=names,
                          zones=[{'name': tr(z.title), 'note': tr(z.note)} for z in zones], **info)

    def _models(self, n):
        """(model library or None, what went wrong or None): built from the player's game files the first time and when they
        changed. The page waits for it."""
        import pokopia_models as pm
        romfs, problem = pm.normalize(self.romfs), None
        if romfs and (not md.built() or md.stale(romfs)):
            def progress(f, text):
                self._say(n, f'Building game models  ·  {int(f * 100)}%', f)
            try:
                pm.build(romfs, md.models_dir(), progress, lambda: n != self.newest)
                md.reset()
            except (pm.Cancelled, scene.Stopped):
                raise scene.Stopped from None
            except Exception as e:      # a full disk, a damaged file: the objects show as icons and boxes
                traceback.print_exc()
                problem = tr(f'Could not build the game models: {e}')
        if md.loaded() is None:
            self._say(n, 'Loading game models…', None)
        lib = md.library()
        if lib is None and not problem:
            problem = tr(f'Could not build the game models: {md.error() or "no game files"}')
        return lib, problem
