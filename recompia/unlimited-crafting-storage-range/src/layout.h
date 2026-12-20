/* Where things are in the game, per game version (1.2.0). X(name, 2.0.1, 3.0.0), from main for code and globals. 3.0.0 was lined up
 * with 2.0.1 on 2026-12-12 (Recompia's tools/version_map, then read off the matched functions' instructions). Set once by
 * layout_set(), before any hook. */
#pragma once

#define UCSR_LAYOUT(X) \
    X(G_HOLDER,        0x3561928, 0x36E3E70)  /* u64: player holder */ \
    X(H_PLAYER,        0x30,      0x38)       /* holder + this: the player, + 8 the second one */ \
    X(G_SAVE,          0x3483B60, 0x35FA568)  /* GOT: pointer to the save-data root pointer */ \
    X(G_MGR,           0x35616F0, 0x36E3C30)  /* u64: gimmick manager */ \
    X(GIMMICK_MAP,     0x46D0,    0x4720)     /* manager + this: std::map position -> gimmick */ \
    X(VF_KIND,         0x270,     0x288)      /* a gimmick's vfunc: its storage kind */ \
    X(T_SIZE,          0x280BAF0, 0x29531B0)  /* u16[kind]: slots per storage instance (the kinds 0..30 are the same in both) */ \
    X(T_BASE,          0x280BB2E, 0x29531F8)  /* u16[kind]: first slot of the kind */ \
    X(T_NINST,         0x280BB6C, 0x2953240)  /* u16[kind]: registry entries per kind */ \
    X(T_REGBASE,       0x280BBAA, 0x2953288)  /* u16[kind]: first registry entry of the kind */ \
    X(REGISTRY,        0xA0EE28,  0xA310E8)   /* save + this: placed-container registry, 16 bytes each (+8 x,y,z u16, +0xE bit0 placed) */ \
    X(LIST,            0xAABC,    0xB94C)     /* player + this: the station's box list */ \
    X(SCRATCH,         0x3D14E00, 0x3E9DE00)  /* past the end of bss, in its last page: the original range functions write here */ \
    X(F_IS_GUEST,      0x207D4,   0x20F34) \
    X(F_PLAYER_BY_IDX, 0x2815C4,  0x2A85E0) \
    X(F_ADD_BOX,       0x7526C0,  0x7DA360)   /* (station, gimmick, w2 flag, w3 player): adds one storage gimmick to the list */ \
    /* 1.3.0, cooking */ \
    X(POOL,            0x13D4920, 0x1401DF0)  /* save + this: the holder of the bags and the storage slots */ \
    X(G_TABLES,        0x35618F0, 0x36E3E38)  /* u64: the data table manager */ \
    X(TABLE_N,         0x2B70,    0x2E50)     /* manager + this: how many tables */ \
    X(TABLE_ITEM,      0x648,     0x708)      /* manager + this: the item table */ \
    X(ITEM_FLAGS,      0x41,      0x35)       /* item record + this: u16 flags, bit 2 = a cooking ingredient */ \
    X(ITEM_MAX,        0x11F7,    0x176F)     /* the last item ID */ \
    X(G_HEAP,          0x3483D58, 0x35FA780)  /* GOT: pointer to the game's memory manager */ \
    X(F_ALLOC,         0x1121EE8, 0x1267D68)  /* (manager, pool, size, align, tag) */ \
    X(F_SLOT_RANGE,    0x5B1C84,  0x61A9C4)   /* range_count's function: (holder, kind, index, w3, *start, *count) -> slot array */ \
    X(F_BAG,           0x2ECC04,  0x31B964)   /* (player 0 or 1, 0, 0, 0) -> its bag, 130 slots */ \
    X(F_IS_VISITOR,    0x376C4,   0x39F44)    /* 1: a guest in Link Play */ \
    X(USE_SLOT,        0x13E0990, 0x140DE60)  /* save + this: u16 bag slot in use, + 2 the second local player's */ \
    X(F_INGREDIENT_OK, 0xE607FC,  0xF54EBC)   /* the cooking menu's own filter for the bag screen */

#define UCSR_X(name, v201, v300) static uint32_t name = v201;
UCSR_LAYOUT(UCSR_X)
#undef UCSR_X
static int layout_set(const char *game_version) {   /* 0: a game version this mod does not know */
    int v300 = game_version && !strcmp(game_version, "3.0.0");
    if (!v300 && !(game_version && !strcmp(game_version, "2.0.1"))) return 0;
#define UCSR_X(name, v201, v3) name = v300 ? v3 : v201;
    UCSR_LAYOUT(UCSR_X)
#undef UCSR_X
    return 1;
}
