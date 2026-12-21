"""Count profile views from a Kafka topic, setting unusable messages aside.

One process, one SQLite file. The database transaction comes first, then the
offset. Any failure that is not the message's own fault stops the program.
"""
import random
import sqlite3
import sys
import time

from confluent_kafka import Consumer, KafkaException, Producer

from jsonl_records import decode_payload
from pipeline_event import Rejected, normalize
from pipeline_store import apply_effect, connect, transaction
from pipeline_time import Retryable, retry


# tag::store[]
def store(db, event):
    def write_once():
        try:
            with transaction(db):
                return apply_effect(db, event)
        except sqlite3.OperationalError as error:
            raise Retryable from error

    return retry(write_once, now=time.monotonic, sleep=time.sleep,
                 fraction=random.random,
                 deadline=time.monotonic() + 30)


def handle(db, message):
    try:
        event = normalize(decode_payload(message.value() or b""))
    except Rejected as error:
        return "quarantined", str(error)
    except (ValueError, RecursionError):
        return "quarantined", "invalid-json"
    return store(db, event)
# end::store[]


# tag::set-aside[]
def set_aside(producer, message, reason):
    place = (f"{message.topic()}/{message.partition()}"
             f"/{message.offset()}")
    replies = []
    producer.produce(
        "views-dead", key=message.key(), value=message.value(),
        headers=[("reason", reason), ("source", place)],
        on_delivery=lambda error, _: replies.append(error))
    producer.flush(10)
    if replies != [None]:
        raise RuntimeError(f"{place} was not set aside: {replies}")
# end::set-aside[]


# tag::consume[]
def consume(consumer, producer, db):
    consumer.subscribe(["views"])
    while True:
        message = consumer.poll(1.0)
        if message is None:
            continue
        if message.error():
            raise KafkaException(message.error())
        status, reason = handle(db, message)
        if status == "quarantined":
            set_aside(producer, message, reason)
        consumer.commit(message=message, asynchronous=False)
        print(message.offset(), status, reason or "", flush=True)


def main(servers, path):
    consumer = Consumer({
        "bootstrap.servers": servers, "group.id": "view-counter",
        "enable.auto.commit": False,
        "auto.offset.reset": "earliest"})
    try:
        consume(consumer, Producer({"bootstrap.servers": servers}),
                connect(path))
    finally:
        consumer.close()
# end::consume[]


if __name__ == "__main__":
    main(*sys.argv[1:])
