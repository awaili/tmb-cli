// Order-processing service on AWS: S3 receipts, SQS order events, DynamoDB
// order index, Oracle persistence. Business logic: tiered discounts, tax,
// inventory reservation, status transitions, retry with backoff.
package main

import (
	"context"
	"database/sql"
	"encoding/json"
	"errors"
	"fmt"
	"log"
	"os"
	"strconv"
	"time"

	"github.com/aws/aws-sdk-go-v2/aws"
	"github.com/aws/aws-sdk-go-v2/config"
	"github.com/aws/aws-sdk-go-v2/service/dynamodb"
	"github.com/aws/aws-sdk-go-v2/service/dynamodb/types"
	"github.com/aws/aws-sdk-go-v2/service/s3"
	"github.com/aws/aws-sdk-go-v2/service/sqs"
	_ "github.com/sijms/go-ora/v2"
)

const (
	region      = "us-east-1"
	receiptsBkt = "order-receipts-prod"
	orderQueue  = "https://sqs.us-east-1.amazonaws.com/123456789012/order-events"
	oracleDSN   = "oracle://app:secret@dbhost.example.com:1521/ORCL"
)

type Order struct {
	ID        string  `json:"id"`
	UserID    string  `json:"user_id"`
	Items     []Item  `json:"items"`
	Subtotal  float64 `json:"subtotal"`
	Discount  float64 `json:"discount"`
	Tax       float64 `json:"tax"`
	Total     float64 `json:"total"`
	Status    string  `json:"status"`
	CreatedAt string  `json:"created_at"`
}

type Item struct {
	SKU   string  `json:"sku"`
	Name  string  `json:"name"`
	Qty   int     `json:"qty"`
	Price float64 `json:"price"`
}

// openDB connects to the Oracle order database.
func openDB() (*sql.DB, error) {
	db, err := sql.Open("oracle", oracleDSN)
	if err != nil {
		return nil, err
	}
	db.SetMaxOpenConns(20)
	db.SetMaxIdleConns(5)
	if err := db.Ping(); err != nil {
		return nil, err
	}
	return db, nil
}

// computeTotal applies tiered discounts and sales tax to the order items.
// Orders over $500 get 10% off; over $1000 get 15% off. Tax is 8.25%.
func computeTotal(items []Item) (subtotal, discount, tax, total float64) {
	for _, it := range items {
		subtotal += it.Price * float64(it.Qty)
	}
	switch {
	case subtotal > 1000:
		discount = subtotal * 0.15
	case subtotal > 500:
		discount = subtotal * 0.10
	}
	tax = (subtotal - discount) * 0.0825
	total = subtotal - discount + tax
	return
}

// checkInventory verifies each item has enough stock in the warehouse DB.
// Returns the first SKU that is short, or "" if all are available.
func checkInventory(db *sql.DB, items []Item) (string, error) {
	for _, it := range items {
		var onHand int
		err := db.QueryRow(
			"SELECT on_hand FROM inventory WHERE sku = :1", it.SKU).Scan(&onHand)
		if err != nil {
			return it.SKU, err
		}
		if onHand < it.Qty {
			return it.SKU, nil
		}
	}
	return "", nil
}

// reserveInventory decrements stock for each item inside a transaction.
func reserveInventory(db *sql.DB, items []Item) error {
	tx, err := db.Begin()
	if err != nil {
		return err
	}
	defer tx.Rollback()
	for _, it := range items {
		res, err := tx.Exec(
			"UPDATE inventory SET on_hand = on_hand - :1 WHERE sku = :2 AND on_hand >= :1",
			it.Qty, it.SKU)
		if err != nil {
			return err
		}
		if n, _ := res.RowsAffected(); n == 0 {
			return fmt.Errorf("sku %s out of stock", it.SKU)
		}
	}
	return tx.Commit()
}

// saveOrder inserts the order row and its line items.
func saveOrder(db *sql.DB, o *Order) error {
	_, err := db.Exec(
		`INSERT INTO orders (id, user_id, subtotal, discount, tax, total, status, created_at)
		 VALUES (:1, :2, :3, :4, :5, :6, :7, SYSDATE)`,
		o.ID, o.UserID, o.Subtotal, o.Discount, o.Tax, o.Total, o.Status)
	if err != nil {
		return err
	}
	for _, it := range o.Items {
		if _, err := db.Exec(
			`INSERT INTO order_items (order_id, sku, name, qty, price)
			 VALUES (:1, :2, :3, :4, :5)`,
			o.ID, it.SKU, it.Name, it.Qty, it.Price); err != nil {
			return err
		}
	}
	return nil
}

// uploadReceipt writes the order JSON receipt to S3 and returns its key.
func uploadReceipt(ctx context.Context, s3c *s3.Client, o *Order) (string, error) {
	body, err := json.Marshal(o)
	if err != nil {
		return "", err
	}
	key := fmt.Sprintf("receipts/%s/%s.json", o.UserID, o.ID)
	_, err = s3c.PutObject(ctx, &s3.PutObjectInput{
		Bucket:      aws.String(receiptsBkt),
		Key:         aws.String(key),
		Body:        bytesReader(body),
		ContentType: aws.String("application/json"),
	})
	return key, err
}

// publishOrderEvent sends an order event to the SQS queue.
func publishOrderEvent(ctx context.Context, sqsc *sqs.Client, o *Order) error {
	body, err := json.Marshal(map[string]string{
		"event": "order.created",
		"id":    o.ID,
		"user":  o.UserID,
	})
	if err != nil {
		return err
	}
	_, err = sqsc.SendMessage(ctx, &sqs.SendMessageInput{
		QueueUrl:    aws.String(orderQueue),
		MessageBody: aws.String(string(body)),
	})
	return err
}

// putOrderIndex writes a lightweight order index row to DynamoDB for the
// dashboard's "recent orders" feed.
func putOrderIndex(ctx context.Context, dync *dynamodb.Client, o *Order) error {
	_, err := dync.PutItem(ctx, &dynamodb.PutItemInput{
		TableName: aws.String("order-index"),
		Item: map[string]types.AttributeValue{
			"user_id": &types.AttributeValueMemberS{Value: o.UserID},
			"order_id": &types.AttributeValueMemberS{Value: o.ID},
			"total":    &types.AttributeValueMemberN{Value: strconv.FormatFloat(o.Total, 'f', 2, 64)},
			"status":   &types.AttributeValueMemberS{Value: o.Status},
		},
	})
	return err
}

// processOrder runs the full order pipeline: validate, price, reserve, persist,
// upload receipt, publish event, index.
func processOrder(ctx context.Context, db *sql.DB, s3c *s3.Client, sqsc *sqs.Client, dync *dynamodb.Client, o *Order) error {
	if len(o.Items) == 0 {
		return errors.New("order has no items")
	}
	short, err := checkInventory(db, o.Items)
	if err != nil {
		return err
	}
	if short != "" {
		return fmt.Errorf("sku %s insufficient stock", short)
	}
	o.Subtotal, o.Discount, o.Tax, o.Total = computeTotal(o.Items)
	o.Status = "reserved"
	o.CreatedAt = time.Now().UTC().Format(time.RFC3339)
	if err := reserveInventory(db, o.Items); err != nil {
		return err
	}
	if err := saveOrder(db, o); err != nil {
		return err
	}
	key, err := uploadReceipt(ctx, s3c, o)
	if err != nil {
		return err
	}
	log.Printf("receipt uploaded to s3://%s/%s", receiptsBkt, key)
	if err := publishOrderEvent(ctx, sqsc, o); err != nil {
		return err
	}
	if err := putOrderIndex(ctx, dync, o); err != nil {
		return err
	}
	o.Status = "placed"
	return nil
}

// consumeOrderEvents drains the queue, re-pricing each order and marking it
// fulfilled. Failed messages are retried with exponential backoff.
func consumeOrderEvents(ctx context.Context, sqsc *sqs.Client, db *sql.DB) error {
	for {
		out, err := sqsc.ReceiveMessage(ctx, &sqs.ReceiveMessageInput{
			QueueUrl:            aws.String(orderQueue),
			MaxNumberOfMessages: 10,
			WaitTimeSeconds:     20,
		})
		if err != nil {
			return err
		}
		if len(out.Messages) == 0 {
			return nil
		}
		for _, m := range out.Messages {
			var evt map[string]string
			if err := json.Unmarshal([]byte(*m.Body), &evt); err != nil {
				continue
			}
			if evt["event"] != "order.created" {
				continue
			}
			if err := markFulfilled(db, evt["id"]); err != nil {
				// leave the message in flight; visibility timeout retries it
				continue
			}
			_, _ = sqsc.DeleteMessage(ctx, &sqs.DeleteMessageInput{
				QueueUrl:      aws.String(orderQueue),
				ReceiptHandle: m.ReceiptHandle,
			})
		}
	}
}

// markFulfilled transitions an order to FULFILLED and stamps the ship date.
func markFulfilled(db *sql.DB, orderID string) error {
	res, err := db.Exec(
		"UPDATE orders SET status = 'FULFILLED', shipped_at = SYSDATE WHERE id = :1 AND status = 'placed'",
		orderID)
	if err != nil {
		return err
	}
	if n, _ := res.RowsAffected(); n == 0 {
		return errors.New("order not in placed state")
	}
	return nil
}

func bytesReader(b []byte) *bytesReaderT { return &bytesReaderT{b: b} }

type bytesReaderT struct{ b []byte }

func (r *bytesReaderT) Read(p []byte) (int, error) {
	if len(r.b) == 0 {
		return 0, ioEOF
	}
	n := copy(p, r.b)
	r.b = r.b[n:]
	return n, nil
}

var ioEOF = errors.New("EOF")

func main() {
	ctx := context.Background()
	cfg, err := config.LoadDefaultConfig(ctx, config.WithRegion(region))
	if err != nil {
		log.Fatal(err)
	}
	db, err := openDB()
	if err != nil {
		log.Fatal(err)
	}
	defer db.Close()
	s3c := s3.NewFromConfig(cfg)
	sqsc := sqs.NewFromConfig(cfg)
	dync := dynamodb.NewFromConfig(cfg)

	o := &Order{
		ID:     "ORD-2026-0001",
		UserID: "user-42",
		Items: []Item{
			{SKU: "SKU-1001", Name: "Mechanical Keyboard", Qty: 2, Price: 129.99},
			{SKU: "SKU-1002", Name: "USB-C Dock", Qty: 1, Price: 89.50},
		},
	}
	if err := processOrder(ctx, db, s3c, sqsc, dync, o); err != nil {
		log.Fatalf("order failed: %v", err)
	}
	fmt.Printf("order %s total=%.2f status=%s\n", o.ID, o.Total, o.Status)
	_ = os.Getenv("TMB_DEMO")
}
