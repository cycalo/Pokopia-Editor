// Writes data/candidates.json: for every Pokemon of the game one or more builds for singles and for doubles.
// rate_builds.mjs then lets the candidates battle, keeps the best one of each and writes data/builds.json.
// Usage: node tools/make_builds.mjs --stats <folder with Smogon chaos files> --showdown <checkout>
// (first: node engine/bundle.mjs --entry tools.ts --out tools.js --learnsets)
// Sources, the first that knows the Pokemon wins: Champions usage, other current usage, Showdown's random battle sets,
// the evolved form's build, the best moves it can learn.
import fs from 'node:fs';
import path from 'node:path';
import vm from 'node:vm';
import { fileURLToPath } from 'node:url';

const ROOT = path.join(path.dirname(fileURLToPath(import.meta.url)), '..');
const arg = (n, d) => { const i = process.argv.indexOf('--' + n); return i < 0 ? d : process.argv[i + 1]; };
const STATS = arg('stats'), PS = arg('showdown', process.env.SHOWDOWN);
const json = p => JSON.parse(fs.readFileSync(p, 'utf8'));
const { Dex, toID } = vm.runInThisContext(fs.readFileSync(path.join(ROOT, 'build/tools.js'), 'utf8') + ';Stadium');
const D = Dex.mod('champions'), B = Dex.mod('gen9');

// ---- the game's Pokemon
const LISTS = path.join(ROOT, '../../mods/play-as-pokemon');
const forms = { ...json(path.join(LISTS, 'pokemon.json')), ...json(path.join(LISTS, 'forms_3.0.0.json')).pokemon };
const STAND_IN = {
	Peakychu: 'Pikachu', Mosslax: 'Snorlax', Smearguru: 'Smeargle', Tinkmaster: 'Tinkaton',
	'Professor Tangrowth': 'Tangrowth', 'Chef Dente': 'Greedent', 'DJ Rotom': 'Rotom',
};
const SECOND = {
	'Frillish (2)': 'Frillish', 'Jellicent (2)': 'Jellicent', 'Gastrodon (2)': 'Gastrodon-East', 'Shellos (2)': 'Shellos-East',
	'Tatsugiri (2)': 'Tatsugiri-Droopy', 'Tatsugiri (3)': 'Tatsugiri-Stretchy', 'Toxtricity (2)': 'Toxtricity-Low-Key',
};

// ---- moves
const ids = s => new Set(s.trim().split(/\s+/));
const CHARGE = ids(`hyperbeam gigaimpact skyattack solarbeam solarblade razorwind skullbash freezeshock iceburn frenzyplant hydrocannon
	blastburn rockwrecker roaroftime prismaticlaser eternabeam meteorassault dig dive fly bounce phantomforce shadowforce skydrop geomancy`);
const BAD = ids(`focuspunch dreameater synchronoise lastresort explosion selfdestruct mistyexplosion finalgambit memento healingwish lunardance
	fling naturalgift spitup swallow stockpile futuresight doomdesire beatup snore sleeptalk steelroller belch doubleshock burnup chloroblast
	struggle hiddenpower holdhands celebrate teatime batonpass teleport uproar bide counter mirrorcoat metalburst comeuppance endeavor present
	magnitude rollout iceball furycutter falseswipe holdback curse thrash petaldance outrage perishsong happyhour splash fissure horndrill guillotine sheercold`);
const SETUP_P = ids('swordsdance dragondance bulkup bellydrum coil shiftgear howl victorydance honeclaws tidyup sharpen');
const SETUP_S = ids('nastyplot calmmind quiverdance tailglow takeheart');
const SETUP_ATK = new Set([...SETUP_P, ...SETUP_S, ...ids('shellsmash workup growth clangoroussoul filletaway noretreat')]);
const SETUP = new Set([...SETUP_ATK, ...ids('curse agility rockpolish autotomize irondefense amnesia cosmicpower acidarmor cottonguard stuffcheeks')]);
const HEAL = ids(`recover roost softboiled slackoff milkdrink healorder synthesis moonlight morningsun shoreup strengthsap rest wish lifedew
	junglehealing lunarblessing`);
const PROTECT = ids('protect detect spikyshield kingsshield banefulbunker silktrap burningbulwark obstruct endure');
const HAZARD = ids('stealthrock spikes toxicspikes stickyweb');
const STATUS = ids('willowisp thunderwave toxic sleeppowder spore hypnosis sing yawn glare stunspore lovelykiss darkvoid poisonpowder poisongas grasswhistle confuseray');
const SITUATIONAL = ids('defog healbell aromatherapy roar whirlwind haze lightscreen reflect raindance sunnyday sandstorm snowscape hail');
const OFF_SIDE = ids(`foulplay bodypress knockoff uturn icywind rapidspin nuzzle fakeout superfang seismictoss nightshade voltswitch flipturn
	electroweb snarl mortalspin`);
const WEATHER = ids('weatherball solarbeam solarblade auroraveil');
const CHOICE = ids('choiceband choicespecs choicescarf');

const legalMove = (m, champ) => m.exists && !m.isZ && !m.isMax && !['LGPE', 'CAP', 'Future', 'Gmax'].includes(m.isNonstandard) && (!champ || !m.isNonstandard);
// what it, its earlier stages and (for a form) its base form can learn
const learnCache = new Map();
function learnable(sp, champ) {
	const key = sp.id + champ;
	if (learnCache.has(key)) return learnCache.get(key);
	const out = new Set(), dex = champ ? D : B, seen = new Set();
	const visit = s => {
		if (!s?.exists || seen.has(s.id)) return;
		seen.add(s.id);
		for (const id in dex.species.getLearnsetData(s.id).learnset || {}) out.add(id);
		if (s.prevo && !champ) visit(B.species.get(s.prevo));
		if (s.name !== s.baseSpecies) visit(B.species.get(s.baseSpecies));
	};
	visit(sp);
	learnCache.set(key, out);
	return out;
}

const SKIN = { aerilate: 'Flying', pixilate: 'Fairy', refrigerate: 'Ice', galvanize: 'Electric' };
const moveType = (m, ability) => (m.type === 'Normal' && SKIN[ability]) || m.type;
// How good an attack is for this Pokemon by itself (no usage data): power with accuracy, its type, its stats and its drawbacks
function attackValue(sp, m, ability) {
	if (m.category === 'Status') return 0;
	let bp = m.basePower;
	if (['return', 'frustration'].includes(m.id)) bp = 102;
	else if (['lowkick', 'grassknot', 'heavyslam', 'heatcrash', 'gyroball', 'electroball'].includes(m.id)) bp = 65;
	else if (['seismictoss', 'nightshade'].includes(m.id)) return Math.max(20, 130 - Math.max(sp.baseStats.atk, sp.baseStats.spa)) * 0.6;
	else if (['superfang', 'naturesmadness', 'ruination'].includes(m.id)) return 45;
	else if (m.id === 'knockoff') bp = 90;
	else if (m.id === 'acrobatics') bp = 80;
	if (!bp) return 0;
	if (m.multihit) bp *= Array.isArray(m.multihit) ? (ability === 'skilllink' ? 5 : 3) : m.multihit;
	let v = bp * (m.accuracy === true ? 1 : m.accuracy / 100);
	if (CHARGE.has(m.id)) v *= ['solarbeam', 'solarblade'].includes(m.id) && ability === 'drought' ? 1 : 0.35;
	if (BAD.has(m.id)) v *= ['outrage', 'petaldance', 'thrash'].includes(m.id) ? 0.6 : 0.15;
	if (m.recoil) v *= 0.9;
	if (m.self?.boosts && Object.values(m.self.boosts).some(x => x < -1)) v *= ability === 'contrary' ? 1.6 : 0.75;
	if (m.drain) v *= 1.25;
	if (m.priority > 0) v *= 1.5; else if (m.priority < 0) v *= 0.7;
	if (m.id === 'suckerpunch') v *= 0.8;
	if (['rapidspin', 'uturn', 'voltswitch', 'flipturn'].includes(m.id)) v *= 1.15;
	if (m.secondary) v *= 1 + (m.secondary.chance || 0) / 400;
	const type = moveType(m, ability), fl = m.flags;
	if (type !== m.type) v *= 1.2;
	if (ability === 'technician' && m.basePower <= 60) v *= 1.5;
	if (ability === 'ironfist' && fl.punch) v *= 1.2;
	if (ability === 'strongjaw' && fl.bite) v *= 1.5;
	if (ability === 'sheerforce' && m.secondary) v *= 1.3;
	if (ability === 'toughclaws' && fl.contact) v *= 1.3;
	if (ability === 'sharpness' && fl.slicing) v *= 1.5;
	if (ability === 'megalauncher' && fl.pulse) v *= 1.5;
	if (sp.types.includes(type)) v *= ability === 'adaptability' ? 2 : 1.5;
	const atk = sp.baseStats.atk * (['hugepower', 'purepower'].includes(ability) ? 2 : ['hustle', 'gorillatactics'].includes(ability) ? 1.5 : 1);
	return v * (m.id === 'bodypress' ? sp.baseStats.def : m.id === 'foulplay' ? 85 : m.category === 'Physical' ? atk : sp.baseStats.spa) / 100;
}

// Four moves that fit together. want: {move id: weight 0..1}
function pickMoves(sp, want, ability, mode, champ, item) {
	const pool = Object.entries(want).map(([id, w]) => ({ m: D.moves.get(id), w })).filter(x => legalMove(x.m, champ));
	const side = { Physical: 0, Special: 0 };
	for (const { m, w } of pool) {
		if (m.category !== 'Status') side[m.category] += w * (attackValue(sp, m, ability) || 1);
		if (SETUP_P.has(m.id)) side.Physical += w * 60;
		if (SETUP_S.has(m.id)) side.Special += w * 60;
	}
	const main = side.Physical >= side.Special ? 'Physical' : 'Special';
	const mixed = Math.min(side.Physical, side.Special) / Math.max(side.Physical, side.Special, 1e-9);
	const type = m => moveType(m, ability), got = [];
	while (got.length < 4) {
		let best = null, bs = 0;
		for (const { m, w } of pool) {
			if (got.includes(m)) continue;
			const attacks = got.filter(g => g.category !== 'Status'), status = got.filter(g => g.category === 'Status'), left = 4 - got.length;
			let s = w;
			if (WEATHER.has(m.id) && !/^(drought|drizzle|snowwarning|sandstream|orichalcumpulse)$/.test(ability) && !want.sunnyday) s *= 0.15;
			if (m.category !== 'Status') {
				const same = attacks.find(g => type(g) === type(m));
				if (same) s *= (m.priority > 0) !== (same.priority > 0) ? 0.45 : 0.08;
				if (m.category !== main && mixed < 0.5 && !OFF_SIDE.has(m.id)) s *= got.some(g => SETUP_ATK.has(g.id)) ? 0.1 : 0.4;
				if (!attacks.some(g => sp.types.includes(type(g))) && sp.types.includes(type(m)) && left <= 2) s += 1;
				if (!attacks.length && left <= 2) s += 1;
				if (got.some(g => SETUP_ATK.has(g.id)) && attacks.length < 2) s *= 1.5;
			} else {
				if (CHOICE.has(item) || item === 'assaultvest') continue;
				if (status.length >= 2 && !attacks.length) s *= 0.02;
				if (status.length >= 3) s *= 0.02;
				if (SETUP.has(m.id)) {
					if (got.some(g => SETUP.has(g.id))) s *= 0.05;
					if ((SETUP_P.has(m.id) && main === 'Special') || (SETUP_S.has(m.id) && main === 'Physical')) s *= 0.02;
					if (left === 1 && attacks.length < 2 && SETUP_ATK.has(m.id)) s *= 0.3;
				}
				for (const set of [HEAL, PROTECT]) if (set.has(m.id) && got.some(g => set.has(g.id))) s *= 0.02;
				if (STATUS.has(m.id) && got.some(g => STATUS.has(g.id))) s *= 0.15;
				if (HAZARD.has(m.id)) s *= mode === 'doubles' ? 0.15 : 0.5;       // battles are short: hazards pay off less
				if (SITUATIONAL.has(m.id)) s *= 0.5;
				if (m.id === 'rest') s *= 0.4;
			}
			if (BAD.has(m.id)) s *= m.id === 'outrage' ? 0.5 : 0.05;
			if (s > bs) { bs = s; best = m; }
		}
		if (!best) break;
		got.push(best);
	}
	return got.map(m => m.id);
}

// ---- items: all legal in Champions, no Mega Stones
const legalItem = id => { const i = D.items.get(id); return i.exists && !i.isNonstandard && !i.megaStone; };
const BOOST = {
	Bug: 'silverpowder', Dark: 'blackglasses', Dragon: 'dragonfang', Electric: 'magnet', Fairy: 'fairyfeather', Fighting: 'blackbelt',
	Fire: 'charcoal', Flying: 'sharpbeak', Ghost: 'spelltag', Grass: 'miracleseed', Ground: 'softsand', Ice: 'nevermeltice', Normal: 'silkscarf',
	Poison: 'poisonbarb', Psychic: 'twistedspoon', Rock: 'hardstone', Steel: 'metalcoat', Water: 'mysticwater',
};
const RESIST = {
	Bug: 'tangaberry', Dark: 'colburberry', Dragon: 'habanberry', Electric: 'wacanberry', Fairy: 'roseliberry', Fighting: 'chopleberry',
	Fire: 'occaberry', Flying: 'cobaberry', Ghost: 'kasibberry', Grass: 'rindoberry', Ground: 'shucaberry', Ice: 'yacheberry', Poison: 'kebiaberry',
	Psychic: 'payapaberry', Rock: 'chartiberry', Steel: 'babiriberry', Water: 'passhoberry',
};
const NEVER = ids('electricseed grassyseed mistyseed psychicseed ejectbutton redcard ironball adrenalineorb bindingband');
// up to 8 items, best first: a team takes the first of each that nobody else on it holds
function itemsFor(sp, moves, sps, ability, want) {
	const ms = moves.map(m => D.moves.get(m)), status = ms.filter(m => m.category === 'Status').length, atk = ms.filter(m => m.category !== 'Status');
	const phys = atk.filter(m => m.category === 'Physical').length, spec = atk.length - phys;
	const bulky = sps.hp >= 20 || sps.def + sps.spd >= 32, out = [];
	const fits = id => {
		if (!legalItem(id) || NEVER.has(id)) return false;
		if (CHOICE.has(id) && (status || moves.includes('fakeout'))) return false;
		if (id === 'assaultvest' && status) return false;
		if (id === 'choiceband' && phys < 3) return false;
		if (id === 'choicespecs' && spec < 3) return false;
		if (id === 'lightball' && sp.baseSpecies !== 'Pikachu') return false;
		if (id === 'leek' && !/fetch/.test(sp.id)) return false;
		if (id === 'flameorb' && !['guts', 'flareboost', 'quickfeet', 'marvelscale', 'magicguard'].includes(ability)) return false;
		if (id === 'toxicorb' && !['poisonheal', 'toxicboost', 'quickfeet', 'magicguard'].includes(ability)) return false;
		if (id === 'lightclay' && !moves.some(m => ['reflect', 'lightscreen', 'auroraveil'].includes(m))) return false;
		if (id === 'terrainextender' && !/surge$/.test(ability)) return false;
		if (['damprock', 'heatrock', 'icyrock', 'smoothrock'].includes(id) && !/^(drizzle|drought|snowwarning|sandstream)$/.test(ability)) return false;
		return true;
	};
	const add = id => { if (id && !out.includes(id) && fits(id)) out.push(id); };
	if (sp.baseSpecies === 'Pikachu') add('lightball');
	if (/fetch/.test(sp.id)) add('leek');
	if (ability === 'guts') add('flameorb');
	if (ability === 'poisonheal') add('toxicorb');
	for (const [id, w] of Object.entries(want || {}).sort((a, b) => b[1] - a[1]).slice(0, 10)) if (w > 0.02) add(id);
	const top = atk.map(m => [attackValue(sp, m, ability), moveType(m, ability)]).sort((a, b) => b[0] - a[0])[0];
	const weak = Object.keys(RESIST).filter(t => B.getImmunity(t, sp.types)).map(t => [B.getEffectiveness(t, sp.types), t]).sort((a, b) => b[0] - a[0])[0];
	if (bulky) { add('sitrusberry'); add('leftovers'); if (sps.def >= 20) add('rockyhelmet'); add('lumberry'); }
	else { if (!status) add('choicescarf'); add('lifeorb'); add('focussash'); }
	add(top && BOOST[top[1]]);
	if (weak && weak[0] > 0) add(RESIST[weak[1]]);
	for (const id of ['sitrusberry', 'leftovers', 'expertbelt', 'lumberry', 'focussash', 'lifeorb', 'shellbell', 'scopelens', 'brightpowder', 'quickclaw']) add(id);
	return out.slice(0, 8);
}

// ---- stat points (Champions: 66 in all, at most 32 each)
const ST = ['hp', 'atk', 'def', 'spa', 'spd', 'spe'];
function toPoints(v, evs) {
	const p = v.map(x => Math.min(32, evs ? (x > 3 ? Math.floor((x + 4) / 8) : 0) : x));
	let sum = p.reduce((a, b) => a + b, 0);
	const order = [...p.keys()].sort((a, b) => p[b] - p[a]);
	while (sum > 66) { const i = order.find(k => p[k] && p[k] < 32) ?? order.find(k => p[k]); p[i]--; sum--; }
	for (const i of [0, ...order.filter(k => p[k]), 2, 4, 5]) while (sum < 66 && p[i] < 32) { p[i]++; sum++; }
	return p;
}
function spreadFor(sp, moves, role) {
	const ms = moves.map(m => D.moves.get(m)), b = sp.baseStats, p = [0, 0, 0, 0, 0, 0];
	const ph = ms.filter(m => m.category === 'Physical' && !['bodypress', 'foulplay', 'seismictoss'].includes(m.id)).length;
	const sc = ms.filter(m => m.category === 'Special' && m.id !== 'nightshade').length;
	const heal = ms.some(m => HEAL.has(m.id)), tr = ms.some(m => m.id === 'trickroom');
	const phys = ph === sc ? b.atk >= b.spa : ph > sc, main = phys ? 1 : 3, attacks = ph + sc > 0;
	const bulk = !attacks || (role ? /Bulky|Support|Wall/.test(role) : (b.hp + b.def + b.spd) / 3 > b.spe + 5 || heal || b.spe < 55);
	if (attacks) p[main] = 32;
	if (bulk) {
		p[0] = 32;
		const d = b.def >= b.spd ? 2 : 4, rest = 66 - p[0] - p[main];
		p[d] = Math.min(32, rest);
		p[6 - d] = rest - p[d];
	} else { p[5] = 32; p[0] = 2; }
	const weakDef = b.def < b.spd ? 'def' : 'spd';
	const plus = !attacks ? (b.def >= b.spd ? 'def' : 'spd') : bulk ? (phys ? 'atk' : 'spa') : b.spe >= 60 && b.spe <= 115 ? 'spe' : phys ? 'atk' : 'spa';
	let minus = tr && bulk ? 'spe' : phys ? (sc ? weakDef : 'spa') : (ph ? weakDef : 'atk');
	if (minus === plus) minus = 'spe';
	return { nature: (D.natures.all().find(n => n.plus === plus && n.minus === minus) || D.natures.get('Hardy')).name, sp: p };
}
const finish = (sp, moves, ability, spread, want, from) => ({
	ability, moves, ...spread, items: itemsFor(sp, moves, Object.fromEntries(ST.map((s, i) => [s, spread.sp[i]])), ability, want), from,
});

// ---- sources
const load = f => { const p = path.join(STATS, f + '.json'); return fs.existsSync(p) ? json(p).data : {}; };
const CH_S = ['gen9championsbssregmc', 'gen9championsou', 'gen9championsuu', 'gen9championsnationaldex'];
const CH_D = ['gen9championsvgc2026regmc', 'gen9championsvgc2026regmcbo3'];
const OTHER_S = ['gen9ou', 'gen9uu', 'gen9ru', 'gen9nu', 'gen9pu', 'gen9zu', 'gen9ubers', 'gen9nationaldex', 'gen9nationaldexuu',
	'gen9nationaldexmonotype', 'gen9nationaldexubers', 'gen9lc'];
const OTHER_D = ['gen9doublesou', 'gen9nationaldexdoubles', 'gen9doublesubers', 'gen9nationaldexdoublesubers'];
const usage = Object.fromEntries([...CH_S, ...CH_D, ...OTHER_S, ...OTHER_D].map(f => [f, load(f)]));
const sets = {};
for (const [k, f] of Object.entries({ cs: 'champions/sets', cd: 'champions/doubles-sets', s9: 'gen9/sets', d9: 'gen9/doubles-sets', lc: 'gen9baby/sets',
	s8: 'gen8/sets', s7: 'gen7/sets', s6: 'gen6/sets', s5: 'gen5/sets' })) sets[k] = json(path.join(PS, 'data/random-battles', f + '.json'));

function fromUsage(sp, files, mode, champ, min) {
	let best = null;
	for (const f of files) {
		const e = usage[f][sp.name] || usage[f][sp.baseSpecies];
		if (!e) continue;
		const w = Object.values(e.Abilities).reduce((a, b) => a + b, 0);
		if (w < min || e['Raw count'] < min) continue;                        // one player's oddities
		if (!best || (!champ && w > best.w)) best = { e, w, f };
		if (champ) break;
	}
	if (!best) return null;
	const { e, w, f } = best, strict = champ && !sp.isNonstandard;
	const share = o => Object.fromEntries(Object.entries(o).filter(([k]) => k && k !== 'nothing' && k !== 'other').map(([k, v]) => [k, v / w]));
	const own = Object.values(sp.abilities).map(toID);
	const ability = Object.entries(share(e.Abilities)).filter(([k]) => own.includes(k)).sort((a, b) => b[1] - a[1])[0]?.[0] || own[0];
	const can = learnable(sp, strict);
	const want = Object.fromEntries(Object.entries(share(e.Moves)).filter(([k]) => !can.size || can.has(k) || sp.id === 'smeargle'));
	const items = share(e.Items), topItem = Object.entries(items).filter(([k]) => legalItem(k)).sort((a, b) => b[1] - a[1])[0]?.[0];
	let moves = pickMoves(sp, want, ability, mode, strict, topItem);
	if (moves.length < 4) moves = pickMoves(sp, want, ability, mode, strict, '');
	if (!moves.length) return null;
	const ms = moves.map(m => D.moves.get(m));
	const ph = ms.some(m => m.category === 'Physical' && !['foulplay', 'bodypress'].includes(m.id)), spc = ms.some(m => m.category === 'Special');
	const spread = Object.entries(share(e.Spreads)).sort((a, b) => b[1] - a[1]).map(([k]) => { const [nature, s] = k.split(':'); return { nature, v: s.split('/').map(Number) }; }).find(({ nature, v }) => {
		const n = D.natures.get(nature), sum = v.reduce((a, b) => a + b, 0);
		if ((n.minus === 'atk' && ph) || (n.minus === 'spa' && spc)) return false;
		if ((ph && !spc && v[3] > v[1]) || (spc && !ph && v[1] > v[3])) return false;
		return champ ? Math.max(...v) <= 32 && sum >= 60 : sum >= 300;
	});
	return finish(sp, moves, ability, spread ? { nature: D.natures.get(spread.nature).name, sp: toPoints(spread.v, !champ) } : spreadFor(sp, moves), items, f);
}
function fromRoles(sp, keys, mode) {
	const out = [];
	for (const k of keys) {
		const roles = sets[k][sp.id]?.sets || sets[k][toID(sp.baseSpecies)]?.sets;
		if (!roles) continue;
		for (const r of roles) {
			const pool = r.movepool.map(toID), ability = toID((r.abilities || [])[0] || sp.abilities[0]);
			const want = Object.fromEntries(pool.map(id => { const m = D.moves.get(id); return [id, m.category === 'Status' ? 0.5 : 0.35 + Math.min(0.5, attackValue(sp, m, ability) / 260)]; }));
			const moves = pickMoves(sp, want, ability, mode, false, '');
			if (moves.length < 4 && pool.length >= 4) continue;
			out.push(finish(sp, moves, ability, spreadFor(sp, moves, r.role), null, `${k}:${r.role}`));
		}
		if (out.length) break;
	}
	return out;
}
const worth = s => Object.fromEntries(s.trim().split(/\s+/).map(x => x.split('=')).map(([k, v]) => [k, +v]));
const STATUS_VALUE = {
	singles: worth(`swordsdance=.75 dragondance=.85 nastyplot=.8 calmmind=.6 quiverdance=.95 shellsmash=.95 bulkup=.55 bellydrum=.4 shiftgear=.8
		recover=.65 roost=.6 softboiled=.65 slackoff=.65 moonlight=.5 synthesis=.5 morningsun=.5 milkdrink=.65 shoreup=.6 strengthsap=.7 spore=.95
		sleeppowder=.65 hypnosis=.4 sing=.3 yawn=.45 willowisp=.6 thunderwave=.55 toxic=.5 glare=.6 stunspore=.4 leechseed=.5 substitute=.3
		protect=.2 encore=.35 taunt=.3 workup=.4 growth=.45 agility=.35 coil=.55 stealthrock=.3 lovelykiss=.55 wish=.4 tailglow=.9 reflect=.3
		lightscreen=.3 charm=.25 confuseray=.25 acidarmor=.3 irondefense=.3 amnesia=.3 rest=.25 destinybond=.3 painsplit=.35 lifedew=.4`),
	doubles: worth(`protect=.9 followme=.85 ragepowder=.85 tailwind=.75 trickroom=.5 spore=.9 sleeppowder=.6 willowisp=.5 thunderwave=.45
		helpinghand=.5 quiverdance=.7 dragondance=.6 swordsdance=.5 nastyplot=.5 calmmind=.4 shellsmash=.6 lifedew=.35 wideguard=.35 quickguard=.2
		partingshot=.6 taunt=.35 encore=.35 yawn=.35 recover=.4 roost=.35 softboiled=.4 slackoff=.4 strengthsap=.45 lightscreen=.35 reflect=.35
		leechseed=.3 charm=.2 coaching=.25 howl=.2 decorate=.6`),
};
function fromLearnset(sp, mode, guide) {
	const can = learnable(sp, false), out = [];
	for (const ability of new Set(Object.values(sp.abilities).map(toID))) {
		const want = {};
		for (const id of can) {
			const m = D.moves.get(id);
			if (!legalMove(m, false)) continue;
			let v = m.category === 'Status' ? STATUS_VALUE[mode][id] || 0.02 : Math.min(0.95, attackValue(sp, m, ability) / 110);
			if (mode === 'doubles' && m.target === 'allAdjacentFoes') v *= 1.25;
			if (mode === 'doubles' && id === 'fakeout') v = 0.7;
			want[id] = v + (guide?.includes(id) ? 0.35 : 0);
		}
		const moves = pickMoves(sp, want, ability, mode, false, '');
		if (moves.length) out.push(finish(sp, moves, ability, spreadFor(sp, moves), null, guide ? 'evolution' : 'learnset'));
	}
	return out;
}

const done = new Map();
function buildsOf(sp, mode) {
	const key = sp.id + mode;
	if (done.has(key)) return done.get(key);
	const S = mode === 'singles', out = [], baby = !sp.prevo && sp.nfe;
	const add = b => { if (b && !out.some(o => o.ability === b.ability && [...o.moves].sort().join() === [...b.moves].sort().join())) out.push(b); };
	add(fromUsage(sp, S ? CH_S : CH_D, mode, true, 150));
	if (!out.length) add(fromUsage(sp, S ? OTHER_S : OTHER_D, mode, false, 150));
	if (!out.length) add(fromUsage(sp, S ? CH_S : CH_D, mode, true, 25));
	for (const b of fromRoles(sp, S ? ['cs', 's9', ...(baby ? ['lc'] : []), 's8', 's7', 's6', 's5'] : ['cd', 'd9', ...(baby ? ['lc'] : [])], mode)) add(b);
	if (!out.length || out.every(b => /^(s[5-8]|lc|gen9lc)/.test(b.from))) {
		const evo = sp.evos?.length ? buildsOf(B.species.get(sp.evos[0]), mode)[0] : null;
		if (evo) for (const b of fromLearnset(sp, mode, evo.moves)) add(b);
		for (const b of fromLearnset(sp, mode, null)) add(b);
	}
	done.set(key, out);
	return out;
}

const result = {}, from = {}, problems = [];
for (const [name, form] of Object.entries(forms).sort((a, b) => a[1] - b[1])) {
	const sp = B.species.get(toID(STAND_IN[name] || SECOND[name] || name));
	if (!sp.exists) { problems.push(name + ': no species'); continue; }
	const row = { name: name.replace(/ \(\d\)$/, ''), species: sp.name, ...(/^(Frillish|Jellicent) \(2\)/.test(name) ? { gender: "F" } : {}), ...(STAND_IN[name] ? { special: true } : {}), singles: buildsOf(sp, 'singles'), doubles: buildsOf(sp, 'doubles') };
	for (const mode of ['singles', 'doubles']) {
		if (!row[mode].length) problems.push(`${name}: no ${mode}`);
		for (const b of row[mode]) {
			if (b.sp.reduce((x, y) => x + y, 0) !== 66 || Math.max(...b.sp) > 32) problems.push(`${name}: points ${b.sp} (${b.from})`);
			if (b.moves.length !== 4 && learnable(sp, false).size > 6) problems.push(`${name}: moves ${b.moves} (${b.from})`);
			if (!b.moves.some(m => D.moves.get(m).category !== 'Status') && learnable(sp, false).size > 6) problems.push(`${name}: no attack (${b.from})`);
			if (b.items.length < 4) problems.push(`${name}: items ${b.items}`);
		}
		const f = `${mode} ${row[mode][0]?.from.replace(/:.*/, '')}`;
		from[f] = (from[f] || 0) + 1;
	}
	result[form] = row;
}
fs.mkdirSync(path.join(ROOT, 'data'), { recursive: true });
fs.writeFileSync(path.join(ROOT, 'build/candidates.json'), '{\n' + Object.entries(result).map(([k, v]) => `"${k}": ${JSON.stringify(v)}`).join(',\n') + '\n}\n');
const n = Object.values(result).reduce((a, r) => a + r.singles.length + r.doubles.length, 0);
console.log(`${Object.keys(result).length} Pokemon, ${n} builds`, from);
console.log(`${problems.length} problems`, problems.slice(0, 40));
