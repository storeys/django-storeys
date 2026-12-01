// Render exported Jinja2 templates with storeys. The Django test compares the HTML.
import { readFileSync } from 'node:fs';
import { pathToFileURL } from 'node:url';

const storeysEntry = process.argv[2];
const exportDir = process.argv[3];
const pagesPath = process.argv[4];
const compiled = process.argv[5] === '--compiled';

const storeys = await import(pathToFileURL(storeysEntry));
const urls = await import(pathToFileURL(`${exportDir}/urls.js`));
const manifest = JSON.parse(readFileSync(`${exportDir}/manifest.json`, 'utf8'));
const pages = JSON.parse(readFileSync(pagesPath, 'utf8'));

const appRoot = exportDir.endsWith('/') ? exportDir : `${exportDir}/`;
const options = {
  apps: manifest.apps,
  appRoot,
  staticUrl: '/static/',
  csrfToken: () => 'tok123',
};
if (compiled) {
  const mod = await import(pathToFileURL(`${exportDir}/compiled.js`));
  options.compiled = mod.default;
} else {
  options.readSource = (file) => readFileSync(file, 'utf8');
}

const resolver = new storeys.Resolver(urls.default);
await resolver.load();
const engine = new storeys.TemplateEngine(options);
engine.useResolver(resolver);

let hashResolver = null;
if (manifest.hashConf) {
  const hashes = await import(pathToFileURL(`${exportDir}/${manifest.hashConf}`));
  hashResolver = new storeys.Resolver(hashes.default);
  await hashResolver.load();
  engine.useHashResolver(hashResolver);
}

const rendered = {};
for (const page of pages) {
  rendered[page.key] = await engine.render(page.name, page.context);
}
if (hashResolver) {
  try {
    await hashResolver.resolve('no/such/hash/');
    rendered.__unknownHash = 'matched';
  } catch (err) {
    rendered.__unknownHash = err.name;
  }
}
process.stdout.write(JSON.stringify(rendered));
