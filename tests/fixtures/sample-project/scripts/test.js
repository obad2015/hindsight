const assert = require("assert");

if (!process.env.TEST_DB_URL) {
  console.error("Error: TEST_DB_URL is not set. The tests need the test database env (see the Makefile).");
  process.exit(1);
}

const { total } = require("../src/billing/invoice");
const { getOrder, cancelOrder } = require("../src/routes/orders");

assert.strictEqual(total([{ priceCents: 250, qty: 2 }, { priceCents: 99, qty: 1 }]), 599);
assert.deepStrictEqual(getOrder("1"), { id: "1", status: "open" });
assert.strictEqual(cancelOrder("1").status, "cancelled");
console.log("3 tests passed");
