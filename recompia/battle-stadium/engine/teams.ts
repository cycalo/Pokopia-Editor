// Teams: the builds of the player's Pokemon, and opponents as strong as the level asks for.
import { Dex } from '@ps/sim/dex';

export type Mode = 'singles' | 'doubles';
export interface Build { ability: string; moves: string[]; nature: string; sp: number[]; items: string[]; rating: number }
export interface Member { form: number; name: string; species: string; gender?: string; ability: string; moves: string[]; nature: string; sp: number[]; item: string; rating: number }
export interface Row { name: string; species: string; gender?: string; special?: boolean; singles: Build; doubles: Build }
export type Rows = Record<string, Row>;
const D = Dex.mod('champions'), STATS = ['hp', 'atk', 'def', 'spa', 'spd', 'spe'];

// One of each item: everyone takes the best of its list nobody before it holds
export function withItems(list: { form: number; row: Row; b: Build }[]): Member[] {
	const used = new Set<string>();
	return list.map(({ form, row, b }) => {
		const item = b.items.find(i => !used.has(i)) || '';
		used.add(item);
		return { form, name: row.name, species: row.species, gender: row.gender, ability: b.ability, moves: b.moves, nature: b.nature, sp: b.sp, item, rating: b.rating };
	});
}
export function memberOf(rows: Rows, forms: number[], mode: Mode): Member[] {
	const out = withItems(forms.filter(f => rows[f]).map(f => ({ form: f, row: rows[f], b: rows[f][mode] }))), seen = new Set<string>();
	for (const m of out) {                                            // names tell them apart in the battle log
		let n = m.name;
		for (let k = 2; seen.has(n); k++) n = `${m.name} ${k}`;
		m.name = n; seen.add(n);
	}
	return out;
}
export function set(m: Member): any {
	return {
		name: m.name, species: m.species, gender: m.gender || '', ability: m.ability, moves: m.moves, nature: m.nature, item: m.item, level: 50,
		evs: Object.fromEntries(STATS.map((s, i) => [s, m.sp[i]])), ivs: Object.fromEntries(STATS.map(s => [s, 31])),
	};
}

const rank = (species: string) => {
	const t = D.species.get(species).tags as string[];
	return t.includes('Restricted Legendary') ? 3 : t.includes('Mythical') ? 2 : t.includes('Sub-Legendary') ? 1 : 0;
};
export const STEP = [-300, -70, 110, 230];                            // how much stronger than the player's team, per level (Normal: a player who just takes the strongest move wins about half)
// A random team whose mean strength is the player's plus the level's step, with little overlap in types
export function foeTeam(rows: Rows, mine: Member[], mode: Mode, level: number, rnd: () => number): Member[] {
	const n = mine.length, want = mine.reduce((a, m) => a + m.rating, 0) / n + STEP[level];
	const top = Math.max(0, ...mine.map(m => rank(m.species))), allowed = level === 3 ? 3 : Math.max(top, level === 2 ? 1 : 0);
	let pool = Object.entries(rows).filter(([, r]) => !r.special && rank(r.species) <= allowed)
		.map(([f, row]) => ({ form: +f, row, b: row[mode], sp: D.species.get(row.species), off: Math.abs(row[mode].rating - want) }))
		.sort((a, b) => a.off - b.off);
	pool = pool.slice(0, Math.max(40, pool.filter(x => x.off < 400).length));
	const found: { team: typeof pool; off: number }[] = [];
	for (let tries = 0; tries < 600; tries++) {
		const team: typeof pool = [];
		while (team.length < n) { const x = pool[Math.floor(rnd() * pool.length)]; if (!team.some(t => t.sp.num === x.sp.num)) team.push(x); }
		const types = team.flatMap(t => t.sp.types), overlap = types.length - new Set(types).size, r = team.map(t => t.b.rating);
		found.push({ team, off: Math.abs(r.reduce((a, b) => a + b, 0) / n - want) + overlap * (level >= 2 ? 25 : 12) + 0.15 * (Math.max(...r) - Math.min(...r)) });
	}
	found.sort((a, b) => a.off - b.off);
	const team = found[Math.floor(rnd() * 25)].team.map(t => ({ form: t.form, row: t.row, b: t.b }));
	return withItems(team);
}
