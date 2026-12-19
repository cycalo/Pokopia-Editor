// The opponent. Level 0 Easy, 1 Normal, 2 Hard, 3 Champion.
// Easy and Normal judge each move by itself; Hard and Champion also try the best ones out on a copy of the battle.
// It never sees the player's choice: it only guesses what a sensible player would do.
import { Battle } from '@ps/sim/battle';
import type { Pokemon } from '@ps/sim/pokemon';
import type { Side } from '@ps/sim/side';

export interface Option { choice: string; score: number }        // one slot's choice
interface Plan { choice: string; score: number }                 // the whole side's choice

export const errors: string[] = [];
const now: () => number = (globalThis as any).now || (() => (globalThis as any).performance.now());

// ---- copies of the battle
export function copy(battle: Battle): Battle {
	battle.sendUpdates();                                        // the log so far is the player's: a copy starts with an empty one
	const b = Battle.fromJSON(JSON.stringify(battle.toJSON()));
	b.log = []; (b as any).sentLogPos = 0; b.send = () => {};
	return b;
}
const STILL = { next: () => 0.5, random: (a?: number, b?: number) => b !== undefined ? Math.floor((a! + b) / 2) : a ? Math.floor(a / 2) : 0.5,
	randomChance: () => false, sample: (x: any) => x[0], shuffle: () => {}, getSeed: () => '0,0,0,0', clone() { return this; } };

// Fewer surprises in a copy that tries something out, so that fewer tries tell as much: middle damage rolls, no rare luck
function calm(b: Battle) {
	const p: any = b.prng, random = p.random.bind(p), chance = p.randomChance.bind(p);
	p.random = (m?: number, n?: number) => m === 16 && n === undefined ? 8 : random(m, n);
	p.randomChance = (a: number, d: number) => a / d < 0.09 ? false : a / d > 0.93 ? true : chance(a, d);
}
export const TUNE = { pressure: 0.45, prior: 0.7 };

// ---- how much a move would do, in HP, on a scratch copy (numbers without luck: no critical hit, middle damage roll)
function damage(b: Battle, src: Pokemon, dst: Pokemon, id: string): number {
	const dexMove = b.dex.moves.get(id);
	if (dexMove.category === 'Status' || !dst || dst.fainted) return 0;
	const prng = b.prng, item = dst.item, log = b.log.length, target = src.baseSpecies && b.activeTarget;
	(b as any).prng = STILL;
	if (b.dex.items.get(item).isBerry) dst.item = '' as any;    // a berry that weakens the hit would be eaten here
	let total = 0;
	try {
		const move = b.dex.getActiveMove(id);
		b.setActiveMove(move, src, dst);
		b.singleEvent('ModifyType', move, null, src, dst, move, move);
		b.singleEvent('ModifyMove', move, null, src, dst, move, move);
		const type = b.runEvent('ModifyType', src, dst, move, move); if (type && typeof type === 'object') (move as any).type = type.type;
		const m: any = b.runEvent('ModifyMove', src, dst, move, move) || move;
		if (m.ohko) total = dst.hp * 0.3;
		else if (b.runEvent('TryHit', dst, src, m) !== false || m.breaksProtect) {
			const d = b.actions.getDamage(src, dst, m, true);
			if (typeof d === 'number') {
				const hits = m.multihit ? (Array.isArray(m.multihit) ? (src.hasAbility('skilllink') ? 5 : 3.1) : m.multihit) : 1;
				total = d * hits;
			}
		}
		const acc = m.accuracy === true ? 100 : m.accuracy;
		if (acc < 100 && !src.hasAbility('noguard') && !dst.hasAbility('noguard')) total *= acc / 100;
		if (m.flags.charge && !src.hasItem('powerherb') && !(m.id.startsWith('solar') && b.field.isWeather(['sunnyday', 'desolateland'])) && !(m.id === 'electroshot' && b.field.isWeather('raindance'))) total *= 0.45;
		if (m.flags.recharge) total *= 0.6;
		if (m.id === 'suckerpunch' || m.id === 'thunderclap') total *= 0.75;
		if (m.id === 'focuspunch') total *= 0.3;
		if ((m.id === 'fakeout' || m.id === 'firstimpression') && src.activeMoveActions > 0) total = 0;
		if (m.id === 'futuresight' || m.id === 'doomdesire') total *= 0.4;
		if (m.id === 'dreameater' && dst.status !== 'slp') total = 0;
	} catch (e: any) { errors.push(String(e?.stack || e)); total = dexMove.basePower / 4; }
	(b as any).prng = prng; dst.item = item; b.log.length = log; (b as any).activeTarget = target;
	b.clearActiveMove();
	return total;
}

// ---- the worth of a position for one side: about 1 for each healthy Pokemon more
export function value(b: Battle, me: Side): number {
	if (b.ended) return b.winner === me.name ? 4 : b.winner ? -4 : 0;
	const of = (s: Side) => {
		let v = 0;
		for (const p of s.pokemon) {
			if (p.fainted || !p.hp) continue;
			let x = 0.45 + 0.55 * p.hp / p.maxhp;
			if (p.status === 'slp') x -= 0.22; else if (p.status === 'frz') x -= 0.3; else if (p.status === 'par') x -= 0.12;
			else if (p.status === 'brn') x -= p.storedStats.atk > p.storedStats.spa ? 0.17 : 0.07; else if (p.status === 'tox') x -= 0.14; else if (p.status === 'psn') x -= 0.08;
			if (p.isActive) {
				const bo = p.boosts, off = p.storedStats.atk > p.storedStats.spa ? bo.atk : bo.spa;
				x += 0.09 * Math.max(-3, Math.min(4, off)) + 0.07 * Math.max(-3, Math.min(3, bo.spe)) + 0.045 * (bo.def + bo.spd) + 0.03 * (bo.evasion - bo.accuracy);
				if (p.volatiles['substitute']) x += 0.15;
				if (p.volatiles['leechseed']) x -= 0.1;
				if (p.volatiles['confusion']) x -= 0.08;
				if (p.volatiles['yawn']) x -= 0.12;
				if (p.volatiles['encore'] || p.volatiles['taunt']) x -= 0.05;
			}
			v += Math.max(0.1, x);
		}
		const c = s.sideConditions;
		if (c['stealthrock']) v -= 0.1 * Math.max(0, s.pokemonLeft - 1);
		if (c['spikes']) v -= 0.06 * c['spikes'].layers * Math.max(0, s.pokemonLeft - 1);
		if (c['reflect'] || c['lightscreen'] || c['auroraveil']) v += 0.12;
		if (c['tailwind']) v += 0.12;
		return v;
	};
	return of(me) - of(me.foe);
}

// What both sides threaten next: who hits harder, and who is faster. Added to a position that was tried out, as its worth alone says nothing about the next turn
function pressure(v: Views, me: Side): number {
	const of = (s: Side) => {
		let best = 0;
		for (const p of s.active) if (p && !p.fainted) for (const f of s.foe.active) if (f && !f.fainted) {
			const d = Math.min(1, Math.max(0, ...p.moveSlots.filter(m => m.pp && !m.disabled).map(m => dmg(v, p, f, m.id) / f.hp)));
			best += d * (0.45 + 0.55 * f.hp / f.maxhp) * (faster(v.b, p, f) ? 1 : d >= 1 ? 0.6 : 0.85) * (p.status === 'slp' || p.status === 'frz' ? 0.35 : 1);
		}
		return best / s.active.length;
	};
	return of(me) - of(me.foe);
}

// ---- judging single choices
const SETUP: { [id: string]: number } = {
	swordsdance: .5, dragondance: .55, nastyplot: .5, calmmind: .42, quiverdance: .65, shellsmash: .65, bulkup: .4, bellydrum: .5, shiftgear: .55, coil: .42, curse: .35,
	growth: .3, workup: .3, honeclaws: .25, agility: .25, rockpolish: .25, autotomize: .25, irondefense: .22, acidarmor: .22, amnesia: .22, cosmicpower: .3, tailglow: .6,
	victorydance: .6, takeheart: .45, clangoroussoul: .55, noretreat: .55, filletaway: .5, tidyup: .5, cottonguard: .28, howl: .2, stuffcheeks: .22, defendorder: .25, charge: .1, sharpen: .2, meditate: .2, harden: .1, withdraw: .1, defensecurl: .1, minimize: .25, doubleteam: .15, focusenergy: .15, laserfocus: .05, geomancy: .4,
};
const HEAL = new Set(['recover', 'roost', 'softboiled', 'slackoff', 'milkdrink', 'healorder', 'synthesis', 'moonlight', 'morningsun', 'shoreup', 'strengthsap', 'rest', 'wish', 'lifedew', 'junglehealing', 'lunarblessing']);
const STATUS: { [id: string]: [string, number] } = {
	willowisp: ['brn', .3], thunderwave: ['par', .3], toxic: ['tox', .32], sleeppowder: ['slp', .5], spore: ['slp', .75], hypnosis: ['slp', .4], sing: ['slp', .35], lovelykiss: ['slp', .5], darkvoid: ['slp', .4],
	glare: ['par', .32], stunspore: ['par', .25], poisonpowder: ['psn', .15], poisongas: ['psn', .15], grasswhistle: ['slp', .35], yawn: ['slp', .35], confuseray: ['confusion', .2], sweetkiss: ['confusion', .15], supersonic: ['confusion', .12], swagger: ['confusion', .12], teeterdance: ['confusion', .2],
	leechseed: ['leechseed', .3], taunt: ['taunt', .16], encore: ['encore', .22], torment: ['torment', .08], disable: ['disable', .12], attract: ['attract', .1],
};
const PROTECT = new Set(['protect', 'detect', 'spikyshield', 'kingsshield', 'banefulbunker', 'silktrap', 'burningbulwark', 'obstruct']);

interface Views { b: Battle; threat: Map<Pokemon, number>; dmg: Map<string, number> }
function views(b: Battle): Views { return { b, threat: new Map(), dmg: new Map() }; }
function dmg(v: Views, s: Pokemon, d: Pokemon, id: string): number {
	const k = `${s.side.id}${s.name}>${d.side.id}${d.name}:${id}`;
	let x = v.dmg.get(k);
	if (x === undefined) v.dmg.set(k, x = damage(v.b, s, d, id));
	return x;
}
// the share of its HP a Pokemon is about to lose to the strongest attack on the other side
function threat(v: Views, p: Pokemon): number {
	let t = v.threat.get(p);
	if (t === undefined) {
		t = 0;
		for (const f of p.side.foe.active) if (f && !f.fainted) {
			let best = 0;
			for (const m of f.moveSlots) if (m.pp && !m.disabled) best = Math.max(best, dmg(v, f, p, m.id));
			t += best / Math.max(1, p.hp);
		}
		v.threat.set(p, t);
	}
	return t;
}
const faster = (b: Battle, a: Pokemon, c: Pokemon) => (a.getActionSpeed() > c.getActionSpeed()) !== !!b.field.pseudoWeather['trickroom'];

function attackScore(v: Views, p: Pokemon, foe: Pokemon, id: string, spread: number): number {
	const m = v.b.dex.moves.get(id), d = dmg(v, p, foe, id) * spread;
	if (!d) return 0;
	const share = Math.min(1, d / foe.hp), worth = 0.45 + 0.55 * foe.hp / foe.maxhp;
	let s = share * worth;
	if (share >= 1) s += 0.35 + (m.priority > 0 || faster(v.b, p, foe) ? 0.25 : 0);
	else if (m.priority > 0) s += 0.03;
	if (m.drain) s += 0.15 * Math.min(1 - p.hp / p.maxhp, d * m.drain[0] / m.drain[1] / p.maxhp) * 2;
	if (m.recoil) s -= 0.5 * d * m.recoil[0] / m.recoil[1] / p.maxhp * (p.hp / p.maxhp < 0.3 ? 1.5 : 0.6);
	if (m.selfdestruct) s -= 0.8 * p.hp / p.maxhp;
	if (m.self?.boosts) for (const k in m.self.boosts) s += 0.04 * (m.self.boosts as any)[k];
	if (m.secondaries && share < 1) for (const x of m.secondaries) {
		const c = (x.chance || 100) / 100;
		if (x.status && !foe.status) s += 0.15 * c;
		if (x.volatileStatus === 'flinch' && faster(v.b, p, foe)) s += 0.2 * c;
		if (x.boosts) for (const k in x.boosts) s -= 0.05 * c * (x.boosts as any)[k];
	}
	if (m.selfSwitch && p.side.pokemonLeft > p.side.active.length) s += threat(v, p) > 0.9 ? 0.15 : 0.06;
	return s;
}

function statusScore(v: Views, p: Pokemon, foe: Pokemon | null, id: string, doubles: boolean): number {
	const b = v.b, m = b.dex.moves.get(id), hp = p.hp / p.maxhp, danger = threat(v, p);
	if (SETUP[id]) {
		if (p.side.pokemonLeft === 1 && danger > 0.95) return 0.02;
		const have = Math.max(0, ...Object.values(p.boosts));
		if (id === 'bellydrum' || id === 'filletaway' || id === 'clangoroussoul') if (hp < 0.6) return 0;
		return SETUP[id] * (danger > 0.9 ? 0.15 : danger > 0.55 ? 0.6 : 1.1) * (have >= 4 ? 0.1 : have >= 2 ? 0.45 : 1) * (p.volatiles['taunt'] ? 0 : 1) * (doubles ? 0.75 : 1);
	}
	if (HEAL.has(id)) {
		const gain = Math.min(1 - hp, id === 'rest' ? 1 : id === 'lifedew' || id === 'junglehealing' ? 0.25 : 0.5);
		return gain * (danger > 1 && !faster(b, p, p.side.foe.active.find(x => x && !x.fainted) || p) ? 0.1 : danger > gain + 0.05 ? 0.45 : 1.15) * (id === 'rest' ? 0.6 : 1);
	}
	if (STATUS[id] && foe) {
		const [st, w] = STATUS[id];
		if (foe.volatiles['substitute'] && !m.flags.bypasssub && !p.hasAbility('infiltrator')) return 0;
		if (['brn', 'par', 'tox', 'slp', 'psn'].includes(st)) {
			if (foe.status || foe.volatiles['yawn'] || !foe.runStatusImmunity(st) || foe.side.sideConditions['safeguard']) return 0;
			if (st === 'slp' && foe.side.pokemon.some(x => x.status === 'slp')) return 0;                      // sleep clause
			if (st === 'slp' && (foe.hasAbility(['insomnia', 'vitalspirit', 'sweetveil', 'comatose']) || b.field.isTerrain('electricterrain'))) return 0;
			if (b.field.isTerrain('mistyterrain') && foe.isGrounded()) return 0;
		} else if (foe.volatiles[st]) return 0;
		if (!foe.runImmunity(m, false) && id === 'thunderwave') return 0;
		if (m.flags.powder && (foe.hasType('Grass') || foe.hasAbility('overcoat') || foe.hasItem('safetygoggles'))) return 0;
		if (id === 'leechseed' && foe.hasType('Grass')) return 0;
		if (m.priority > 0 && foe.hasType('Dark') && p.hasAbility('prankster')) return 0;
		if (st === 'encore' && (!foe.lastMove || foe.lastMove.category !== 'Status')) return 0.03;
		const acc = (m.accuracy === true ? 100 : m.accuracy) / 100;
		let x = w * acc * (0.4 + 0.6 * foe.hp / foe.maxhp);
		if (st === 'brn') x *= foe.storedStats.atk > foe.storedStats.spa ? 1.5 : 0.6;
		if (st === 'par') x *= faster(b, foe, p) ? 1.3 : 0.6;
		if (st === 'taunt') x *= foe.moveSlots.filter(s => b.dex.moves.get(s.id).category === 'Status').length / 2;
		return x * (danger > 1 && !faster(b, p, foe) ? 0.4 : 1);
	}
	if (PROTECT.has(id)) {
		if (p.volatiles['stall']) return 0.01;
		return doubles ? (danger > 0.8 ? 0.28 : 0.1) : (foe && (foe.status === 'tox' || foe.volatiles['leechseed']) ? 0.15 : 0.03);
	}
	const sc = p.side.sideConditions, fc = p.side.foe.sideConditions, more = p.side.foe.pokemonLeft - p.side.foe.active.length;
	switch (id) {
	case 'substitute': return hp > 0.4 && !p.volatiles['substitute'] && danger < 1 ? 0.2 : 0;
	case 'stealthrock': return fc['stealthrock'] ? 0 : 0.11 * more;
	case 'spikes': case 'toxicspikes': case 'stickyweb': return fc[id] ? 0 : 0.08 * more;
	case 'reflect': case 'lightscreen': return sc[id] ? 0 : 0.2 * (danger > 1 ? 0.5 : 1);
	case 'auroraveil': return sc[id] || !b.field.isWeather(['hail', 'snowscape']) ? 0 : 0.35;
	case 'tailwind': return sc['tailwind'] ? 0 : doubles ? 0.4 : 0.15;
	case 'trickroom': { const slow = p.side.active.filter(x => x && !x.fainted && p.side.foe.active.some(f => f && !f.fainted && f.getActionSpeed() > x.getActionSpeed())).length; return b.field.pseudoWeather['trickroom'] ? 0 : 0.2 * slow; }
	case 'helpinghand': return doubles && p.side.active.some(x => x && x !== p && !x.fainted) ? 0.2 : 0;
	case 'followme': case 'ragepowder': return doubles && p.side.active.some(x => x && x !== p && !x.fainted && threat(v, x) > 0.5) ? 0.35 : 0.02;
	case 'wideguard': return doubles ? 0.1 : 0;
	case 'haze': case 'clearsmog': return foe && Object.values(foe.boosts).some(x => x >= 2) ? 0.35 : 0;
	case 'roar': case 'whirlwind': return foe && more > 0 && Object.values(foe.boosts).some(x => x >= 2) ? 0.35 : 0.04;
	case 'partingshot': return 0.22;
	case 'memento': case 'healingwish': case 'lunardance': return hp < 0.3 ? 0.2 : 0;
	case 'destinybond': return hp < 0.4 && danger > 0.9 && foe && faster(b, p, foe) ? 0.45 : 0.02;
	case 'painsplit': return foe ? Math.max(0, (foe.hp - p.hp) / 2 / p.maxhp) * 0.9 : 0;
	case 'sunnyday': case 'raindance': case 'sandstorm': case 'snowscape': return b.field.isWeather(id) ? 0 : p.baseMoveSlots.some(s => ['weatherball', 'solarbeam', 'hurricane', 'thunder', 'blizzard', 'growth'].includes(s.id)) || p.hasAbility(['chlorophyll', 'swiftswim', 'sandrush', 'slushrush', 'solarpower']) ? 0.22 : 0.05;
	case 'trick': case 'switcheroo': return foe && p.item.startsWith('choice') && !foe.item.startsWith('choice') ? 0.25 : 0;
	case 'defog': return sc['stealthrock'] || sc['spikes'] ? 0.15 : 0.01;
	case 'transform': return 0.6;
	case 'healbell': case 'aromatherapy': return p.side.pokemon.filter(x => !x.fainted && x.status).length * 0.15;
	case 'healpulse': case 'floralhealing': { const a = p.side.active.find(x => x && x !== p && !x.fainted); return doubles && a ? Math.min(0.5, 1 - a.hp / a.maxhp) * 0.9 : 0; }
	}
	if (m.boosts && foe && m.target !== 'self') { let x = 0; for (const k in m.boosts) x -= 0.07 * (m.boosts as any)[k]; return danger > 1 ? x * 0.4 : x; }
	return 0.03;
}

// Is it better to bring this one in? Its damage against what is there, less the damage it takes
function switchScore(v: Views, p: Pokemon, forced: boolean): number {
	const foes = p.side.foe.active.filter(x => x && !x.fainted);
	let give = 0, take = 0, speed = 0;
	for (const f of foes) {
		give += Math.min(1, Math.max(0, ...p.moveSlots.map(m => dmg(v, p, f, m.id) / f.hp)));
		take += Math.min(1.3, Math.max(0, ...f.moveSlots.map(m => dmg(v, f, p, m.id) / p.hp)));
		if (faster(v.b, p, f)) speed += 0.15;
	}
	const n = Math.max(1, foes.length), base = (give - take * 0.9 + speed) / n + 0.15 * p.hp / p.maxhp;
	return forced ? 1 + base : base - 0.25 - Math.min(0.5, take / n * 0.5);       // a free switch costs a turn: it takes a hit for nothing
}

// Every choice one active Pokemon has, best first
function options(v: Views, side: Side, slot: number, req: any): Option[] {
	const out: Option[] = [], doubles = side.active.length > 1, p = side.active[slot];
	const bench = side.pokemon.map((x, i) => ({ x, i })).filter(({ x }) => !x.isActive && !x.fainted && x.hp > 0);
	const force = req.forceSwitch;
	if (force) {
		if (force[slot] && side.slotConditions[slot]?.['revivalblessing']) {
			const back = side.pokemon.map((x, i) => ({ choice: `switch ${i + 1}`, score: x.fainted ? x.storedStats.atk + x.storedStats.spa : -1 })).filter(o => o.score >= 0);
			return back.sort((a, b) => b.score - a.score);
		}
		if (!force[slot] || !bench.length) return [{ choice: 'pass', score: 0 }];
		for (const { x, i } of bench) out.push({ choice: `switch ${i + 1}`, score: switchScore(v, x, true) });
		return out.sort((a, b) => b.score - a.score);
	}
	if (!p || p.fainted) return [{ choice: 'pass', score: 0 }];
	const r = req.active[slot]; if (!r) return [{ choice: 'pass', score: 0 }];
	const foes = side.foe.active.map((f, i) => ({ f, i })).filter(({ f }) => f && !f.fainted);
	const ally = doubles ? side.active.find(x => x && x !== p && !x.fainted) : null;
	r.moves.forEach((mv: any, i: number) => {
		if (mv.disabled) return;
		const m = v.b.dex.moves.get(mv.id), n = i + 1, target = mv.target || m.target;
		if (mv.id === 'recharge' || !mv.target) { out.push({ choice: `move ${n}`, score: 0.1 }); return; }                // locked into it
		if (m.category === 'Status') {
			if (doubles && ['normal', 'any'].includes(target)) for (const { f, i: t } of foes) out.push({ choice: `move ${n} +${t + 1}`, score: statusScore(v, p, f, mv.id, true) });
			else if (doubles && target === 'adjacentAlly') { if (ally) out.push({ choice: `move ${n} -${side.active.indexOf(ally) + 1}`, score: statusScore(v, p, null, mv.id, true) }); }
			else if (doubles && target === 'adjacentAllyOrSelf') out.push({ choice: `move ${n} -${slot + 1}`, score: statusScore(v, p, null, mv.id, true) });
			else out.push({ choice: `move ${n}`, score: statusScore(v, p, foes[0]?.f || null, mv.id, doubles) });
			return;
		}
		if (doubles && ['normal', 'any', 'adjacentFoe'].includes(target)) {
			for (const { f, i: t } of foes) out.push({ choice: `move ${n} +${t + 1}`, score: attackScore(v, p, f, mv.id, 1) });
		} else {
			const spread = ['allAdjacentFoes', 'allAdjacent'].includes(target) && foes.length > 1 ? 0.75 : 1;
			let s = 0;
			if (target === 'allAdjacentFoes' || target === 'allAdjacent') for (const { f } of foes) s += attackScore(v, p, f, mv.id, spread);
			else for (const { f } of foes) s += attackScore(v, p, f, mv.id, 1) / foes.length;
			if (target === 'allAdjacent' && ally) s -= Math.min(1, dmg(v, p, ally, mv.id) * spread / ally.hp) * 1.2;
			out.push({ choice: `move ${n}`, score: s });
		}
	});
	if (!r.trapped) {
		const best = Math.max(0, ...out.map(o => o.score)), danger = threat(v, p);
		for (const { x, i } of bench) {
			let s = switchScore(v, x, false);
			if (danger > 1 && best < 0.6) s += 0.2;
			const b = p.boosts; s -= 0.1 * Math.max(0, b.atk + b.spa + b.spe);
			if (p.volatiles['perishsong']) s += 0.5;
			out.push({ choice: `switch ${i + 1}`, score: s });
		}
	}
	if (!out.length) out.push({ choice: 'default', score: 0 });
	return out.sort((a, b) => b.score - a.score);
}

// Whole-side choices from the slots' options, best first
function plans(v: Views, side: Side, width: number): Plan[] {
	const req = side.activeRequest as any;
	if (!req || req.wait) return [{ choice: '', score: 0 }];
	if (side.active.length < 2) return options(v, side, 0, req).slice(0, width).map(o => ({ ...o }));
	const a = options(v, side, 0, req).slice(0, 7), b = options(v, side, 1, req).slice(0, 7), out: Plan[] = [];
	for (const x of a) for (const y of b) {
		if (x.choice === y.choice && x.choice.startsWith('switch')) {
			if (a.length === 1 && b.length === 1) out.push({ choice: `${x.choice}, pass`, score: x.score });      // one left for two places
			continue;
		}
		let s = x.score + y.score;
		const t = (c: string) => /\+(\d)/.exec(c)?.[1], tx = t(x.choice), ty = t(y.choice);
		if (tx && tx === ty) {                                    // both on one target: no more than its HP counts, but a knock-out together does
			const f = side.foe.active[+tx - 1], d = (c: string, i: number) => { const m = side.active[i]?.moveSlots[+c.split(' ')[1] - 1]; return m && f ? dmg(v, side.active[i], f, m.id) / f.hp : 0; };
			const dx = d(x.choice, 0), dy = d(y.choice, 1);
			if (dx >= 1 && dy >= 1) s -= 0.7; else if (dx < 1 && dy < 1 && dx + dy >= 1) s += 0.35;
		}
		const pr = (c: string, i: number) => c.startsWith('move') && PROTECT.has(side.active[i]?.moveSlots[+c.split(' ')[1] - 1]?.id);
		if (pr(x.choice, 0) && pr(y.choice, 1)) s -= 0.3;
		out.push({ choice: `${x.choice}, ${y.choice}`, score: s });
	}
	if (!out.length) out.push({ choice: 'default', score: 0 });
	return out.sort((p, q) => q.score - p.score).slice(0, width);
}
export function judge(battle: Battle, side: number, width = 8): Plan[] { const b = copy(battle); return plans(views(b), b.sides[side], width); }

// The likelihood of each plan when a sensible player picks: better ones more often
function weights(ps: Plan[], heat: number): number[] {
	const top = ps[0].score, w = ps.map(p => Math.exp((p.score - top) / heat)), sum = w.reduce((a, b) => a + b, 0);
	return w.map(x => x / sum);
}
function pick(ps: Plan[], heat: number, rnd: () => number): Plan {
	let r = rnd();
	for (const [i, w] of weights(ps, heat).entries()) if ((r -= w) <= 0) return ps[i];
	return ps[0];
}

export interface Thought { done: boolean; choice: string; tries: number }
// A decision that can be worked on in steps while the player is still choosing
export class Mind {
	thought: Thought = { done: false, choice: 'default', tries: 0 };
	private mine: Plan[] = []; private theirs: Plan[] = []; private odds: number[] = [];
	private sum: number[][] = []; private count: number[][] = []; private state = ''; private at = 0; private started = 0;
	constructor(private battle: Battle, private side: number, private level: number, private rnd: () => number, private budget: number) {}

	step(ms: number): boolean {
		const t = this.thought;
		if (t.done) return true;
		const until = now() + ms;
		if (!this.mine.length) {
			this.started = now();
			const b = copy(this.battle), v = views(b);
			this.mine = plans(v, b.sides[this.side], this.level >= 2 ? 6 : 12);
			if (!this.mine[0].choice) { t.choice = ''; t.done = true; return true; }
			t.choice = this.mine[0].choice;
			const forced = !!(b.sides[this.side].activeRequest as any)?.forceSwitch;
			if (this.level === 0) { t.choice = pick(this.mine.filter(p => !p.choice.includes('switch') || forced).concat(this.mine).slice(0, 6), 0.7, this.rnd).choice; t.done = true; return true; }
			if (this.level === 1 || this.mine.length === 1) { t.choice = pick(this.mine, this.level === 1 ? 0.05 : 0.001, this.rnd).choice; t.done = true; return true; }
			this.theirs = plans(v, b.sides[1 - this.side], 5);
			this.odds = weights(this.theirs, 0.25);
			this.sum = this.mine.map(() => this.theirs.map(() => 0)); this.count = this.mine.map(() => this.theirs.map(() => 0));
			this.battle.sendUpdates();
			this.state = JSON.stringify(this.battle.toJSON());
		}
		const cells = this.mine.length * this.theirs.length, rounds = this.level === 2 ? 2 : 6, limit = cells * rounds;
		while (t.tries < limit && now() < until && now() - this.started < this.budget) {
			const i = Math.floor(this.at / this.theirs.length) % this.mine.length, j = this.at % this.theirs.length;
			this.at++;
			if (this.odds[j] < 0.04 && this.theirs.length > 1) { t.tries++; continue; }
			this.sum[i][j] += this.trial(this.mine[i].choice, this.theirs[j].choice); this.count[i][j]++; t.tries++;
		}
		this.decide();
		if (t.tries >= limit || now() - this.started >= this.budget) t.done = true;
		return t.done;
	}
	private trial(mine: string, theirs: string): number {
		const b: Battle = Battle.fromJSON(this.state);
		b.log = []; (b as any).sentLogPos = 0; b.send = () => {};
		const seed = () => Math.floor(this.rnd() * 0x10000);
		b.resetRNG(`${seed()},${seed()},${seed()},${seed()}` as any);
		calm(b);
		try {
			play(b, this.side, mine, theirs);
			for (let depth = this.level === 3 ? 1 : 0; depth > 0 && !b.ended; depth--) { finishSwitches(b); const v = views(b); play(b, this.side, plans(v, b.sides[this.side], 1)[0].choice, plans(v, b.sides[1 - this.side], 1)[0].choice); }
		} catch (e: any) { errors.push(String(e?.stack || e)); return -5; }
		if (b.ended) return value(b, b.sides[this.side]);
		try { finishSwitches(b); return value(b, b.sides[this.side]) + TUNE.pressure * pressure(views(b), b.sides[this.side]); } catch { return value(b, b.sides[this.side]); }
	}
	private decide() {
		let best = -1e9;
		this.mine.forEach((m, i) => {
			let s = 0, w = 0, worst = 1e9;
			this.theirs.forEach((_, j) => { if (this.count[i][j]) { const x = this.sum[i][j] / this.count[i][j]; s += x * this.odds[j]; w += this.odds[j]; if (this.odds[j] > 0.12) worst = Math.min(worst, x); } });
			if (!w) return;
			const score = 0.8 * s / w + 0.2 * (worst < 1e9 ? worst : s / w) + TUNE.prior * m.score;
			if (score > best) { best = score; this.thought.choice = m.choice; }
		});
	}
}
function put(b: Battle, side: number, choice: string) {
	const s = b.sides[side];
	if (!s.activeRequest || (s.activeRequest as any).wait) return;
	if (!choice || !s.choose(choice) || !s.isChoiceDone()) { s.clearChoice(); s.autoChoose(); }
}
function play(b: Battle, side: number, mine: string, theirs: string) {
	put(b, side, mine); put(b, 1 - side, theirs);
	if (b.allChoicesDone()) b.commitChoices();
}
function finishSwitches(b: Battle) {
	for (let n = 0; n < 4 && !b.ended && b.requestState === 'switch'; n++) { const v = views(b); play(b, 0, plans(v, b.sides[0], 1)[0].choice, plans(v, b.sides[1], 1)[0].choice); }
}
