"""On-prem Python app: RabbitMQ (pika) + MongoDB (pymongo)."""
import pika
from pymongo import MongoClient

RABBIT_HOST = "localhost"
RABBIT_PORT = 5672
RABBIT_VHOST = "/"
RABBIT_USER = "guest"
RABBIT_PASSWORD = "guest"
MONGO_URI = "mongodb://localhost:27017/orders"

connection = pika.BlockingConnection(
    pika.ConnectionParameters(
        host=RABBIT_HOST,
        port=RABBIT_PORT,
        virtual_host=RABBIT_VHOST,
        credentials=pika.PlainCredentials(RABBIT_USER, RABBIT_PASSWORD),
    )
)
channel = connection.channel()
channel.queue_declare(queue="orders.queue")

mongo = MongoClient(MONGO_URI)
db = mongo["orders"]
coll = db["orders"]


def publish_order(order_id, payload):
    channel.basic_publish(exchange="", routing_key="orders.queue", body=payload)


def save_order(order_id, doc):
    coll.insert_one({"_id": order_id, **doc})


def get_order(order_id):
    return coll.find_one({"_id": order_id})
