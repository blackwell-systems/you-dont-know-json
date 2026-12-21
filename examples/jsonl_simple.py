"""The smallest useful JSON Lines reader."""
# tag::loop[]
import json

with open("profile_events.jsonl", encoding="utf-8") as lines:
    failures = sum(json.loads(line)["status"] >= 400 for line in lines)

print(failures)
# end::loop[]
