const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const ts = require('typescript');
const source = fs.readFileSync(path.join(__dirname, '../lib/inventory-api.ts'), 'utf8');
const compiled = ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020 } }).outputText;
const calls = [];
const output = { exports: {} };
vm.runInNewContext(compiled, { module: output, exports: output.exports, URLSearchParams,
  require: name => {
    assert.equal(name, './api');
    return { apiRequest: (url, options = {}) => { calls.push({ url, options }); return Promise.resolve({}); } };
  },
});
const { isManualOperation, submitInventory, getInventoryHistory } = output.exports;
const operation = { kind: 'receipt', sku: 'SP01', amount: 3, reason: 'Nhap hang', request_id: 'request_0001' };
assert.ok(isManualOperation(JSON.parse(JSON.stringify(operation))));
for (const patch of [{ amount: 0 }, { amount: 1.5 }, { amount: -1 }, { amount: '2' },
  { amount: 2147483648 }, { reason: ' ' }, { sku: '$bad' }, { request_id: 'short' }, { kind: 'sale' }]) {
  assert.equal(isManualOperation({ ...operation, ...patch }), false);
}
assert.ok(isManualOperation({ ...operation, kind: 'adjustment', amount: -3 }));
submitInventory(operation);
submitInventory(JSON.parse(JSON.stringify(operation))); // same persisted operation after reload/retry
const first = JSON.parse(calls[0].options.body), retry = JSON.parse(calls[1].options.body);
assert.deepEqual(first, retry);
assert.equal(first.quantity, 3);
assert.equal(first.request_id, operation.request_id);
assert.equal('quantity_delta' in first, false);
submitInventory({ ...operation, kind: 'adjustment', amount: -2 });
assert.equal(JSON.parse(calls[2].options.body).quantity_delta, -2);
assert.equal('quantity' in JSON.parse(calls[2].options.body), false);
getInventoryHistory({ from: '2026-12-15T00:00:00+07:00', skip: 0, limit: 20 });
assert.equal(new URLSearchParams(calls[3].url.split('?')[1]).get('from'), '2026-12-15T00:00:00+07:00');
console.log('Inventory: persisted-operation validation, retry identity, receipt/adjustment payload and timezone query passed.');
