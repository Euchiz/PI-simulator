import { readFile, writeFile, mkdir, cp } from 'node:fs/promises';
const assets = {};
for (const file of ['index.html','portal.css','portal.js','visuals.js','aim-map.js','apps.js','inventory.js']) {
  // Packaged kit includes the UI in src/. Development checkouts share web/.
  assets[file] = await optionalFile(new URL('../src/' + file, import.meta.url), null)
    ?? await readFile(new URL('../../../../../web/' + file, import.meta.url), 'utf8');
}
// Local files exist only in a personal deployment checkout.
async function optionalFile(file, fallback) {
  try { return await readFile(file,'utf8'); }
  catch (error) { if (error.code !== 'ENOENT') throw error; return fallback; }
}
const labels = JSON.parse(await optionalFile('partitions.local.json', '{}'));
if (!labels || Array.isArray(labels) || typeof labels !== 'object' ||
    Object.entries(labels).some(([key,value])=>!key.trim() || typeof value !== 'string' || !value.trim())) {
  throw new Error('Expected a map of partition names to display labels');
}
assets['visuals.js'] = 'const partitionLabels = new Map(' +
  JSON.stringify(Object.entries(labels)) + ');\n' + assets['visuals.js'];
await mkdir('dist/server', {recursive: true});
await mkdir('dist/.openai', {recursive: true});
const worker = (await Promise.all(['decision-worker','order-worker','supply-worker','worker'].map(name=>readFile('src/'+name+'.js','utf8')))).join('\n');
await writeFile('dist/server/index.js', 'const assets = ' + JSON.stringify(assets) + ';\n' + worker);
const manifest = await optionalFile('.openai/hosting.json', await readFile('hosting.example.json','utf8'));
await writeFile('dist/.openai/hosting.json',manifest);

await cp('drizzle', 'dist/drizzle', {recursive:true});
