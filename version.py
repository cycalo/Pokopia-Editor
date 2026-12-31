"""App version, read by the window (update check, What's New) and by PokopiaEditor.spec (exe file version).

Bump this before building a release; the GitHub release tag should be v<VERSION>.
Rewrite WHATS_NEW for each release, with only that version's changes: it is shown once, the first time that version is
opened. A test keeps older versions out.
WHATS_NEW_PAGE is the page its button opens (None for no button)."""
VERSION = (1, 19, 0)
VERSION_STR = '.'.join(map(str, VERSION))

WHATS_NEW = [
    ('1.19.0: Your own pictures', 'Photos > Add pictures: put them into the in-game album, then show them on a photo frame or television'),
    ('1.19.0: Any shape', 'Crop a picture to 16:9 or give it black borders. The album takes 200 photos in game version 3.0.0, 80 in 2.0.x'),
    ('1.19.0: Recompia launcher', 'Its editor can add pictures too'),
]
WHATS_NEW_PAGE = 'Photos'
