// Renders a markdown doc with better-file-browser's own markdown renderer and
// checks that every #anchor link has a matching heading id in the output.
import { readFileSync } from 'node:fs';
import { JSDOM } from '/Users/alcatraz627/Code/better-file-browser/node_modules/jsdom/lib/api.js';
const dom = new JSDOM('');
Object.assign(globalThis, { DOMParser: dom.window.DOMParser, Node: dom.window.Node, NodeFilter: dom.window.NodeFilter, document: dom.window.document });
const { renderMarkdown } = await import('/Users/alcatraz627/Code/better-file-browser/src/renderers.ts');

const html = renderMarkdown(readFileSync(process.argv[2], 'utf8'));
const ids = new Set([...html.matchAll(/<h[1-6] id="([^"]+)"/g)].map(m => m[1]));
const hrefs = [...html.matchAll(/href="#([^"]+)"/g)].map(m => m[1]);
const broken = [...new Set(hrefs.filter(h => !ids.has(h) && !h.startsWith('fn')))];
console.log(`headings ${ids.size}, links ${hrefs.length}, broken ${broken.length}`, broken.slice(0, 10));
process.exitCode = broken.length ? 1 : 0;
