// Our two formats on Showdown's Champions rules: level 50, one of each species and item, sleep clause, no Mega Evolution (no Mega Stones in the builds).
const RULES = ['Adjust Level = 50', 'Sleep Clause Mod', 'HP Percentage Mod', 'Cancel Mod'];
export const Formats = [
	{ name: 'Stadium Singles', mod: 'champions', gameType: 'singles', ruleset: RULES },
	{ name: 'Stadium Doubles', mod: 'champions', gameType: 'doubles', ruleset: RULES },
];
