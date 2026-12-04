"""App version, read by the window (update check, What's New) and by PokopiaEditor.spec (exe file version).

Bump this before building a release; the GitHub release tag should be v<VERSION>.
Rewrite WHATS_NEW for each release: it is shown once, the first time that version is opened.
WHATS_NEW_PAGE is the page its button opens (None for no button)."""
VERSION = (1, 9, 2)
VERSION_STR = '.'.join(map(str, VERSION))

WHATS_NEW = [
    ('3D island view', 'Press 3 (or the 3D button) on the Island Map to see your island in 3D and build there: put '
                       'blocks on any face for walls, bridges and overhangs, dig tunnels, place objects in caves or on '
                       'platforms and drag them around. Sun shadows, moving water, any time of day. Placed objects '
                       "can show as the game's own 3D models, built once from your RomFS dump."),
    ('Play as Pokemon 1.7', 'While transformed you can open doors, use the crafting bench and boxes, open the bag and build. Also while flying. Headbutting a fruit tree drops its fruit.'),
    ('Swimming and diving', 'A Pokemon no longer gets stuck drowning, and Dive works while transformed: ZL dives, ZR rises. Tilt the stick all the way to fly or swim fast at once.'),
    ("Fixes", "Abilities no longer work only once, blocks place every time while flying, eyes no longer go blank while swimming, food you show a resident no longer stays in your hand, and items no longer stick to other players' faces in co-op. ZL + D-pad moves and rotates a held block or object."),
    ('Quests (experimental)', 'A new page under Tools shows where every quest stands and can finish one that is stuck, for example after Link Play.'),
    ('Unlimited Crafting Storage Range 1.1', 'Crafting stations also use your Portal Pods, at any distance.'),
    ('Reinstall the mods', 'The Mods page shows the mods as outdated: install them again. Everyone in a Link Play session needs Play as Pokemon 1.7.17.'),
]
WHATS_NEW_PAGE = 'Mods'
