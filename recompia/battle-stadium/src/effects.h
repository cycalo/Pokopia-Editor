/* The effects for each type, and some for other things. Numbers: the game's own effects, chosen from photos of all that show something
 * (tools: see README.md). {number, cells over the ground, size, ms} */
#pragma once
static const TypeFx TYPE_FX[] = {       /* in the order of TYPES (hud.h): charge, flying, hit */
    /* Normal   */ {{294, 0.1f, 1.6f, 700}, {503, 1.0f, 0.7f, 0}, {92, 1.0f, 1.7f, 700}},
    /* Fire     */ {{602, 0.1f, 1.3f, 900}, {86, 1.0f, 1.8f, 0}, {85, 0.6f, 1.7f, 1000}},
    /* Water    */ {{718, 0.1f, 1.0f, 700}, {151, 1.0f, 2.2f, 0}, {152, 0.4f, 1.5f, 900}},
    /* Electric */ {{112, 1.0f, 1.6f, 900}, {105, 1.0f, 1.6f, 0}, {116, 1.0f, 2.4f, 900}},
    /* Grass    */ {{174, 0.2f, 1.5f, 800}, {685, 1.0f, 2.6f, 0}, {127, 0.4f, 1.7f, 900}},
    /* Ice      */ {{118, 0.5f, 1.0f, 900}, {246, 1.0f, 1.0f, 0}, {841, 0.5f, 1.9f, 900}},
    /* Fighting */ {{35, 0.0f, 1.2f, 900}, {687, 1.0f, 2.6f, 0}, {189, 0.8f, 1.5f, 800}},
    /* Poison   */ {{111, 0.8f, 1.5f, 900}, {688, 1.0f, 2.6f, 0}, {167, 0.6f, 1.5f, 900}},
    /* Ground   */ {{794, 0.1f, 1.3f, 900}, {689, 1.0f, 2.6f, 0}, {795, 0.2f, 1.6f, 900}},
    /* Flying   */ {{599, 0.6f, 1.1f, 900}, {599, 1.0f, 0.9f, 0}, {278, 0.5f, 1.4f, 900}},
    /* Psychic  */ {{279, 0.8f, 1.4f, 900}, {698, 1.0f, 2.6f, 0}, {279, 0.6f, 2.6f, 900}},
    /* Bug      */ {{817, 0.5f, 1.0f, 900}, {685, 1.0f, 2.6f, 0}, {597, 0.6f, 1.8f, 900}},
    /* Rock     */ {{165, 0.8f, 1.5f, 900}, {22, 0.8f, 1.2f, 0}, {624, 0.0f, 1.5f, 900}},
    /* Ghost    */ {{104, 0.3f, 1.5f, 900}, {694, 1.0f, 2.6f, 0}, {281, 0.6f, 1.8f, 900}},
    /* Dragon   */ {{594, 0.0f, 1.0f, 900}, {588, 1.0f, 0.4f, 0}, {588, 0.5f, 1.0f, 900}},
    /* Dark     */ {{297, 0.6f, 1.3f, 900}, {694, 1.0f, 2.6f, 0}, {665, 0.4f, 0.6f, 900}},
    /* Steel    */ {{148, 0.1f, 1.6f, 900}, {693, 1.0f, 2.6f, 0}, {90, 1.0f, 1.9f, 800}},
    /* Fairy    */ {{583, 0.8f, 1.6f, 900}, {698, 1.0f, 2.6f, 0}, {370, 0.4f, 2.0f, 900}},
};
/* What a hit of each type sounds like: the game's own sounds, by their names in its tables (the attacks' animations and effects are silent) */
static const uint16_t TYPE_SOUND[] = {
    370 /* PUNCH_HIT_NORMAL */, 844 /* FIRESTATUE_FIRE */, 2094 /* WATERGUN_HIT */, 2394 /* DEBUFF_PARALYSIS */, 2102 /* LEAFAGE_BLOOM */, 322 /* BREAK_ICE */,
    2097 /* HEADBUTT_HIT_L */, 434 /* LAVA_SPLASH */, 435 /* RELIC_EXP */, 397 /* HIT_WIND */, 787 /* WOODBLOCKS_ESPER */, 382 /* CUT_HIT_NORMAL */,
    2095 /* ROCKSMASH_HIT */, 2409 /* GHOST_IN */, 430 /* EXP */, 2413 /* ZOROA_IN */, 372 /* PUNCH_HIT_METAL */, 2108 /* TRANSFORM_TWINKLE */,
};
enum { SND_WEAK = 978 /* HIT_NOT_VERY_EFFECTIVE */, SND_CRIT = 2098 /* HEADBUTT_CRITICAL */, SND_UP = 9 /* INPUT_RISE */, SND_DOWN = 75 /* INPUT_FALL */, SND_HEAL = 961 /* FRIENDSHIP_UP */,
       SND_GUARD = 376 /* PUNCH_REPEL_NORMAL */, SND_POISON = 2393, SND_PARALYSIS = 2394, SND_BURN = 2395, SND_FREEZE = 2396 };
static const Fx FX_BALL = {0}, FX_POWER = {36, 0.0f, 1.2f, 900}, FX_HEAL = {34, 0.4f, 1.7f, 900}, FX_GUARD = {274, 0.6f, 1.4f, 900}, FX_UP = {36, 0.0f, 0.9f, 700}, FX_DOWN = {281, 0.4f, 0.9f, 700},
                FX_GONE = {750, 0.6f, 1.3f, 700};
