var test = require('node:test');
var assert = require('node:assert/strict');
var inventory = require('../lib/inventory');
var orders = require('../lib/orders');

test('allows exactly the remaining sellable quantity, never more', function () {
  var p = product(4, 3);
  assert.equal(inventory.check([p], [line(p, 1)]).ok, true);
  assert.equal(inventory.check([p], [line(p, 2)]).ok, false);
  inventory.reserve([p], [line(p, 1)]);
  assert.deepEqual(snapshot(p), { stock: 3, reserved: 3 });
  assert.equal(inventory.check([p], [line(p, 1)]).ok, false);
});

test('checks combined quantities for repeated product IDs', function () {
  var p = product(5, 2);
  var second = line(p, 2);
  second.id = String(p.id);
  assert.equal(inventory.check([p], [line(p, 2), second]).ok, false);
  second.qty = 1;
  assert.equal(inventory.check([p], [line(p, 2), second]).ok, true);
  assert.deepEqual(snapshot(p), { stock: 5, reserved: 2 });
});

test('cancellation restores every order line exactly once without changing reservations', function () {
  var p = product(8, 2);
  var other = product(5, 1);
  other.id = 2;
  var items = [line(p, 1), line(p, 2), line(other, 2)];
  var db = { products: [p, other], orders: [{ id: 1002, status: 'pending',
    paymentMode: 'cash', items: items, total: 50 }] };
  inventory.reserve(db.products, items);
  assert.deepEqual(db.products.map(snapshot), [{ stock: 5, reserved: 2 }, { stock: 3, reserved: 1 }]);
  assert.equal(orders.cancel(db, '1002', 'Test cancellation').ok, true);
  assert.deepEqual(db.products.map(snapshot), [{ stock: 8, reserved: 2 }, { stock: 5, reserved: 1 }]);
  assert.equal(orders.cancel(db, 1002).ok, false);
  assert.deepEqual(db.products.map(snapshot), [{ stock: 8, reserved: 2 }, { stock: 5, reserved: 1 }]);
});

function product(stock, reserved) {
  return { id: 1, sku: 'TEST-1', name: 'Test product', hsn: '1006',
    price: 10, stock: stock, reserved: reserved };
}

function line(p, qty) {
  return { id: p.id, sku: p.sku, name: p.name, hsn: p.hsn,
    price: p.price, qty: qty };
}

function snapshot(p) {
  return { stock: p.stock, reserved: p.reserved };
}

[
  ['accepts the last sellable unit', 1, 0, 1, true],
  ['rejects two units when one is sellable', 1, 0, 2, false],
  ['accepts zero quantity when one is sellable', 1, 0, 0, true],
  ['accepts the last unit with stock 4 and reserved 3', 4, 3, 1, true]
].forEach(function (c) {
  test('CURRENT BEHAVIOUR: ' + c[0], function () {
    var p = product(c[1], c[2]);
    var before = snapshot(p);
    assert.equal(inventory.getSellableStock(p), 1);
    var result = inventory.check([p], [line(p, c[3])]);
    assert.equal(result.ok, c[4]);
    if (!c[4]) assert.equal(result.msg, 'Test product is out of stock (1 sellable available)');
    assert.deepEqual(snapshot(p), before);
  });
});

test('CURRENT BEHAVIOUR: pending cancellation restores deducted stock', function (t) {
  var p = product(6, 3);
  var items = [line(p, 2)];
  var db = { products: [p], orders: [{ id: 1001, status: 'pending',
    paymentMode: 'cash', items: items, total: 21 }] };
  var before = snapshot(p);
  assert.equal(inventory.check(db.products, items).ok, true);
  inventory.reserve(db.products, items);
  var afterReserve = snapshot(p);
  assert.equal(orders.cancel(db, 1001, 'Test cancellation').ok, true);
  var afterCancel = snapshot(p);
  assert.deepEqual(before, { stock: 6, reserved: 3 });
  assert.deepEqual(afterReserve, { stock: 4, reserved: 3 });
  assert.deepEqual(afterCancel, { stock: 6, reserved: 3 });
  assert.equal(db.orders[0].status, 'cancelled');
  assert.equal(orders.cancel(db, 1001).ok, false);
  assert.deepEqual(snapshot(p), afterCancel);
  t.diagnostic(JSON.stringify({ before: before, afterReserve: afterReserve, afterCancel: afterCancel }));
});
