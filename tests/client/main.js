import { Storeys } from 'storeys';
import patterns from './urls.js';
import { readSource } from './loader.js';

const manifest = await fetch('./manifest.json').then(response => response.json());
const app = await new Storeys({
  INSTALLED_APPS: manifest.apps,
  ROOT_URLCONF: patterns,
  ROOT_HASHCONF: manifest.hashConf ? (await import('./' + manifest.hashConf)).default : [],
}, {
  appRoot: new URL('./', import.meta.url).pathname,
  readSource,
  compiled: manifest.precompiled ? (await import('./compiled.js')).default : null,
}).start();

const response = await app.listen().go('/', { push: false });
if (response.status !== 200) throw new Error('Home returned ' + response.status);
window.dispatchEvent(new Event('storeys:ready'));
