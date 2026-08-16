package com.x;
import java.util.Properties;
import org.apache.kafka.clients.producer.KafkaProducer;
import org.apache.kafka.clients.producer.ProducerRecord;

public class OrderProducer {
    private final KafkaProducer<String, String> producer;

    public OrderProducer() {
        Properties p = new Properties();
        p.put("bootstrap.servers", "localhost:9092");
        p.put("key.serializer", "org.apache.kafka.common.serialization.StringSerializer");
        p.put("value.serializer", "org.apache.kafka.common.serialization.StringSerializer");
        this.producer = new KafkaProducer<>(p);
    }

    public void produce(String orderId) {
        producer.send(new ProducerRecord<>("orders.topic", orderId, orderId));
    }
}
