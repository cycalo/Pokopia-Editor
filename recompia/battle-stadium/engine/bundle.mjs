// Bundles Pokemon Showdown's Champions rules (MIT) and our engine into one script for QuickJS: build/engine.js.
// Usage: node bundle.mjs --showdown <checkout of smogon/pokemon-showdown> --esbuild <folder with node_modules/esbuild>
import { createRequire } from 'node:module';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const arg = (n, d) => { const i = process.argv.indexOf('--' + n); return i < 0 ? d : process.argv[i + 1]; };
const PS = path.resolve(arg('showdown', process.env.SHOWDOWN || ''));
const esbuild = createRequire(path.resolve(arg('esbuild', process.env.ESBUILD || HERE), 'x.js'))('esbuild');
const OUT = path.join(HERE, '..', 'build');
const entry = path.join(HERE, arg('entry', 'main.ts'));
const out = path.join(OUT, arg('out', 'engine.js'));
fs.mkdirSync(OUT, { recursive: true });

// What Showdown would load from disk at run time, as static modules: the base data (= gen 9) and the Champions rules.
const TYPES = ['abilities', 'rulesets', 'formats-data', 'items', 'moves', 'natures', 'pokedex', 'pokemongo', 'scripts', 'conditions', 'typechart'];
const CHAMPIONS = ['abilities', 'conditions', 'formats-data', 'items', 'moves', 'rulesets', 'scripts'];
const shim = [
	...TYPES.map((t, i) => `import * as b${i} from ${JSON.stringify(path.join(PS, 'data', t))};`),
	...CHAMPIONS.map((t, i) => `import * as c${i} from ${JSON.stringify(path.join(PS, 'data/mods/champions', t))};`),
	`import { Formats } from ${JSON.stringify(path.join(HERE, 'formats'))};`,
	...(process.argv.includes('--learnsets') ? [`import * as ls0 from ${JSON.stringify(path.join(PS, 'data/learnsets'))};`,
		`import * as ls1 from ${JSON.stringify(path.join(PS, 'data/mods/champions/learnsets'))};`] : []),
	`const M = {`,
	...TYPES.map((t, i) => `'/ps/data/${t}': b${i},`),
	...CHAMPIONS.map((t, i) => `'/ps/data/mods/champions/${t}': c${i},`),
	// battles never look at learnsets (3.7 MB); the build tools do: --learnsets
	process.argv.includes('--learnsets')
		? `'/ps/data/learnsets': ls0, '/ps/data/mods/champions/learnsets': ls1,` : `'/ps/data/learnsets': { Learnsets: {} },`,
	`'/ps/data/aliases': { Aliases: {}, CompoundWordNames: [] }, '/ps/config/formats': { Formats },`,
	`};`,
	`export function psRequire(p) {`,
	`	const q = String(p).replace('/ps/sim/../', '/ps/');`,
	`	if (M[q]) return M[q];`,
	`	const e = new Error('no module ' + q); e.code = 'MODULE_NOT_FOUND'; throw e;`,
	`}`,
].join('\n');

// Showdown's English battle texts without the long descriptions; short descriptions for the menus
process.removeAllListeners('warning');                                // Showdown's package.json has no "type": node says so for every file
const { pathToFileURL } = await import('node:url');
const TEXT = {}, SHORT = {};
for (const f of ['default', 'moves', 'abilities', 'items']) {
	const t = Object.values(await import(pathToFileURL(path.join(PS, 'data/text', f + '.ts')).href))[0];
	for (const id in t) {
		const o = {};
		for (const [k, v] of Object.entries(t[id])) if (typeof v === 'string' && !['name', 'desc', 'shortDesc'].includes(k)) o[k] = v;
		if (Object.keys(o).length && id !== 'ui') TEXT[id] = { ...o, ...TEXT[id] };
		if (f !== 'default' && t[id].shortDesc) SHORT[f[0] + id] = t[id].shortDesc;
	}
}

const plugin = {
	name: 'showdown',
	setup(b) {
		b.onResolve({ filter: /^ps:shim$/ }, () => ({ path: 'shim', namespace: 'ps' }));
		b.onLoad({ filter: /.*/, namespace: 'ps' }, () => ({ contents: shim, loader: 'ts', resolveDir: PS }));
		b.onResolve({ filter: /^ps:text$/ }, () => ({ path: 'text', namespace: 'pstext' }));
		b.onLoad({ filter: /.*/, namespace: 'pstext' }, () => ({ contents: `export const TEXT = ${JSON.stringify(TEXT)}; export const SHORT = ${JSON.stringify(SHORT)};` }));
		b.onResolve({ filter: /^@ps\// }, a => ({ path: path.join(PS, a.path.slice(4)) + (a.path.endsWith('.json') ? '' : '.ts') }));
		b.onResolve({ filter: /^(node:)?(fs|path)$/ }, a => ({ path: a.path.replace('node:', ''), namespace: 'node' }));
		b.onLoad({ filter: /^fs$/, namespace: 'node' }, () => ({
			contents: `export const readdirSync = p => ['champions', 'gen9'];
export const existsSync = () => false; export const readFileSync = () => { throw new Error('no files'); };`,
		}));
		b.onLoad({ filter: /^path$/, namespace: 'node' }, () => ({
			contents: `export function resolve(...a) {
	let r = ''; for (const p of a) r = p.startsWith('/') ? p : r + '/' + p;
	const o = []; for (const s of r.split('/')) { if (s === '..') o.pop(); else if (s && s !== '.') o.push(s); }
	return '/' + o.join('/'); }
export const join = (...a) => resolve(...a); export const dirname = p => p.replace(/\\/[^/]*$/, '');`,
		}));
		b.onResolve({ filter: /^(node:util|ts-chacha20)$/ }, a => ({ path: a.path, namespace: 'small' }));
		// Battles use Showdown's older seeds (four numbers), which need no ChaCha20
		b.onLoad({ filter: /^ts-chacha20$/, namespace: 'small' }, () => ({ contents: `export class Chacha20 { constructor() { throw new Error('use a gen 5 seed'); } }` }));
		b.onLoad({ filter: /^node:util$/, namespace: 'small' }, () => ({
			contents: `export function isDeepStrictEqual(a, b) {
	if (Object.is(a, b)) return true;
	if (typeof a !== 'object' || typeof b !== 'object' || !a || !b) return false;
	const k = Object.keys(a); return k.length === Object.keys(b).length && k.every(x => isDeepStrictEqual(a[x], b[x])); }`,
		}));
		// dex.ts, dex-formats.ts: require(<a path made at run time>) goes to the table above
		b.onLoad({ filter: /[\\/]sim[\\/].*\.ts$/ }, a => {
			let t = fs.readFileSync(a.path, 'utf8');
			if (/\brequire\(/.test(t)) t = `import { psRequire } from 'ps:shim';\n` + t.replace(/\brequire\(/g, 'psRequire(');
			return { contents: t, loader: 'ts' };
		});
	},
};

const r = await esbuild.build({
	entryPoints: [entry], outfile: out, bundle: true, format: 'iife', platform: 'neutral', target: 'es2022', globalName: 'Stadium',
	mainFields: ['main'], resolveExtensions: ['.ts', '.js', '.json'], charset: 'utf8', legalComments: 'none',
	minifySyntax: true, minifyWhitespace: true, keepNames: false, define: { __dirname: '"/ps/sim"', 'process.env.NODE_ENV': '"production"' },
	plugins: [plugin], metafile: true, logLevel: 'warning', tsconfigRaw: '{}',
});
const meta = Object.entries(Object.values(r.metafile.outputs)[0].inputs).sort((a, b) => b[1].bytesInOutput - a[1].bytesInOutput);
console.log(`${path.relative(process.cwd(), out)}: ${(fs.statSync(out).size / 1e6).toFixed(2)} MB`);
if (process.argv.includes('-v')) for (const [f, m] of meta.slice(0, 25)) console.log(String(m.bytesInOutput).padStart(9), f.slice(-60));
