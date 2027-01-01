// Drive the disposable Django host through the dataset.js client.
import assert from 'node:assert/strict';
import { resolve } from 'node:path';
import { pathToFileURL } from 'node:url';

const checkout = process.env.DATASET_JS || '../dataset.js';
const { RESTfulClient, BatchError } = await import(pathToFileURL(resolve(checkout, 'src/index.js')));
const origin = process.env.DJANGO_ORIGIN || 'http://127.0.0.1:8766';
const fetchImpl = (url, init) => fetch(new URL(url, origin), init);
const client = new RESTfulClient({ baseURL: '/api/', batchURL: 'batch/', fetchImpl });
const receipts = client.create_dataset('receipts/');
const lines = client.create_dataset('lines/');

function cached() {
  return [receipts.peek(1).payee, lines.peek(11).account, lines.peek(12).account];
}

async function readHost() {
  // read(pk) can hit the cache. Browse issues fresh GETs.
  const rows = await receipts.browse();
  const splits = await lines.browse();
  return [rows.find(r => r.id === 1).payee, ...[11, 12].map(id => splits.find(r => r.id === id).account)];
}

function save(account) {
  return client.batch([
    { method: 'PATCH', url: receipts.urlFor(1), data: { payee: '  Juniper   Foods ' } },
    { method: 'PATCH', url: lines.urlFor(12), data: { account } },
  ]);
}

const before = ['Blue Bottle', 45, 67];
const after = ['Juniper Foods', 45, 89];
assert.deepEqual(await readHost(), before, 'Run python -m tests.seed_api first');
await assert.rejects(save(0), (error) => {
  assert.ok(error instanceof BatchError);
  assert.equal(error.status, 400);
  const failure = error.body.results[1];
  assert.equal(failure.index, 1);
  assert.equal(failure.url, lines.urlFor(12));
  assert.deepEqual(failure.data.account, ['Unknown account']);
  return true;
});
assert.deepEqual(cached(), before);
const afterReject = await readHost();
assert.deepEqual(afterReject, before);
await save(89);
assert.deepEqual(cached(), after);
const afterRetry = await readHost();
assert.deepEqual(afterRetry, after);
console.log({ afterReject, afterRetry });
