# Order-processing service on AWS: S3 receipts, SQS order events, Oracle
# persistence. Business logic: tiered discounts, tax, inventory reservation,
# status transitions, dead-letter retry.
require 'json'
require 'time'
require 'aws-sdk-s3'
require 'aws-sdk-sqs'
require 'oci8'

REGION = 'us-east-1'
RECEIPTS_BUCKET = 'order-receipts-prod'
ORDER_QUEUE_URL = 'https://sqs.us-east-1.amazonaws.com/123456789012/order-events'
ORACLE_DSN = 'app/secret@dbhost.example.com:1521/ORCL'

S3 = Aws::S3::Client.new(region: REGION)
SQS = Aws::SQS::Client.new(region: REGION)

# OpenDb returns an Oracle connection.
def open_db
  OCI8.new(ORACLE_DSN)
end

# ComputeTotal applies tiered discounts and sales tax.
# Orders over $500 get 10% off; over $1000 get 15% off. Tax is 8.25%.
def compute_total(items)
  subtotal = items.sum { |it| it[:price] * it[:qty] }
  discount = if subtotal > 1000
               subtotal * 0.15
             elsif subtotal > 500
               subtotal * 0.10
             else
               0.0
             end
  tax = (subtotal - discount) * 0.0825
  { subtotal: subtotal, discount: discount, tax: tax, total: subtotal - discount + tax }
end

# CheckInventory verifies each item has enough stock; returns the short SKU or nil.
def check_inventory(conn, items)
  items.each do |it|
    cursor = conn.exec('SELECT on_hand FROM inventory WHERE sku = :1', it[:sku])
    row = cursor.fetch
    cursor.close
    return it[:sku] if row.nil? || row[0].to_i < it[:qty]
  end
  nil
end

# ReserveInventory decrements stock inside a transaction.
def reserve_inventory(conn, items)
  conn.autocommit = false
  items.each do |it|
    cursor = conn.exec(
      'UPDATE inventory SET on_hand = on_hand - :1 WHERE sku = :2 AND on_hand >= :1',
      it[:qty], it[:sku]
    )
    raise "sku #{it[:sku]} out of stock" if cursor.row_count.zero?
    cursor.close
  end
  conn.commit
rescue StandardError
  conn.rollback
  raise
ensure
  conn.autocommit = true
end

# SaveOrder inserts the order and its line items.
def save_order(conn, order)
  conn.exec(
    'INSERT INTO orders (id, user_id, subtotal, discount, tax, total, status, created_at)
     VALUES (:1, :2, :3, :4, :5, :6, :7, SYSDATE)',
    order[:id], order[:user_id], order[:subtotal], order[:discount],
    order[:tax], order[:total], order[:status]
  )
  order[:items].each do |it|
    conn.exec(
      'INSERT INTO order_items (order_id, sku, name, qty, price)
       VALUES (:1, :2, :3, :4, :5)',
      order[:id], it[:sku], it[:name], it[:qty], it[:price]
    )
  end
  conn.commit
end

# UploadReceipt writes the order JSON receipt to S3.
def upload_receipt(order)
  key = "receipts/#{order[:user_id]}/#{order[:id]}.json"
  S3.put_object(
    bucket: RECEIPTS_BUCKET,
    key: key,
    body: JSON.generate(order),
    content_type: 'application/json'
  )
  key
end

# PublishOrderEvent sends an order.created event to SQS.
def publish_order_event(order)
  SQS.send_message(
    queue_url: ORDER_QUEUE_URL,
    message_body: JSON.generate(event: 'order.created', id: order[:id], user: order[:user_id])
  )
end

# ProcessOrder runs the full pipeline: validate, price, reserve, persist, upload, publish.
def process_order(order)
  raise 'order has no items' if order[:items].empty?

  conn = open_db
  begin
    short = check_inventory(conn, order[:items])
    raise "sku #{short} insufficient stock" if short

    totals = compute_total(order[:items])
    order.merge!(totals, status: 'reserved', created_at: Time.now.utc.iso8601)
    reserve_inventory(conn, order[:items])
    save_order(conn, order)
    key = upload_receipt(order)
    warn "receipt uploaded to s3://#{RECEIPTS_BUCKET}/#{key}"
    publish_order_event(order)
    order[:status] = 'placed'
    order
  ensure
    conn.logoff
  end
end

# ConsumeOrderEvents drains the queue, marking each order fulfilled.
def consume_order_events
  loop do
    out = SQS.receive_message(
      queue_url: ORDER_QUEUE_URL,
      max_number_of_messages: 10,
      wait_time_seconds: 20
    )
    messages = out.messages
    return if messages.empty?

    messages.each do |m|
      evt = JSON.parse(m.body)
      next unless evt['event'] == 'order.created'

      conn = open_db
      begin
        cursor = conn.exec(
          "UPDATE orders SET status = 'FULFILLED', shipped_at = SYSDATE
           WHERE id = :1 AND status = 'placed'",
          evt['id']
        )
        if cursor.row_count.zero?
          conn.rollback
          next # leave in flight for visibility-timeout retry
        end
        conn.commit
        cursor.close
        SQS.delete_message(queue_url: ORDER_QUEUE_URL, receipt_handle: m.receipt_handle)
      ensure
        conn.logoff
      end
    end
  end
end

if $PROGRAM_NAME == __FILE__
  order = process_order(
    id: 'ORD-2026-0001',
    user_id: 'user-42',
    items: [
      { sku: 'SKU-1001', name: 'Mechanical Keyboard', qty: 2, price: 129.99 },
      { sku: 'SKU-1002', name: 'USB-C Dock', qty: 1, price: 89.50 }
    ]
  )
  puts format('order %s total=%.2f status=%s', order[:id], order[:total], order[:status])
end
