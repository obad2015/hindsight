const orders = { 1: { id: "1", status: "open" } };

function getOrder(id) {
  return orders[id];
}

function cancelOrder(id) {
  return { ...orders[id], status: "cancelled" };
}

module.exports = { getOrder, cancelOrder };
