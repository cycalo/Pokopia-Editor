// Battle messages: Showdown's English texts (data/text, MIT), filled in for the events of a battle.
import { TEXT } from 'ps:text';
import { toID } from '@ps/sim/dex';

const T: Record<string, Record<string, string>> = TEXT;
const STATS: Record<string, string> = { atk: 'Attack', def: 'Defense', spa: 'Sp. Atk', spd: 'Sp. Def', spe: 'Speed', accuracy: 'accuracy', evasion: 'evasiveness' };
export const statName = (s: string) => STATS[s] || s;

// The text `key` of one of the ids (a move, ability, item or condition), else undefined
export function find(key: string, ...ids: string[]): string | undefined {
	for (let id of ids) {
		if (!id) continue;
		id = toID(id.replace(/^(move|ability|item): ?/, ''));
		for (let n = 0, k = key; n < 4; n++) {
			const t = T[id]?.[k];
			if (t === undefined) break;
			if (!t.startsWith('#')) return t;
			const [to, other] = t.slice(1).split('.');
			id = to; if (other) k = other;
		}
	}
	return undefined;
}
export function fill(t: string, v: Record<string, string>): string {
	t = t.replace(/\{INFLECT:(\w+):s=([^:}]*):p=([^}]*)\}/g, (_, n, s, p) => (n === 'NUMBER' ? v.NUMBER === '1' : !/s$/.test(v[n] || '')) ? s : p)
		.replace(/\{(\w+)\}/g, (_, n) => v[n] ?? '').replace(/\*\*/g, '').replace(/\s*\n\s*/g, ' ').trim();
	t = t.replace(/^\((.*)\)$/, '$1').replace(/^\[(.*)\]$/, '$1');
	return t.charAt(0).toUpperCase() + t.slice(1);
}
