"""On-prem Python app: MySQL + Redis + Kafka + ES + Celery + MinIO."""
import io
from sqlalchemy import create_engine
from kafka import KafkaProducer, KafkaConsumer
import redis
from elasticsearch import Elasticsearch
from celery import Celery
from minio import Minio

DB_URL = "mysql+pymysql://app:secret@127.0.0.1:3306/orders"
r = redis.Redis(host="localhost", port=6379, db=0)
producer = KafkaProducer(bootstrap_servers="localhost:9092")
consumer = KafkaConsumer("orders.topic", bootstrap_servers="localhost:9092")
es = Elasticsearch(["http://localhost:9200"])
celery_app = Celery("worker", broker="redis://localhost:6379/1",
                    backend="redis://localhost:6379/2")
minio_client = Minio("localhost:9000", access_key="miniokey",
                     secret_key="miniosecret", secure=False)


def query_orders(customer_id):
    engine = create_engine(DB_URL)
    return engine.execute(
        "SELECT id, total FROM orders WHERE customer_id=%s", (customer_id,))


def publish_order(order_id):
    producer.send("orders.topic", key=str(order_id).encode())


def cache_get(key):
    return r.get(key)


def cache_set(key, value, ttl=300):
    r.setex(key, ttl, value)


def search_products(q):
    return es.search(index="products", body={"query": {"match": {"name": q}}})


def upload_file(name, data):
    minio_client.put_object("uploads", name, io.BytesIO(data), len(data))


def process_task(order_id):
    return celery_app.send_task("tasks.process", args=[order_id])
