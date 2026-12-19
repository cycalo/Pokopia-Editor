// What the mod talks to: one text command in, lines of text out (fields split by tabs). Runs in QuickJS on the mod's own thread.
//   list                                 -> form ID NAME TYPE1 TYPE2 SINGLES DOUBLES   for every Pokemon (the last two: strength)
//   card MODE FORM,FORM,...              -> card, stat and cmv lines of those Pokemon as they would battle
//   forms FORM,FORM,...                  -> the Pokemon the game can show: opponents are only picked from these
//   start MODE LEVEL SEED FORM,FORM,...  -> foeteam lines, events, then what the player can do (see ask)
//   choose CHOICE;CHOICE                 -> the same; a choice: move N TARGET | switch TEAM | pass
//   think MS                             -> done 0 | 1   (the opponent works on its next choice while the player decides)
//   quit                                 -> the player gives up: win 1
import { Battle } from '@ps/sim/battle';
import { Dex } from '@ps/sim/dex';
import { SHORT } from 'ps:text';
import BUILDS from '../data/builds.json';
import { Mind } from './ai';
import { Reader } from './events';
import { foeTeam, memberOf, set, type Member, type Mode, type Rows } from './teams';

const now: () => number = (globalThis as any).now || (() => (globalThis as any).performance.now());
const ROWS = BUILDS as unknown as Rows, D = Dex.mod('champions');
const num = (x: string) => parseInt(x, 10) || 0;
const short = (k: string): string => (SHORT as any)[k] || '';
const STATS = ['hp', 'atk', 'def', 'spa', 'spd', 'spe'], SKIN: any = { aerilate: 'Flying', pixilate: 'Fairy', refrigerate: 'Ice', galvanize: 'Electric' };

let able: Rows = ROWS;
let battle: Battle | null = null, reader: Reader, mind: Mind | null = null, level = 1, teams: [Member[], Member[]] = [[], []], at = 0, seed = 1;
const rnd = () => { seed = (Math.imul(seed, 1103515245) + 12345) >>> 0; return (seed >>> 8) / 0x1000000; };   // the opponent's own luck, apart from the battle's

function news(): string[] {                                            // the events since the last call
	const b = battle!, out = reader.read(b.log.slice(at));
	at = b.log.length;
	b.sendUpdates();
	return out;
}
function moveType(p: any, id: string): string {
	const m = D.moves.get(id);
	if (id === 'weatherball') {
		const w: any = { sunnyday: 'Fire', desolateland: 'Fire', raindance: 'Water', primordialsea: 'Water', sandstorm: 'Rock', hail: 'Ice', snowscape: 'Ice' };
		return w[battle!.field.effectiveWeather()] || 'Normal';
	}
	if (p.ability === 'liquidvoice' && m.flags.sound) return 'Water';
	if (p.ability === 'normalize') return 'Normal';
	return (m.type === 'Normal' && m.category !== 'Status' && SKIN[p.ability]) || m.type;
}
function effect(type: string, id: string, foe: any): number {          // in quarters: 0 none, 1 and 2 weak, 4 normal, 8 and 16 strong; 255: not an attack
	if (!foe || foe.fainted || D.moves.get(id).category === 'Status') return 255;
	const types: string[] = foe.illusion ? D.species.get(foe.illusion.species.id).types : foe.getTypes();
	if (!D.getImmunity(type, types) && id !== 'thousandarrows') return 0;
	let e = 0;
	for (const t of types) e += id === 'freezedry' && t === 'Water' ? 1 : D.getEffectiveness(type, t);
	return Math.max(1, Math.min(16, 4 * 2 ** e));
}
// mon / foe TEAM NAME HP MAX STATUS PLACE TYPES ITEM ABILITY BOOSTS: the Pokemon (foe: only those seen); PLACE 0, 1 in battle, -1 not
// left MINE THEIRS TURN
// act PLACE TRAPPED; mv PLACE N NAME TYPE CATEGORY PP MAXPP DISABLED TARGET EFFECT1 EFFECT2 POWER ACCURACY TEXT   (TARGET 0 none to pick, 1 a foe, 2 the ally, 3 itself or the ally)
// ask move | switch | revive (one that fainted) | end
function ask(): string[] {
	const b = battle!, out: string[] = [], me = b.sides[0], foe = b.sides[1], req: any = me.activeRequest;
	b.sides.forEach((side, s) => {
		for (const p of side.pokemon) {
			if (s && !p.previouslySwitchedIn && !p.isActive) continue;
			const look: any = (s && p.illusion) || p, types = look === p ? p.getTypes() : look.species.types;
			out.push([s ? 'foe' : 'mon', teams[s].findIndex(m => m.name === look.name), look.name, p.hp, p.maxhp, p.status, p.isActive && !p.fainted ? p.position : -1, types.join('/'),
				s ? '' : p.item ? D.items.get(p.item).name : 'No item', s ? '' : D.abilities.get(p.ability).name, STATS.slice(1).map(k => (p.boosts as any)[k]).join(',')].join('\t'));
		}
	});
	out.push(`left\t${me.pokemonLeft}\t${foe.pokemonLeft}\t${b.turn}`);
	if (b.ended) return [...out, 'ask\tend'];
	if (req?.forceSwitch) {
		const revive = me.slotConditions.some((c, i) => c['revivalblessing'] && req.forceSwitch[i]);
		return [...out, ...req.forceSwitch.flatMap((f: boolean, i: number) => f ? [`act\t${i}\t0`] : []), revive ? 'ask\trevive' : 'ask\tswitch'];
	}
	const single = me.active.length === 1;
	(req?.active || []).forEach((r: any, i: number) => {
		const p = me.active[i];
		if (!r || !p || p.fainted) return;
		out.push(`act\t${i}\t${r.trapped ? 1 : 0}`);
		r.moves.forEach((mv: any, n: number) => {
			const m = D.moves.get(mv.id), t = mv.target || m.target, type = moveType(p, mv.id);
			let target = 0;
			if (!single && mv.target) {
				if (['normal', 'any', 'adjacentFoe'].includes(t)) target = m.flags.heal && m.category === 'Status' ? 2 : 1;
				else if (t === 'adjacentAlly') target = 2; else if (t === 'adjacentAllyOrSelf') target = 3;
			}
			out.push(['mv', i, n + 1, m.exists ? m.name : mv.move, type, m.exists ? m.category[0] : 'S', mv.pp ?? 0, mv.maxpp ?? 0, mv.disabled ? 1 : 0, target,
				effect(type, mv.id, foe.active[0]), effect(type, mv.id, foe.active[1]), m.basePower, m.accuracy === true ? 0 : m.accuracy, short('m' + m.id)].join('\t'));
		});
	});
	return [...out, 'ask\tmove'];
}

function prepare() {                                                   // the opponent starts on its next choice
	const b = battle!, r: any = b.sides[1].activeRequest;
	mind = !b.ended && r && !r.wait ? new Mind(b, 1, level, rnd, level === 3 ? 4000 : 2000) : null;
}
function foeChoice(): string {
	if (!mind) return '';
	const until = now() + (level === 3 ? 900 : 500);                     // it had the player's own time; not much more, or the game feels slow
	while (!mind.step(60) && now() < until) { /* a little longer */ }
	const c = mind.thought.choice;
	mind = null;
	return c;
}
function put(side: number, choice: string): boolean {
	const s = battle!.sides[side];
	if (!s.activeRequest || (s.activeRequest as any).wait) return true;
	if (choice && s.choose(choice) && s.isChoiceDone()) return true;
	if (side) { s.clearChoice(); s.autoChoose(); }
	return !!side;
}
function settle(): string[] {                                          // on until the player has something to choose
	const b = battle!, out = news();
	for (let n = 0; n < 12; n++) {
		prepare();
		const r: any = b.sides[0].activeRequest;
		if (b.ended || (r && !r.wait)) break;
		put(1, foeChoice());
		if (!b.allChoicesDone()) break;
		b.commitChoices();
		out.push(...news());
	}
	return [...out, ...ask()];
}
function stats(m: Member): number[] {
	const sp = D.species.get(m.species), n = D.natures.get(m.nature);
	return STATS.map((k, i) => {
		const x = Math.floor((2 * (sp.baseStats as any)[k] + 31 + Math.max(2 * m.sp[i] - 1, 0)) * 50 / 100);
		return i === 0 ? (sp.name === 'Shedinja' ? 1 : x + 60) : Math.floor((x + 5) * (n.plus === k ? 110 : n.minus === k ? 90 : 100) / 100);
	});
}

const commands: Record<string, (a: string[]) => string[]> = {
	list: () => Object.entries(ROWS).map(([id, r]) => {
		const t = D.species.get(r.species).types;
		return ['form', id, r.name, t[0], t[1] || '', Math.round(r.singles.rating), Math.round(r.doubles.rating)].join('\t');
	}),
	card: ([mode, forms]) => memberOf(ROWS, forms.split(',').map(num), mode as Mode).flatMap(m => [
		['card', m.form, m.name, D.species.get(m.species).types.join('/'), D.abilities.get(m.ability).name, D.items.get(m.item).name, short('a' + m.ability), short('i' + m.item)].join('\t'),
		['stat', m.form, ...stats(m)].join('\t'),
		...m.moves.map(id => { const x = D.moves.get(id); return ['cmv', m.form, x.name, x.type, x.category[0], x.basePower, x.accuracy === true ? 0 : x.accuracy, short('m' + id)].join('\t'); }),
	]),
	forms([list]) {
		const ok = new Set(list.split(','));
		able = Object.fromEntries(Object.entries(ROWS).filter(([f]) => ok.has(f)));
		return [`forms\t${Object.keys(able).length}`];
	},
	start([mode, lv, sd, forms]) {
		level = Math.max(0, Math.min(3, num(lv)));
		seed = num(sd) >>> 0 || 1;
		for (let i = 0; i < 5; i++) rnd();
		const mine = memberOf(ROWS, forms.split(',').map(num), mode as Mode), four = () => Math.floor(rnd() * 0x10000);
		teams = [mine, foeTeam(able, mine, mode as Mode, level, rnd)];
		at = 0;
		battle = new Battle({ formatid: ('stadium' + mode) as any, seed: `${four()},${four()},${four()},${four()}` as any });
		reader = new Reader(battle, teams.map(t => ({ names: t.map(m => m.name), forms: t.map(m => m.form) })) as any);
		battle.setPlayer('p1', { name: 'You', team: mine.map(set) });
		battle.setPlayer('p2', { name: 'Foe', team: teams[1].map(set) });
		return [...teams[1].map((m, i) => `foeteam\t${i}\t${m.form}\t${m.name}`), ...settle()];
	},
	choose([text]) {
		const b = battle!, me = b.sides[0];
		const choice = text.split(';').map(c => {
			const [what, n, t] = c.trim().split(' ');
			if (what === 'switch') return `switch ${me.pokemon.findIndex(p => p.name === teams[0][num(n)]?.name) + 1}`;
			if (what === 'move') return `move ${n}${num(t) ? ` ${num(t) > 0 ? '+' : ''}${num(t)}` : ''}`;
			return 'pass';
		}).join(', ');
		if (!put(0, choice)) {
			const why = me.choice.error.replace(/^\[[^\]]*\] ?(Can't [\w ]+: )?/, '');
			me.clearChoice(); news();
			return [`refused\t${why}`, ...ask()];
		}
		put(1, foeChoice());
		if (b.allChoicesDone()) b.commitChoices();
		return settle();
	},
	think: ([ms]) => [`done\t${!mind || mind.step(num(ms) || 20) ? 1 : 0}`],
	quit() { battle = null; mind = null; return ['win\t1']; },
};
export function command(line: string): string {
	const a = line.split('\t');
	try { return commands[a[0]](a.slice(1)).join('\n'); } catch (e: any) {
		return `error\t${String(e?.message || e).replace(/\s+/g, ' ')}\t${String(e?.stack || '').split('\n').slice(0, 3).join(' < ').replace(/\t/g, ' ')}`;
	}
}
