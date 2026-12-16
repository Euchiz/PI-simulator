const orderActions = new Set(['plan','edit-order','ordered','receive','cancel-order']);

function orderFields(cmd) {
  const amount = quantity(cmd.amount, 'order quantity');
  if (!amount) throw new SupplyError('Order quantity must be positive.');
  return {
    amount,
    vendor: requiredText(cmd.vendor ?? '', 'vendor', 160, true),
    catalog: requiredText(cmd.catalog ?? '', 'catalog number', 120, true),
    note: requiredText(cmd.note ?? '', 'notes', 500, true)
  };
}

// Store the order and its receipt on the same item revision. Concurrent stock
// movements can retry, while edits to the same order need a fresh version.
function applyOrder(cmd, item) {
  if (typeof cmd.orderId !== 'string' || !supplyId.test(cmd.orderId)) throw new SupplyError('Invalid order ID.');
  const now = new Date().toISOString();
  if (cmd.action === 'plan') {
    if (cmd.newItem === true) {
      if (item) throw new SupplyError('Item already exists.',409);
      item = {
        id:cmd.itemId, name:requiredText(cmd.name,'item name'),
        unit:requiredText(cmd.unit,'unit',32), category:requiredText(cmd.category ?? '','category',120,true),
        lots:[], threshold:null
      };
    }
    if (!item) throw new SupplyError('Choose an existing item or enter a new one.',404);
    item.orders ??= [];
    if (item.orders.some(o=>o.id===cmd.orderId)) throw new SupplyError('Order already exists.',409);
    item.orders.push({id:cmd.orderId, status:'planned', version:1, plannedAt:now, ...orderFields(cmd)});
    return item;
  }

  const order = item?.orders?.find(o=>o.id===cmd.orderId);
  if (!order) throw new SupplyError('Order could not be found.',404);
  if (order.version !== cmd.orderVersion || !['planned','ordered'].includes(order.status)) {
    throw new SupplyError('This order changed. Refresh and review it before trying again.',409);
  }
  if (cmd.action === 'edit-order') {
    Object.assign(order,orderFields(cmd));
    if (cmd.name !== undefined || cmd.unit !== undefined) {
      if (item.lots.length || item.orders.length !== 1) throw new SupplyError('Stock details changed. Refresh and review.',409);
      item.name = requiredText(cmd.name,'item name');
      item.unit = requiredText(cmd.unit,'unit',32);
    }
  } else if (cmd.action === 'cancel-order') {
    order.status = 'cancelled';
    order.cancelledAt = now;
  } else if (cmd.action === 'ordered') {
    if (order.status !== 'planned') throw new SupplyError('Already ordered.',409);
    order.status = 'ordered';
    order.orderedAt = now;
  } else if (cmd.action === 'receive') {
    if (order.status !== 'ordered') throw new SupplyError('Mark the item ordered first.',409);
    if (item.lots.some(l=>l.id===order.id)) throw new SupplyError('Lot already exists.',409);
    item.lots.push({...lotFields(cmd),id:order.id,balance:order.amount,archived:false});
    order.status = 'received';
    order.receivedAt = now;
  }
  order.version++;
  return item;
}
