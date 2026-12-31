"""App version, read by the window (update check, What's New) and by PokopiaEditor.spec (exe file version).

Bump this before building a release; the GitHub release tag should be v<VERSION>.
Rewrite WHATS_NEW for each release, with only that version's changes: it is shown once, the first time that version is
opened. A test keeps older versions out.
WHATS_NEW_PAGE is the page its button opens (None for no button)."""
VERSION = (1, 19, 1)
VERSION_STR = '.'.join(map(str, VERSION))

WHATS_NEW = [
    ('1.19.1: Safer shared files', 'Blueprints, layouts, pictures and saves from other people are checked more strictly'),
    ('1.19.1: Damaged files', 'A damaged layout no longer changes the island, and a damaged blueprint no longer hides the others'),
]
WHATS_NEW_PAGE = None
