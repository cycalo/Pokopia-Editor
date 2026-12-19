// Lets the candidate builds (build/candidates.json) battle in random teams, keeps the best of each Pokemon and gives it a strength
// number. Writes data/builds.json. Usage: node tools/rate_builds.mjs [--first 200000] [--second 120000] [--workers 20]
// (first: node engine/bundle.mjs --entry rate.ts --out rate.js, and make_builds.mjs)
// The number works like a chess rating: 100 more, as the mean of a team, wins about 64 % of battles.
import fs from 'node:fs';
import path from 'node:path';
import vm from 'node:vm';
import { fileURLToPath } from 'node:url';
import { Worker, isMainThread, parentPort, workerData } from 'node:worker_threads';

const ROOT = path.join(path.dirname(fileURLToPath(import.meta.url)), '..');
const arg = (n, d) => { const i = process.argv.indexOf('--' + n); return i < 0 ? d : +process.argv[i + 1]; };
const TEAM = { singles: 3, doubles: 4 };

if (!isMainThread) {
	const R = vm.runInThisContext(fs.readFileSync(path.join(ROOT, 'build/rate.js'), 'utf8') + ';Stadium');
	let seed = workerData.seed;
	const rnd = () => { seed = (Math.imul(seed, 1103515245) + 12345) >>> 0; return (seed >>> 8) / 0x1000000; };
	for (let i = 0; i < 9; i++) rnd();
	parentPort.on('message', ({ mode, list, games }) => {
		const n = TEAM[mode], out = [];
		for (let g = 0; g < games; g++) {
			const pick = [];
			while (pick.length < 2 * n) { const i = Math.floor(rnd() * list.length), half = pick.length < n ? pick : pick.slice(n); if (!half.some(j => list[j].num === list[i].num)) pick.push(i); }
			const team = ids => R.withItems(ids.map(i => ({ form: 0, row: list[i].row, b: { ...list[i].b, rating: 0 } })));
			try { out.push([pick, R.fight(mode, team(pick.slice(0, n)), team(pick.slice(n)), [1, 1], rnd, 1e9).won]); } catch (e) { out.push([pick, -1, String(e?.stack).slice(0, 300)]); }
		}
		parentPort.postMessage({ out, errors: R.errors.splice(0).length, refused: R.refused.splice(0).length });
	});
} else {
	const rows = JSON.parse(fs.readFileSync(path.join(ROOT, 'build/candidates.json'), 'utf8'));
	const D = vm.runInThisContext(fs.readFileSync(path.join(ROOT, 'build/rate.js'), 'utf8') + ';Stadium').Dex.mod('champions');
	const workers = Array.from({ length: arg('workers', 20) }, (_, i) => new Worker(fileURLToPath(import.meta.url), { workerData: { seed: i * 7919 + 17 } }));
	const trouble = { crashed: 0, errors: 0, refused: 0, first: '' };

	async function rate(mode, list, games, kStart, kEnd) {                  // every battle moves the ratings of all who took part
		let left = games, done = 0;
		const n = TEAM[mode], t0 = Date.now();
		await Promise.all(workers.map(w => new Promise(stop => {
			const more = () => { if (left <= 0) { w.off('message', got); stop(); return; } const g = Math.min(200, left); left -= g; w.postMessage({ mode, list, games: g }); };
			const got = ({ out, errors, refused }) => {
				trouble.errors += errors; trouble.refused += refused;
				for (const [pick, won, why] of out) {
					if (won < 0) { trouble.crashed++; trouble.first ||= why; continue; }
					const mean = ids => ids.reduce((a, i) => a + list[i].r, 0) / n;
					const p = 1 / (1 + 10 ** ((mean(pick.slice(n)) - mean(pick.slice(0, n))) / 400));
					const k = kStart + (kEnd - kStart) * done++ / games;
					pick.forEach((i, j) => { list[i].r += (j < n ? 1 : -1) * k * (won - p); list[i].n++; });
				}
				more();
			};
			w.on('message', got); more();
		})));
		const m = list.reduce((a, x) => a + x.r, 0) / list.length;
		for (const x of list) x.r += 1000 - m;
		console.log(`${mode}: ${list.length} builds, ${done} battles, ${((Date.now() - t0) / 1000).toFixed(0)} s, ratings ${Math.min(...list.map(x => x.r)).toFixed(0)} to ${Math.max(...list.map(x => x.r)).toFixed(0)}`);
	}
	// shared by two forms of one species: one entry
	const result = {};
	for (const mode of ['singles', 'doubles']) {
		const seen = new Map(), list = [];
		for (const row of Object.values(rows)) {
			if (seen.has(row.species)) continue;
			seen.set(row.species, row[mode].map((b, i) => { const e = { row: { name: row.name, species: row.species }, b, num: D.species.get(row.species).num, r: 1000, n: 0, i }; list.push(e); return e; }));
		}
		await rate(mode, list, arg('first', 200000), 60, 10);
		const best = [];
		for (const [species, es] of seen) {                              // a build people really use needs a clear reason to be dropped
			const score = e => e.r + (/^gen9/.test(e.b.from) ? 40 : 0);
			es.sort((a, b) => score(b) - score(a));
			best.push(es[0]); seen.set(species, es[0]);
		}
		await rate(mode, best, arg('second', 120000), 24, 6);
		for (const [form, row] of Object.entries(rows)) {
			const e = seen.get(row.species), { from, ...b } = e.b;
			result[form] ||= { name: row.name, species: row.species, ...(row.gender ? { gender: row.gender } : {}), ...(row.special ? { special: true } : {}) };
			result[form][mode] = { ...b, rating: Math.round(e.r), from };
		}
		const order = [...best].sort((a, b) => b.r - a.r);
		console.log('  strongest', order.slice(0, 12).map(e => `${e.row.name} ${e.r.toFixed(0)}`).join(', '));
		console.log('  weakest', order.slice(-12).map(e => `${e.row.name} ${e.r.toFixed(0)}`).join(', '));
		const kept = best.filter(e => e.i === 0).length;
		console.log(`  first choice kept for ${kept} of ${best.length}`);
	}
	fs.mkdirSync(path.join(ROOT, 'data'), { recursive: true });
	fs.writeFileSync(path.join(ROOT, 'data/builds.json'), '{\n' + Object.entries(result).map(([k, v]) => `"${k}": ${JSON.stringify(v)}`).join(',\n') + '\n}\n');
	console.log('trouble', trouble);
	for (const w of workers) w.terminate();
}
