"""Send the seven records of chapter 12 to a Kafka topic."""
# tag::send[]
import sys

from confluent_kafka import Producer

from pipeline_demo import LINES

producer = Producer({"bootstrap.servers": sys.argv[1]})
for line in LINES:
    producer.produce("views", key="user-a", value=line.rstrip(b"\n"))
if producer.flush(10):
    raise SystemExit("some records were not sent")
# end::send[]
