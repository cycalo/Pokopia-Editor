// Turns Showdown's battle log into what the mod plays: one line each, fields split by tabs.
//   out SLOT TEAM FORM NAME HP MAX STATUS   a Pokemon comes out (slot 0, 1: the player's, 2, 3: the opponent's; TEAM: its place in the team)
//   swap (same fields)                      the Pokemon in that slot was an illusion of this one
//   back SLOT                               goes back in its ball
//   move SLOT TARGETS KIND TYPE NAME        an attack: TARGETS bits of slots, KIND see moveKind
//   hit SLOT HP MAX EFFECT CRIT             damage from that attack; EFFECT 0 weak, 1 normal, 2 strong
//   hp SLOT HP MAX HEAL                     any other change of HP
//   miss SLOT | immune SLOT | fail SLOT | protect SLOT | cant SLOT WHY | status SLOT STATUS | boost SLOT STAT N | faint SLOT | form SLOT
//   look SLOT FORM                         it has transformed into that one
//   weather NAME | turn N | win WHO         (WHO 0 the player, 1 the opponent, 2 nobody)
//   say TEXT                                a line of text, shown with what came before it
import type { Battle } from '@ps/sim/battle';
import { Dex, toID } from '@ps/sim/dex';
import { fill, find, statName } from './text';

export interface TeamInfo { names: string[]; forms: number[] }
const CHARGE_UP = new Set(['swordsdance', 'dragondance', 'bulkup', 'howl', 'workup', 'bellydrum', 'noretreat', 'clangoroussoul', 'victorydance', 'coil']);
const MOUTH = /beam|breath|flamethrower|hydropump|watergun|gust|hurricane|ember|bubble|fireblast|heatwave|incinerate|overheat|lavaplume|scald|surf|icywind|powdersnow|blizzard|acid|sludge|poisongas|smog|gunk|spit|dragonpulse|twister|razorwind|aircutter|steameruption|sparklingaria|octazooka|whirlpool|brine|muddywater|waterpulse|freezedry|eruption|burningjealousy|armorcannon|torchsong|pollenpuff/;
// physical, but nobody comes near: these strike where the target stands (kind e), all others of that sort are thrown (kind f)
const AREA = new Set(['earthquake', 'bulldoze', 'magnitude', 'landswrath', 'precipiceblades', 'thousandwaves', 'thousandarrows', 'sandtomb', 'rockslide', 'stoneedge', 'rocktomb',
	'diamondstorm', 'iciclecrash', 'mountaingale', 'gravapple', 'petalblizzard', 'poltergeist', 'gigatonhammer', 'explosion', 'selfdestruct', 'mistyexplosion']);
// p strong hit, q quick hit (both go up to the target: contact moves), e, f see above, m from the mouth, s other special, v voice, b makes itself stronger, h heals, g guards, t at a foe, o other
export function moveKind(id: string): string {
	const m = Dex.mod('champions').moves.get(id);
	if (m.flags.sound) return 'v';
	const near = m.flags.contact && m.id !== 'grassknot';
	if (m.category === 'Physical' && !near) return AREA.has(m.id) ? 'e' : 'f';
	if (m.category === 'Physical' || (m.category === 'Special' && near)) return m.priority > 0 || (m.basePower && m.basePower <= 60) || m.multihit ? 'q' : 'p';
	if (m.category === 'Special') return MOUTH.test(m.id) ? 'm' : 's';
	if (m.stallingMove) return 'g';
	if (m.flags.heal) return 'h';
	if (CHARGE_UP.has(m.id) || (m.target === 'self' && m.boosts)) return 'b';
	return ['normal', 'any', 'adjacentFoe', 'allAdjacentFoes', 'allAdjacent', 'randomNormal', 'foeSide'].includes(m.target) ? 't' : 'o';
}
const bare = (s: string) => (s || '').replace(/^(move|ability|item): ?/, '');
const PROTECT = ['protect', 'detect', 'spikyshield', 'kingsshield', 'banefulbunker', 'silktrap', 'burningbulwark', 'obstruct', 'endure'];

export class Reader {
	private eff = [1, 1, 1, 1];
	private crit = [false, false, false, false];
	private user = 0;
	private shown: string[] = [];
	private gone = [true, true, true, true];
	private weather = '';
	private looks = [0, 0, 0, 0];                                          // the form it has transformed into
	private now: [number, number][] = [[0, 0], [0, 0], [0, 0], [0, 0]];  // HP as shown: the log does not repeat it when an illusion ends
	constructor(private battle: Battle, private teams: [TeamInfo, TeamInfo]) {}

	read(log: string[]): string[] {
		const out: string[] = [];
		for (let i = 0; i < log.length; i++) {
			let l = log[i];
			if (l.startsWith('|split|')) { l = log[i + 1]; i += 2; }          // the exact line; the one after it is for spectators
			if (l) this.line(l, out);
		}
		return out;
	}
	private slot(ref: string): number { const m = /^p([12])([ab])/.exec(ref || ''); return m ? (+m[1] - 1) * 2 + (m[2] === 'b' ? 1 : 0) : -1; }
	private who(ref: string): string {                                    // "p2a: Scizor" -> "the opposing Scizor"
		const n = (ref || '').replace(/^p[12][ab]?: ?/, '');
		return /^p2/.test(ref || '') ? 'the opposing ' + n : n;
	}
	private hp(cond: string): [number, number, string] {
		const [h, st] = (cond || '0 fnt').split(' '), [a, b] = h.split('/');
		return [+a || 0, +b || 0, st === 'fnt' ? '' : st || ''];
	}
	private line(l: string, out: string[]) {
		const a = l.split('|').slice(1), kind = a[0], args: string[] = [], kw: Record<string, string> = {};
		for (const x of a.slice(1)) { const m = /^\[(\w+)\] ?(.*)$/.exec(x); if (m) kw[m[1]] = m[2] || '.'; else args.push(x); }
		const s = this.slot(args[0]), side = s >> 1, single = this.battle.gameType === 'singles';
		const max = (i: number) => this.battle.sides[i >> 1].active[i & 1]?.maxhp || 1;
		const from = kw.from || '', fname = bare(from), fid = toID(fname);
		const isItem = from.startsWith('item:'), isAbility = from.startsWith('ability:');
		const v: Record<string, string> = {
			POKEMON: this.who(args[0]), NICKNAME: (args[0] || '').replace(/^p[12][ab]?: ?/, ''), TARGET: this.who(args[0]), SOURCE: this.who(kw.of || ''),
			EFFECT: fname, MOVE: fname, ITEM: fname, ABILITY: fname,
		};
		const put = (...f: (string | number)[]) => {
			if (f[0] === 'out' || f[0] === 'swap') this.now[f[1] as number] = [f[5] as number, f[6] as number];
			else if (f[0] === 'hit' || f[0] === 'hp') this.now[f[1] as number] = [f[2] as number, f[3] as number];
			out.push(f.join('\t'));
		};
		const say = (t: string | undefined, extra?: Record<string, string>) => { if (t && !kw.silent) put('say', fill(t, { ...v, ...extra })); };
		const ability = (ref: string, n: string) => { if (n) { const w = this.who(ref); put('say', `[${w.charAt(0).toUpperCase() + w.slice(1)}: ${n}]`); } };
		const cause = (ref: string) => { if (isAbility) ability(ref, fname); };

		switch (kind) {
		case 'switch': case 'drag': case 'replace': {
			const [h, m, st] = args[2] || !this.now[s] ? this.hp(args[2]) : [...this.now[s], this.battle.sides[side].active[s & 1]?.status.replace('fnt', '') || ''] as [number, number, string], name = v.NICKNAME, t = this.teams[side].names.indexOf(name);
			if (kind !== 'replace' && this.shown[s] && !this.gone[s]) {
				if (kind === 'switch') put('say', side ? `The opponent called ${this.shown[s]} back!` : `${this.shown[s]}, come back!`);
				put('back', s);
			}
			this.shown[s] = name; this.gone[s] = false; this.looks[s] = 0;
			put('say', kind === 'drag' ? `${name} was dragged out!` : kind === 'replace' ? `${name}'s illusion wore off!` : side ? `The opponent sent out ${name}!` : `Go, ${name}!`);
			put(kind === 'replace' ? 'swap' : 'out', s, t, this.teams[side].forms[t] ?? 0, name, h, m || max(s), st);
			break;
		}
		case 'move': {
			const id = toID(args[1]), m = Dex.mod('champions').moves.get(id), foes = s >= 2 ? 0 : 2;
			this.user = s; this.eff = [1, 1, 1, 1]; this.crit = [false, false, false, false];
			let mask = 0;
			if (kw.spread && kw.spread !== '.') for (const x of kw.spread.split(',')) mask |= 1 << this.slot(x + ':');
			else if (['allAdjacentFoes', 'allAdjacent', 'foeSide', 'all'].includes(m.target)) mask = 3 << foes;
			else if (!['self', 'allySide', 'allyTeam', 'allies'].includes(m.target)) { const t = this.slot(args[2] || ''); if (t >= 0 && t !== s) mask = 1 << t; }
			if (single) mask &= 5;
			say('{POKEMON} used {MOVE}!', { MOVE: args[1] });
			if (!kw.still || m.flags.charge) put('move', s, mask, moveKind(id), m.type, args[1]);
			break;
		}
		case '-supereffective': this.eff[s] = 2; break;
		case '-resisted': this.eff[s] = 0; break;
		case '-crit': this.crit[s] = true; break;
		case '-damage': {
			const [h, m] = this.hp(args[1]), mx = m || max(s);
			if (!from) {
				put('hit', s, h, mx, this.eff[s], this.crit[s] ? 1 : 0);
				if (this.crit[s]) put('say', 'A critical hit!');
				if (this.eff[s] === 2) put('say', "It's super effective!"); else if (this.eff[s] === 0) put('say', "It's not very effective...");
				this.eff[s] = 1; this.crit[s] = false;
				break;
			}
			cause(kw.of || args[0]);
			put('hp', s, h, mx, 0);
			if (kw.partiallytrapped) say('{POKEMON} is hurt by {MOVE}!');
			else say(find('damage', fid) || (isItem ? (kw.of && this.slot(kw.of) !== s ? "{POKEMON} was hurt by {SOURCE}'s {ITEM}!" : '{POKEMON} was hurt by its {ITEM}!') : '{POKEMON} was hurt!'));
			break;
		}
		case '-heal': {
			const [h, m] = this.hp(args[1]);
			if (s < 0) { put('say', `${v.NICKNAME} was revived!`); break; }        // Revival Blessing, in its ball
			cause(args[0]);
			put('hp', s, h, m || max(s), 1);
			if (fid === 'drain') say('{SOURCE} had its energy drained!');
			else say(find('heal', fid) || (isItem ? '{POKEMON} restored HP using its {ITEM}!' : '{POKEMON} had its HP restored.'), { NICKNAME: kw.wisher || v.NICKNAME });
			break;
		}
		case '-sethp': {
			const [h, m] = this.hp(args[1]);
			put('hp', s, h, m || max(s), 0);
			if (s === this.user) say(find('activate', 'painsplit'));
			break;
		}
		case '-miss': {
			const t = this.slot(args[1] || '');
			if (t >= 0) put('miss', t);
			say(args[1] ? '{TARGET} avoided the attack!' : "{SOURCE}'s attack missed!", { TARGET: this.who(args[1]), SOURCE: this.who(args[0]) });
			break;
		}
		case '-immune': cause(kw.of || args[0]); put('immune', s); say("It doesn't affect {POKEMON}..."); break;
		case '-fail': {
			const st = toID(args[1]);
			put('fail', s);
			if (['brn', 'par', 'psn', 'tox', 'slp', 'frz'].includes(st)) say(find('alreadyStarted', st));
			else if (st === 'unboost') say(args[2] ? "{POKEMON}'s {STAT} was not lowered!" : "{POKEMON}'s stats were not lowered!", { STAT: statName(args[2]) });
			else say(find('fail', args[1] || '') || 'But it failed!');
			break;
		}
		case '-block':
			put('fail', s);
			if (args[1]?.startsWith('ability:')) ability(kw.of || args[0], bare(args[1]));
			say(find('block', args[1]) || "It doesn't affect {POKEMON}...");
			break;
		case '-notarget': case '-nothing': say('But nothing happened!'); break;
		case '-ohko': say("It's a one-hit KO!"); break;
		case '-hitcount': say(`The Pokémon was hit ${args[1]} time${args[1] === '1' ? '' : 's'}!`); break;
		case '-status':
			cause(kw.of || args[0]);
			put('status', s, args[1]);
			say(fid === 'rest' ? find('startFromRest', 'slp') : (isItem && find('startFromItem', args[1])) || find('start', args[1]));
			break;
		case '-curestatus': if (s >= 0) { cause(args[0]); put('status', s, ''); say((isItem && find('endFromItem', args[1])) || find('end', args[1])); } break;
		case '-cureteam':
			for (const x of single ? [s] : [s, s ^ 1]) put('status', x, '');
			put('say', 'The team was cured of its status conditions!');
			break;
		case '-boost': case '-unboost': {
			const n = Math.min(3, +args[2] || 0), up = kind === '-boost';
			cause(args[0]);
			if (n) put('boost', s, args[1], up ? n : -n);
			say(n === 0 ? `{POKEMON}'s {STAT} won't go any ${up ? 'higher' : 'lower'}!`
				: `{POKEMON}'s {STAT} ${(up ? ['rose', 'rose sharply', 'rose drastically'] : ['fell', 'harshly fell', 'severely fell'])[n - 1]}!`, { STAT: statName(args[1]) });
			break;
		}
		case '-setboost': cause(args[0]); put('boost', s, args[1], 3); say(find('boost', fid) || '{POKEMON} maxed its {STAT}!', { STAT: statName(args[1]) }); break;
		case '-swapboost': say('{POKEMON} switched stat changes with its target!'); break;
		case '-invertboost': say('All stat changes on {POKEMON} were inverted!'); break;
		case '-copyboost': say("{POKEMON} copied {TARGET}'s stat changes!", { TARGET: this.who(args[1]) }); break;
		case '-clearboost': case '-clearpositiveboost': say("{POKEMON}'s stat changes were removed!"); break;
		case '-clearnegativeboost': say("{POKEMON}'s lowered stats returned to normal!"); break;
		case '-clearallboost': say('All stat changes were eliminated!'); break;
		case '-weather': {
			const w = toID(args[0]);
			if (kw.upkeep) break;
			if (w === 'none') { const p = this.weather; this.weather = ''; put('weather', ''); say(find('end', p)); break; }
			this.weather = w;
			cause(kw.of || '');
			put('weather', w);
			say(find('start', w));
			break;
		}
		case '-fieldstart': cause(kw.of || ''); say(find('start', args[0]), { POKEMON: this.who(kw.of || '') }); break;
		case '-fieldend': say(find('end', args[0])); break;
		case '-fieldactivate': say(find('activate', args[0])); break;
		case '-sidestart': case '-sideend': {
			const foe = args[0].startsWith('p2');
			say(find(kind === '-sidestart' ? 'start' : 'end', args[1]), {
				TEAM: foe ? 'the opposing team' : 'your team', PARTY: foe ? 'the opposing Pokémon' : 'your ally Pokémon', POKEMON: this.who(kw.of || ''),
			});
			break;
		}
		case '-start': {
			const e = toID(bare(args[1]));
			cause(args[0]);
			if (e === 'typechange') say(`{POKEMON} transformed into the ${args[2]} type!`);
			else if (e === 'typeadd') say(`${args[2]} type was added to {POKEMON}!`);
			else if (/^perish\d/.test(e)) say(`{POKEMON}'s perish count fell to ${e.slice(6)}.`);
			else if (kw.fatigue) say('{POKEMON} became confused due to fatigue!');
			else if (!kw.upkeep) say(find('start', args[1]), { MOVE: args[2] || '', TYPE: args[2] || '', ABILITY: args[2] || fname });
			break;
		}
		case '-end': if (kw.partiallytrapped) say('{POKEMON} was freed from {MOVE}!', { MOVE: bare(args[1]) }); else say(find('end', args[1])); break;
		case '-activate': {
			const what = args[1] || '', e = toID(bare(what));
			if (PROTECT.includes(e)) put('protect', s);
			if (what.startsWith('ability:')) ability(args[0], bare(what));
			say(find('activate', what) || find('block', what), {
				MOVE: kw.move || args[2] || '', ITEM: what.startsWith('item:') ? bare(what) : args[2] || '', TARGET: this.who(kw.of || args[2] || ''), SOURCE: this.who(kw.of || ''),
				ABILITY: kw.ability || args[2] || '', NUMBER: kw.number || args[2] || '',
			});
			break;
		}
		case '-ability':
			ability(args[0], args[1]);
			if (fid === 'trace') say("It traced {SOURCE}'s {ABILITY}!", { ABILITY: args[1] });
			else say(find('start', args[1]), { ABILITY: args[1] });
			break;
		case '-endability': say("{POKEMON}'s Ability was suppressed!"); break;
		case '-item':
			cause(args[0]);
			say(from ? find(['thief', 'covet', 'magician', 'pickpocket'].includes(fid) ? 'takeItem' : 'activate', fid) || '{POKEMON} obtained {ITEM}.' : find('start', args[1]), { ITEM: args[1] });
			break;
		case '-enditem': {
			const it = { ITEM: args[1], MOVE: fname };
			if (kw.eat) say(kw.weaken ? "{POKEMON}'s {ITEM} lessened the damage it took!" : '{POKEMON} ate its {ITEM}!', it);
			else if (fid === 'knockoff') say("{SOURCE} knocked off {POKEMON}'s {ITEM}!", it);
			else if (fid === 'stealeat') say("{SOURCE} stole and ate {POKEMON}'s {ITEM}!", it);
			else say(from ? find('removeItem', fid) || '{POKEMON} lost its {ITEM}!' : find('end', args[1]) || find('activate', args[1]) || '{POKEMON} used its {ITEM}!', it);
			break;
		}
		case '-transform': {
			const t = this.slot(args[1] || ''), i = this.teams[t >> 1]?.names.indexOf(this.shown[t]);
			put('look', s, t >= 0 && i >= 0 ? this.looks[t] || this.teams[t >> 1].forms[i] : 0);
			if (t >= 0 && i >= 0) this.looks[s] = this.looks[t] || this.teams[t >> 1].forms[i];
			say(`{POKEMON} transformed into ${(args[1] || '').replace(/^p[12][ab]?: ?/, '')}!`);
			break;
		}
		case '-formechange': case 'detailschange': put('form', s); say(find('transform', fid) || '{POKEMON} transformed!'); break;
		case '-prepare': say(find('prepare', args[1])); break;
		case '-singleturn': case '-singlemove': say(find('start', args[1]) || find('activate', args[1]), { TARGET: this.who(kw.of || '') }); break;
		case '-message': case 'message': if (!/RNG/.test(args[0])) put('say', fill(args[0], v)); break;
		case 'cant': {
			const r = toID(bare(args[1]));
			put('cant', s, r);
			if (args[1]?.startsWith('ability:')) ability(args[0], bare(args[1]));
			say(find('cant', r) || (args[2] ? '{POKEMON} cannot use {MOVE}!' : "{POKEMON} can't move!"), { MOVE: args[2] || '' });
			break;
		}
		case 'faint': this.gone[s] = true; say('{POKEMON} fainted!'); put('faint', s); break;
		case 'turn': put('turn', args[0]); break;
		case 'win': put('win', args[0] === this.battle.sides[0].name ? 0 : 1); break;
		case 'tie': put('win', 2); break;
		}
	}
}
