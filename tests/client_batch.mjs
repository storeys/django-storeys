// Drive the disposable Django host through the dataset.js client.
//   DJANGO_ORIGIN=http://127.0.0.1:8000 node tests/client_batch.mjs
import { RESTfulClient } from '/agent/repos/dataset.js/src/index.js';

const origin = process.env.DJANGO_ORIGIN || 'http://127.0.0.1:8766';

async function fetchImpl(url, init = {}) {
  const href = String(url).startsWith('http') ? url : `${origin}${url}`;
  return fetch(href, init);
}

const client = new RESTfulClient({ baseURL: '/api/', batchURL: 'batch/', fetchImpl });
const receipts = client.create_dataset('receipts/');
const lines = client.create_dataset('lines/');
await receipts.browse();
await lines.browse();

const receipt = receipts.cached().find((row) => row.payee === 'Blue Bottle') || receipts.cached()[0];
const receiptLines = lines.cached().filter((line) => line.receipt === receipt.id);
const line12 = receiptLines.find((line) => line.account === 67) || receiptLines[1];
const line11 = receiptLines.find((line) => line.account === 45) || receiptLines[0];

let rejected = null;
try {
  await client.batch([
    { method: 'PATCH', url: receipts.urlFor(receipt.id), data: { payee: '  Juniper   Foods ' } },
    { method: 'PATCH', url: lines.urlFor(line12.id), data: { account: 0 } },
  ]);
} catch (err) {
  rejected = err;
}

const afterReject = {
  payee: (await receipts.read(receipt.id)).payee,
  line12: (await lines.read(line12.id)).account,
  line11: (await lines.read(line11.id)).account,
};

await client.batch([
  { method: 'PATCH', url: receipts.urlFor(receipt.id), data: { payee: '  Juniper   Foods ' } },
  { method: 'PATCH', url: lines.urlFor(line12.id), data: { account: 89 } },
]);

const afterRetry = {
  payee: receipts.peek(receipt.id).payee,
  line12: lines.peek(line12.id).account,
  line11: lines.peek(line11.id).account,
};

const result = {
  rejected: !!rejected,
  rejectIndex: rejected?.body?.results?.[1]?.index ?? rejected?.results?.[1]?.index ?? null,
  afterReject,
  afterRetry,
};
console.log(JSON.stringify(result, null, 2));
if (!result.rejected || afterReject.payee !== 'Blue Bottle' || afterReject.line12 !== 67) process.exit(1);
if (afterRetry.payee !== 'Juniper Foods' || afterRetry.line12 !== 89 || afterRetry.line11 !== 45) process.exit(1);
