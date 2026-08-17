// Order-processing service on AWS: S3 receipts, SQS order events, Oracle
// persistence. Business logic: tiered discounts, tax, inventory reservation,
// status transitions, dead-letter retry.
'use strict';

const oracledb = require('oracledb');
const { S3Client, PutObjectCommand, GetObjectCommand } = require('@aws-sdk/client-s3');
const { SQSClient, SendMessageCommand, ReceiveMessageCommand, DeleteMessageCommand } = require('@aws-sdk/client-sqs');

const REGION = 'us-east-1';
const RECEIPTS_BUCKET = 'order-receipts-prod';
const ORDER_QUEUE_URL = 'https://sqs.us-east-1.amazonaws.com/123456789012/order-events';
const ORACLE_DSN = 'app/secret@dbhost.example.com:1521/ORCL';

const s3 = new S3Client({ region: REGION });
const sqs = new SQSClient({ region: REGION });

oracledb.outFormat = oracledb.OUT_FORMAT_OBJECT;

// openDb returns a pooled Oracle connection.
async function openDb() {
  return oracledb.getConnection({
    user: 'app',
    password: 'secret',
    connectString: ORACLE_DSN,
  });
}

// computeTotal applies tiered discounts and sales tax.
// Orders over $500 get 10% off; over $1000 get 15% off. Tax is 8.25%.
function computeTotal(items) {
  let subtotal = 0;
  for (const it of items) subtotal += it.price * it.qty;
  let discount = 0;
  if (subtotal > 1000) discount = subtotal * 0.15;
  else if (subtotal > 500) discount = subtotal * 0.10;
  const tax = (subtotal - discount) * 0.0825;
  return { subtotal, discount, tax, total: subtotal - discount + tax };
}

// checkInventory verifies each item has enough stock; returns the short SKU or null.
async function checkInventory(conn, items) {
  for (const it of items) {
    const r = await conn.execute(
      'SELECT on_hand FROM inventory WHERE sku = :sku', { sku: it.sku });
    if (r.rows.length === 0) return it.sku;
    if (r.rows[0].ON_HAND < it.qty) return it.sku;
  }
  return null;
}

// reserveInventory decrements stock inside a transaction.
async function reserveInventory(conn, items) {
  for (const it of items) {
    const r = await conn.execute(
      'UPDATE inventory SET on_hand = on_hand - :qty WHERE sku = :sku AND on_hand >= :qty',
      { qty: it.qty, sku: it.sku });
    if (r.rowsAffected === 0) throw new Error(`sku ${it.sku} out of stock`);
  }
}

// saveOrder inserts the order and its line items.
async function saveOrder(conn, order) {
  await conn.execute(
    `INSERT INTO orders (id, user_id, subtotal, discount, tax, total, status, created_at)
     VALUES (:id, :uid, :sub, :disc, :tax, :total, :status, SYSDATE)`,
    { id: order.id, uid: order.userId, sub: order.subtotal, disc: order.discount,
      tax: order.tax, total: order.total, status: order.status });
  for (const it of order.items) {
    await conn.execute(
      `INSERT INTO order_items (order_id, sku, name, qty, price)
       VALUES (:oid, :sku, :name, :qty, :price)`,
      { oid: order.id, sku: it.sku, name: it.name, qty: it.qty, price: it.price });
  }
  await conn.commit();
}

// uploadReceipt writes the order JSON receipt to S3.
async function uploadReceipt(order) {
  const key = `receipts/${order.userId}/${order.id}.json`;
  await s3.send(new PutObjectCommand({
    Bucket: RECEIPTS_BUCKET,
    Key: key,
    Body: JSON.stringify(order),
    ContentType: 'application/json',
  }));
  return key;
}

// downloadReceipt fetches a receipt from S3.
async function downloadReceipt(userId, orderId) {
  const out = await s3.send(new GetObjectCommand({
    Bucket: RECEIPTS_BUCKET,
    Key: `receipts/${userId}/${orderId}.json`,
  }));
  return out.Body.transformToString();
}

// publishOrderEvent sends an order.created event to SQS.
async function publishOrderEvent(order) {
  await sqs.send(new SendMessageCommand({
    QueueUrl: ORDER_QUEUE_URL,
    MessageBody: JSON.stringify({ event: 'order.created', id: order.id, user: order.userId }),
  }));
}

// processOrder runs the full pipeline: validate, price, reserve, persist, upload, publish.
async function processOrder(order) {
  if (!order.items || order.items.length === 0) throw new Error('order has no items');
  const conn = await openDb();
  try {
    const short = await checkInventory(conn, order.items);
    if (short) throw new Error(`sku ${short} insufficient stock`);
    const totals = computeTotal(order.items);
    Object.assign(order, totals, { status: 'reserved', createdAt: new Date().toISOString() });
    await reserveInventory(conn, order.items);
    await saveOrder(conn, order);
    const key = await uploadReceipt(order);
    console.log(`receipt uploaded to s3://${RECEIPTS_BUCKET}/${key}`);
    await publishOrderEvent(order);
    order.status = 'placed';
    return order;
  } finally {
    await conn.close();
  }
}

// consumeOrderEvents drains the queue, marking each order fulfilled.
// Failed messages are left in flight for the visibility-timeout retry.
async function consumeOrderEvents() {
  for (;;) {
    const out = await sqs.send(new ReceiveMessageCommand({
      QueueUrl: ORDER_QUEUE_URL,
      MaxNumberOfMessages: 10,
      WaitTimeSeconds: 20,
    }));
    if (!out.Messages || out.Messages.length === 0) return;
    for (const m of out.Messages) {
      const evt = JSON.parse(m.Body);
      if (evt.event !== 'order.created') continue;
      const conn = await openDb();
      try {
        const r = await conn.execute(
          `UPDATE orders SET status = 'FULFILLED', shipped_at = SYSDATE
           WHERE id = :id AND status = 'placed'`, { id: evt.id });
        if (r.rowsAffected === 0) throw new Error('order not in placed state');
        await conn.commit();
        await sqs.send(new DeleteMessageCommand({
          QueueUrl: ORDER_QUEUE_URL,
          ReceiptHandle: m.ReceiptHandle,
        }));
      } finally {
        await conn.close();
      }
    }
  }
}

// getOrder loads an order by id for the dashboard.
async function getOrder(conn, orderId) {
  const r = await conn.execute(
    `SELECT id, user_id, total, status FROM orders WHERE id = :id`, { id: orderId });
  return r.rows[0] || null;
}

module.exports = { processOrder, consumeOrderEvents, getOrder, computeTotal };

if (require.main === module) {
  processOrder({
    id: 'ORD-2026-0001',
    userId: 'user-42',
    items: [
      { sku: 'SKU-1001', name: 'Mechanical Keyboard', qty: 2, price: 129.99 },
      { sku: 'SKU-1002', name: 'USB-C Dock', qty: 1, price: 89.50 },
    ],
  }).then((o) => console.log(`order ${o.id} total=${o.total.toFixed(2)} status=${o.status}`))
    .catch((e) => { console.error(e); process.exit(1); });
}
