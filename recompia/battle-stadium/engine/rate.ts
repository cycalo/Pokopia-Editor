// For tools/rate_builds.mjs: whole battles between two sides played by the engine's own opponent.
import { Battle } from '@ps/sim/battle';
import { errors, Mind, TUNE } from './ai';
export { Battle, errors, Mind, TUNE };
import { set, type Member } from './teams';
export { withItems, foeTeam, memberOf, STEP } from './teams';
export { Dex, toID } from '@ps/sim/dex';
export { set };

// 1: the first side won, 0: the second, 0.5: a draw
export function fight(mode: string, a: Member[], b: Member[], levels: [number, number], rnd: () => number, budget = 400): { won: number; turns: number } {
	const four = () => Math.floor(rnd() * 0x10000);
	const name = (t: Member[], x: string) => t.map((m, i) => ({ ...set(m), name: x + i }));
	const battle = new Battle({ formatid: ('stadium' + mode) as any, seed: `${four()},${four()},${four()},${four()}` as any });
	battle.setPlayer('p1', { name: 'A', team: name(a, 'a') });
	battle.setPlayer('p2', { name: 'B', team: name(b, 'b') });
	for (let n = 0; n < 400 && !battle.ended && battle.turn < 100; n++) {
		const choices = [0, 1].map(s => {
			const r: any = battle.sides[s].activeRequest;
			if (!r || r.wait) return '';
			const m = new Mind(battle, s, levels[s], rnd, budget);
			while (!m.step(1000)) { /* until it has decided */ }
			return m.thought.choice;
		});
		choices.forEach((c, i) => {
			const s = battle.sides[i], r: any = s.activeRequest;
			if (!r || r.wait) return;
			if (!s.choose(c) || !s.isChoiceDone()) { refused.push(`${c}: ${s.choice.error}`); s.clearChoice(); s.autoChoose(); }
		});
		battle.commitChoices();
	}
	const turns = battle.turn;
	if (!battle.ended) {                                               // too long: the side with more left
		const left = battle.sides.map(s => s.pokemon.reduce((x, p) => x + p.hp / p.maxhp, 0));
		return { won: left[0] === left[1] ? 0.5 : left[0] > left[1] ? 1 : 0, turns };
	}
	return { won: battle.winner === 'A' ? 1 : battle.winner === 'B' ? 0 : 0.5, turns };
}
export const refused: string[] = [];
