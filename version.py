"""App version, read by the window (update check, What's New) and by PokopiaEditor.spec (exe file version).

Bump this before building a release; the GitHub release tag should be v<VERSION>.
Rewrite WHATS_NEW for each release: it is shown once, the first time that version is opened.
WHATS_NEW_PAGE is the page its button opens (None for no button)."""
VERSION = (1, 11, 1)
VERSION_STR = '.'.join(map(str, VERSION))

WHATS_NEW = [
    ('1.11.1', 'Residents: accessory slots fit in one row (the fifth no longer covers the text below)'),
    ('Game 3.0.0', 'Saves of game 3.0.0 (Dazzling Decorations) open and save · 2.0.x saves still work'),
    ('Dazzling Decorations', 'Residents show their accessories · 25 more habitats to build · new items with icons and 3D models · '
                             'Drone camera and item-search upgrade on the Collection page'),
    ('Island Map fixes', 'Placed objects are solid in the game (you no longer walk through them; older ones are repaired) · '
                         'adding objects to an island with holes no longer crashes the game'),
    ('Paint blocks', 'Pick a colour under the block list · Repaint only: recolour blocks you already built · '
                     'Pick (I) takes the colour too'),
    ('More Island Map fixes', 'Undo and redo redraw the blocks they change · tool keys work after clicking a tool option · '
                              'painted blocks show their colour · wrong 3D models replaced'),
    ('Mods', 'Not updated for game 3.0.0 yet: they work on game 2.0.x only'),
]
WHATS_NEW_PAGE = None
