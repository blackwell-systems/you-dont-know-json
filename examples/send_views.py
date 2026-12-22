"""Send the seven records of chapter 12 to a Kafka topic."""
# tag::send[]
import sys

from confluent_kafka import Producer

from pipeline_demo import LINES

producer = Producer({"bootstrap.servers": sys.argv[1]})
errors = []
for line in LINES:
    producer.produce("views", key="user-a", value=line.rstrip(b"\n"),
                     on_delivery=lambda error, _: errors.append(error))
if producer.flush(10) or any(errors):
    raise SystemExit("some records were not sent")
# end::send[]
