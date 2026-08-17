<?php
// Order-processing service on AWS: S3 receipts, SQS order events, Oracle
// persistence. Business logic: tiered discounts, tax, inventory reservation,
// status transitions, dead-letter retry.
declare(strict_types=1);

require __DIR__ . '/vendor/autoload.php';

use Aws\S3\S3Client;
use Aws\Sqs\SqsClient;

const REGION = 'us-east-1';
const RECEIPTS_BUCKET = 'order-receipts-prod';
const ORDER_QUEUE_URL = 'https://sqs.us-east-1.amazonaws.com/123456789012/order-events';
const ORACLE_DSN = '//dbhost.example.com:1521/ORCL';
const ORACLE_USER = 'app';
const ORACLE_PASS = 'secret';

$s3 = new S3Client([
    'version' => 'latest',
    'region'  => REGION,
]);
$sqs = new SqsClient([
    'version' => 'latest',
    'region'  => REGION,
]);

/** Open an Oracle connection. */
function open_db(): resource
{
    $conn = oci_connect(ORACLE_USER, ORACLE_PASS, ORACLE_DSN);
    if (!$conn) {
        $e = oci_error();
        throw new RuntimeException('Oracle connect failed: ' . $e['message']);
    }
    return $conn;
}

/**
 * ComputeTotal applies tiered discounts and sales tax.
 * Orders over $500 get 10% off; over $1000 get 15% off. Tax is 8.25%.
 */
function compute_total(array $items): array
{
    $subtotal = 0.0;
    foreach ($items as $it) {
        $subtotal += $it['price'] * $it['qty'];
    }
    $discount = 0.0;
    if ($subtotal > 1000) {
        $discount = $subtotal * 0.15;
    } elseif ($subtotal > 500) {
        $discount = $subtotal * 0.10;
    }
    $tax = ($subtotal - $discount) * 0.0825;
    return [
        'subtotal' => $subtotal,
        'discount' => $discount,
        'tax'      => $tax,
        'total'    => $subtotal - $discount + $tax,
    ];
}

/** CheckInventory verifies each item has enough stock; returns the short SKU or null. */
function check_inventory($conn, array $items): ?string
{
    foreach ($items as $it) {
        $stid = oci_parse($conn, 'SELECT on_hand FROM inventory WHERE sku = :sku');
        oci_bind_by_name($stid, ':sku', $it['sku']);
        oci_execute($stid);
        $row = oci_fetch_assoc($stid);
        oci_free_statement($stid);
        if (!$row || (int) $row['ON_HAND'] < $it['qty']) {
            return $it['sku'];
        }
    }
    return null;
}

/** ReserveInventory decrements stock inside a transaction. */
function reserve_inventory($conn, array $items): void
{
    foreach ($items as $it) {
        $stid = oci_parse(
            $conn,
            'UPDATE inventory SET on_hand = on_hand - :qty WHERE sku = :sku AND on_hand >= :qty'
        );
        oci_bind_by_name($stid, ':qty', $it['qty']);
        oci_bind_by_name($stid, ':sku', $it['sku']);
        oci_execute($stid, OCI_NO_AUTO_COMMIT);
        if (oci_num_rows($stid) === 0) {
            oci_rollback($conn);
            throw new RuntimeException("sku {$it['sku']} out of stock");
        }
        oci_free_statement($stid);
    }
    oci_commit($conn);
}

/** SaveOrder inserts the order and its line items. */
function save_order($conn, array $order): void
{
    $stid = oci_parse(
        $conn,
        'INSERT INTO orders (id, user_id, subtotal, discount, tax, total, status, created_at)
         VALUES (:id, :uid, :sub, :disc, :tax, :total, :status, SYSDATE)'
    );
    oci_bind_by_name($stid, ':id', $order['id']);
    oci_bind_by_name($stid, ':uid', $order['user_id']);
    oci_bind_by_name($stid, ':sub', $order['subtotal']);
    oci_bind_by_name($stid, ':disc', $order['discount']);
    oci_bind_by_name($stid, ':tax', $order['tax']);
    oci_bind_by_name($stid, ':total', $order['total']);
    oci_bind_by_name($stid, ':status', $order['status']);
    oci_execute($stid, OCI_NO_AUTO_COMMIT);
    oci_free_statement($stid);

    foreach ($order['items'] as $it) {
        $stid = oci_parse(
            $conn,
            'INSERT INTO order_items (order_id, sku, name, qty, price)
             VALUES (:oid, :sku, :name, :qty, :price)'
        );
        oci_bind_by_name($stid, ':oid', $order['id']);
        oci_bind_by_name($stid, ':sku', $it['sku']);
        oci_bind_by_name($stid, ':name', $it['name']);
        oci_bind_by_name($stid, ':qty', $it['qty']);
        oci_bind_by_name($stid, ':price', $it['price']);
        oci_execute($stid, OCI_NO_AUTO_COMMIT);
        oci_free_statement($stid);
    }
    oci_commit($conn);
}

/** UploadReceipt writes the order JSON receipt to S3. */
function upload_receipt(array $order): string
{
    global $s3;
    $key = "receipts/{$order['user_id']}/{$order['id']}.json";
    $s3->putObject([
        'Bucket'      => RECEIPTS_BUCKET,
        'Key'         => $key,
        'Body'        => json_encode($order),
        'ContentType' => 'application/json',
    ]);
    return $key;
}

/** PublishOrderEvent sends an order.created event to SQS. */
function publish_order_event(array $order): void
{
    global $sqs;
    $sqs->sendMessage([
        'QueueUrl'    => ORDER_QUEUE_URL,
        'MessageBody' => json_encode([
            'event' => 'order.created',
            'id'    => $order['id'],
            'user'  => $order['user_id'],
        ]),
    ]);
}

/** ProcessOrder runs the full pipeline: validate, price, reserve, persist, upload, publish. */
function process_order(array $order): array
{
    if (count($order['items']) === 0) {
        throw new RuntimeException('order has no items');
    }
    $conn = open_db();
    try {
        $short = check_inventory($conn, $order['items']);
        if ($short !== null) {
            throw new RuntimeException("sku {$short} insufficient stock");
        }
        $totals = compute_total($order['items']);
        $order = array_merge($order, $totals, [
            'status'     => 'reserved',
            'created_at' => gmdate('c'),
        ]);
        reserve_inventory($conn, $order['items']);
        save_order($conn, $order);
        $key = upload_receipt($order);
        error_log("receipt uploaded to s3://" . RECEIPTS_BUCKET . "/{$key}");
        publish_order_event($order);
        $order['status'] = 'placed';
        return $order;
    } finally {
        oci_close($conn);
    }
}

/** ConsumeOrderEvents drains the queue, marking each order fulfilled. */
function consume_order_events(): void
{
    global $sqs;
    for (;;) {
        $out = $sqs->receiveMessage([
            'QueueUrl'            => ORDER_QUEUE_URL,
            'MaxNumberOfMessages' => 10,
            'WaitTimeSeconds'     => 20,
        ]);
        $messages = $out['Messages'] ?? [];
        if (count($messages) === 0) {
            return;
        }
        foreach ($messages as $m) {
            $evt = json_decode($m['Body'], true);
            if (($evt['event'] ?? '') !== 'order.created') {
                continue;
            }
            $conn = open_db();
            try {
                $stid = oci_parse(
                    $conn,
                    "UPDATE orders SET status = 'FULFILLED', shipped_at = SYSDATE
                     WHERE id = :id AND status = 'placed'"
                );
                oci_bind_by_name($stid, ':id', $evt['id']);
                oci_execute($stid, OCI_NO_AUTO_COMMIT);
                if (oci_num_rows($stid) === 0) {
                    oci_rollback($conn);
                    continue; // leave in flight for visibility-timeout retry
                }
                oci_commit($conn);
                oci_free_statement($stid);
                $sqs->deleteMessage([
                    'QueueUrl'      => ORDER_QUEUE_URL,
                    'ReceiptHandle' => $m['ReceiptHandle'],
                ]);
            } finally {
                oci_close($conn);
            }
        }
    }
}

if (PHP_SAPI === 'cli') {
    $order = process_order([
        'id'      => 'ORD-2026-0001',
        'user_id' => 'user-42',
        'items'   => [
            ['sku' => 'SKU-1001', 'name' => 'Mechanical Keyboard', 'qty' => 2, 'price' => 129.99],
            ['sku' => 'SKU-1002', 'name' => 'USB-C Dock', 'qty' => 1, 'price' => 89.50],
        ],
    ]);
    printf("order %s total=%.2f status=%s\n", $order['id'], $order['total'], $order['status']);
}
