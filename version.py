"""App version, read by the window (update check, What's New) and by PokopiaEditor.spec (exe file version).

Bump this before building a release; the GitHub release tag should be v<VERSION>.
Rewrite WHATS_NEW for each release: it is shown once, the first time that version is opened.
WHATS_NEW_PAGE is the page its button opens (None for no button)."""
VERSION = (1, 13, 1)
VERSION_STR = '.'.join(map(str, VERSION))

WHATS_NEW = [
    ('1.13.1: Habitat Dex', 'Habitat pages show their Pokémon instead of "?" · Unlock all fixes saves marked by earlier versions · '
                            'new Lock button takes Pokédex entries and habitats back to unknown'),
    ('1.13.1: Save folders', 'A save you open by hand opens at the next start too · saves you browse for stay in the list · '
                             'Remove from list hides saves you do not use · more Lichii and Eden save folders found'),
    ('1.13.1: Habitat needs', 'Island Map habitats use the game\'s own lists of what each one needs (46 corrected)'),
    ('1.13.1: Mac version', 'New, experimental: an app for Apple Silicon Macs on the release page'),
    ('1.13.1: Play as Pokemon 1.9.8', 'Sprint while flying and swimming too (left stick click) · '
                                      'Recompia: ZL + R3 in Magnet Rise form adjusts the attachment again (F3 opens the list)'),
    ('Update the mod', 'Emulator: press Update on the Mods page · Recompia: get the new .pkmod from the release page'),
    ('1.13.0: Moved and placed buildings work', 'Houses, machines, boxes and crops you move, copy or place on the Island Map work '
                                                'in the game · Repair fixes objects that earlier versions broke'),
    ('1.13.0: Island Map', 'New layout · find any object, block, habitat or resident (Ctrl+F) · replace blocks · '
                           'walkable areas and water sources'),
]
WHATS_NEW_PAGE = 'Collection'
