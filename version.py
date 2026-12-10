"""App version, read by the window (update check, What's New) and by PokopiaEditor.spec (exe file version).

Bump this before building a release; the GitHub release tag should be v<VERSION>.
Rewrite WHATS_NEW for each release: it is shown once, the first time that version is opened.
WHATS_NEW_PAGE is the page its button opens (None for no button)."""
VERSION = (1, 10, 3)
VERSION_STR = '.'.join(map(str, VERSION))

WHATS_NEW = [
    ('Paint blocks', 'Pick a colour under the block list · Repaint only: recolour blocks you already built · '
                     'Pick (I) takes the colour too'),
    ('Island Map fixes', 'Undo and redo redraw the blocks they change · tool keys work after clicking a tool option · '
                         'painted blocks show their colour · hover names the paint · wrong 3D models replaced'),
    ('Play as Pokemon 1.7.19', 'After an elevator ride as a Pokémon you can talk to residents again · no invisible floor when jumping'),
    ('1.10.1', 'Recompia saves and game files are found in any install folder'),
    ('Play as Pokemon 1.7.18', 'F4 transforms and turns back (Recompia) · Bubbly Basin Pokémon use their abilities · '
                               'Lanturn: Generate and Water · jumping while swimming forward fixed · Cramorant by default'),
    ('3D island view', 'Press 3 on the Island Map · build walls, bridges and tunnels in 3D · place and drag objects · '
                       "see the game's own 3D models"),
    ('New layout', 'Pages grouped as Save · Player · Island · Extras · Item Catalog is part of the Bag · '
                   'new Settings page and Save menu'),
    ('Island Map', 'Right-click an object: Grab or Copy · save and load whole-island layouts · dye furniture'),
    ('Play as Pokemon 1.7', 'Doors, crafting, boxes, the bag and building work while transformed, also while flying · '
                            'headbutt fruit trees · swim, dive and jump out of the water'),
    ('Unlimited Crafting Storage Range 1.1', 'Portal Pods count too, at any distance'),
    ('Quests (experimental)', 'New page under Island · finish a quest that is stuck, for example after Link Play'),
    ('Reinstall the mods', 'The Mods page shows them as outdated · everyone in Link Play needs Play as Pokemon 1.7.18'),
]
WHATS_NEW_PAGE = 'Mods'
