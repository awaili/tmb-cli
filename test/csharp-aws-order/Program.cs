// Order-processing service on AWS: S3 receipts, SQS order events, Oracle
// persistence. Business logic: tiered discounts, tax, inventory reservation,
// status transitions, dead-letter retry.
using System;
using System.Collections.Generic;
using System.IO;
using System.Text;
using System.Text.Json;
using System.Threading.Tasks;
using Amazon;
using Amazon.S3;
using Amazon.S3.Model;
using Amazon.SQS;
using Amazon.SQS.Model;
using Oracle.ManagedDataAccess.Client;

namespace OrderService
{
    public class Order
    {
        public string Id { get; set; }
        public string UserId { get; set; }
        public List<Item> Items { get; set; } = new();
        public decimal Subtotal { get; set; }
        public decimal Discount { get; set; }
        public decimal Tax { get; set; }
        public decimal Total { get; set; }
        public string Status { get; set; }
        public string CreatedAt { get; set; }
    }

    public class Item
    {
        public string Sku { get; set; }
        public string Name { get; set; }
        public int Qty { get; set; }
        public decimal Price { get; set; }
    }

    public static class Program
    {
        private const string Region = "us-east-1";
        private const string ReceiptsBucket = "order-receipts-prod";
        private const string OrderQueueUrl = "https://sqs.us-east-1.amazonaws.com/123456789012/order-events";
        private const string OracleConn = "User Id=app;Password=secret;Data Source=dbhost.example.com:1521/ORCL";

        private static readonly AmazonS3Client S3 = new(RegionEndpoint.USEast1);
        private static readonly AmazonSQSClient Sqs = new(RegionEndpoint.USEast1);

        // OpenDb returns an Oracle connection.
        private static OracleConnection OpenDb()
        {
            var conn = new OracleConnection(OracleConn);
            conn.Open();
            return conn;
        }

        // ComputeTotal applies tiered discounts and sales tax.
        // Orders over $500 get 10% off; over $1000 get 15% off. Tax is 8.25%.
        public static (decimal subtotal, decimal discount, decimal tax, decimal total) ComputeTotal(List<Item> items)
        {
            decimal subtotal = 0;
            foreach (var it in items) subtotal += it.Price * it.Qty;
            decimal discount = 0;
            if (subtotal > 1000) discount = subtotal * 0.15m;
            else if (subtotal > 500) discount = subtotal * 0.10m;
            decimal tax = (subtotal - discount) * 0.0825m;
            return (subtotal, discount, tax, subtotal - discount + tax);
        }

        // CheckInventory verifies each item has enough stock; returns the short SKU or null.
        private static async Task<string> CheckInventory(OracleConnection conn, List<Item> items)
        {
            foreach (var it in items)
            {
                using var cmd = new OracleCommand(
                    "SELECT on_hand FROM inventory WHERE sku = :sku", conn);
                cmd.Parameters.Add(new OracleParameter("sku", it.Sku));
                var onHand = await cmd.ExecuteScalarAsync();
                if (onHand == null || Convert.ToInt32(onHand) < it.Qty) return it.Sku;
            }
            return null;
        }

        // ReserveInventory decrements stock inside a transaction.
        private static async Task ReserveInventory(OracleConnection conn, List<Item> items)
        {
            using var tx = conn.BeginTransaction();
            foreach (var it in items)
            {
                using var cmd = new OracleCommand(
                    "UPDATE inventory SET on_hand = on_hand - :qty WHERE sku = :sku AND on_hand >= :qty", conn);
                cmd.Transaction = tx;
                cmd.Parameters.Add(new OracleParameter("qty", it.Qty));
                cmd.Parameters.Add(new OracleParameter("sku", it.Sku));
                if (await cmd.ExecuteNonQueryAsync() == 0)
                    throw new InvalidOperationException($"sku {it.Sku} out of stock");
            }
            tx.Commit();
        }

        // SaveOrder inserts the order and its line items.
        private static async Task SaveOrder(OracleConnection conn, Order order)
        {
            using (var cmd = new OracleCommand(
                @"INSERT INTO orders (id, user_id, subtotal, discount, tax, total, status, created_at)
                  VALUES (:id, :uid, :sub, :disc, :tax, :total, :status, SYSDATE)", conn))
            {
                cmd.Parameters.Add(new OracleParameter("id", order.Id));
                cmd.Parameters.Add(new OracleParameter("uid", order.UserId));
                cmd.Parameters.Add(new OracleParameter("sub", order.Subtotal));
                cmd.Parameters.Add(new OracleParameter("disc", order.Discount));
                cmd.Parameters.Add(new OracleParameter("tax", order.Tax));
                cmd.Parameters.Add(new OracleParameter("total", order.Total));
                cmd.Parameters.Add(new OracleParameter("status", order.Status));
                await cmd.ExecuteNonQueryAsync();
            }
            foreach (var it in order.Items)
            {
                using var cmd = new OracleCommand(
                    @"INSERT INTO order_items (order_id, sku, name, qty, price)
                      VALUES (:oid, :sku, :name, :qty, :price)", conn);
                cmd.Parameters.Add(new OracleParameter("oid", order.Id));
                cmd.Parameters.Add(new OracleParameter("sku", it.Sku));
                cmd.Parameters.Add(new OracleParameter("name", it.Name));
                cmd.Parameters.Add(new OracleParameter("qty", it.Qty));
                cmd.Parameters.Add(new OracleParameter("price", it.Price));
                await cmd.ExecuteNonQueryAsync();
            }
        }

        // UploadReceipt writes the order JSON receipt to S3.
        private static async Task<string> UploadReceipt(Order order)
        {
            var key = $"receipts/{order.UserId}/{order.Id}.json";
            await S3.PutObjectAsync(new PutObjectRequest
            {
                BucketName = ReceiptsBucket,
                Key = key,
                ContentBody = JsonSerializer.Serialize(order),
                ContentType = "application/json",
            });
            return key;
        }

        // PublishOrderEvent sends an order.created event to SQS.
        private static async Task PublishOrderEvent(Order order)
        {
            await Sqs.SendMessageAsync(new SendMessageRequest
            {
                QueueUrl = OrderQueueUrl,
                MessageBody = JsonSerializer.Serialize(new
                {
                    @event = "order.created",
                    id = order.Id,
                    user = order.UserId,
                }),
            });
        }

        // ProcessOrder runs the full pipeline: validate, price, reserve, persist, upload, publish.
        public static async Task<Order> ProcessOrder(Order order)
        {
            if (order.Items.Count == 0) throw new InvalidOperationException("order has no items");
            using var conn = OpenDb();
            var shortSku = await CheckInventory(conn, order.Items);
            if (shortSku != null) throw new InvalidOperationException($"sku {shortSku} insufficient stock");
            (order.Subtotal, order.Discount, order.Tax, order.Total) = ComputeTotal(order.Items);
            order.Status = "reserved";
            order.CreatedAt = DateTime.UtcNow.ToString("o");
            await ReserveInventory(conn, order.Items);
            await SaveOrder(conn, order);
            var key = await UploadReceipt(order);
            Console.WriteLine($"receipt uploaded to s3://{ReceiptsBucket}/{key}");
            await PublishOrderEvent(order);
            order.Status = "placed";
            return order;
        }

        // ConsumeOrderEvents drains the queue, marking each order fulfilled.
        public static async Task ConsumeOrderEvents()
        {
            for (;;)
            {
                var outResp = await Sqs.ReceiveMessageAsync(new ReceiveMessageRequest
                {
                    QueueUrl = OrderQueueUrl,
                    MaxNumberOfMessages = 10,
                    WaitTimeSeconds = 20,
                });
                if (outResp.Messages.Count == 0) return;
                foreach (var m in outResp.Messages)
                {
                    using var doc = JsonDocument.Parse(m.Body);
                    if (doc.RootElement.GetProperty("event").GetString() != "order.created") continue;
                    var id = doc.RootElement.GetProperty("id").GetString();
                    using var conn = OpenDb();
                    using var cmd = new OracleCommand(
                        @"UPDATE orders SET status = 'FULFILLED', shipped_at = SYSDATE
                          WHERE id = :id AND status = 'placed'", conn);
                    cmd.Parameters.Add(new OracleParameter("id", id));
                    if (await cmd.ExecuteNonQueryAsync() == 0) continue; // leave in flight for retry
                    await Sqs.DeleteMessageAsync(new DeleteMessageRequest
                    {
                        QueueUrl = OrderQueueUrl,
                        ReceiptHandle = m.ReceiptHandle,
                    });
                }
            }
        }

        public static async Task Main()
        {
            var order = new Order
            {
                Id = "ORD-2026-0001",
                UserId = "user-42",
                Items = new List<Item>
                {
                    new() { Sku = "SKU-1001", Name = "Mechanical Keyboard", Qty = 2, Price = 129.99m },
                    new() { Sku = "SKU-1002", Name = "USB-C Dock", Qty = 1, Price = 89.50m },
                },
            };
            var done = await ProcessOrder(order);
            Console.WriteLine($"order {done.Id} total={done.Total:F2} status={done.Status}");
        }
    }
}
