"""Pure selected event-time window and retry policies; no distributed claims."""
from dataclasses import dataclass, field
import math


@dataclass
class Windows:
    width: int = 60
    grace: int = 10
    capacity: int = 8
    watermark: int = 0
    pending: dict = field(default_factory=dict)

    def __post_init__(self):
        if (self.width < 1 or self.grace < 0 or self.capacity < 1):
            raise ValueError("invalid window policy")

    # tag::window[]
    def add(self, seconds, delta):
        if type(seconds) is not int or seconds < 0:
            raise ValueError("invalid event time")
        if type(delta) is not int or not 1 <= delta <= 1000:
            raise ValueError("invalid delta")
        start = seconds // self.width * self.width
        if self.watermark >= start + self.width + self.grace:
            return "late"
        if (start not in self.pending
                and len(self.pending) >= self.capacity):
            return "capacity"
        self.pending[start] = self.pending.get(start, 0) + delta
        return "admitted"

    def advance(self, watermark):
        if type(watermark) is not int or watermark < self.watermark:
            raise ValueError("watermark must not regress")
        self.watermark = watermark
        ready = sorted(start for start in self.pending
                       if start + self.width + self.grace <= watermark)
        return [(start, self.pending.pop(start)) for start in ready]
    # end::window[]


class Retryable(Exception):
    pass


class RetryBudget(Exception):
    pass


# tag::retry[]
def retry(call, *, now, sleep, fraction, deadline, attempts=4,
          base=1.0, cap=4.0):
    """Only for a call with established safe repeated effects."""
    if (not 1 <= attempts <= 32 or not 0 < base <= cap
            or not all(map(math.isfinite, (deadline, base, cap)))):
        raise ValueError("invalid retry policy")
    for attempt in range(attempts):
        if now() >= deadline:
            raise RetryBudget("deadline")
        try:
            return call()
        except Retryable:
            if attempt + 1 == attempts:
                raise RetryBudget("attempts") from None
            sample = fraction()
            if not 0 <= sample <= 1:
                raise ValueError("invalid jitter")
            wait = min(cap, base * 2**attempt) * sample
            if now() + wait >= deadline:
                raise RetryBudget("deadline") from None
            sleep(wait)
# end::retry[]


class OpenCircuit(Exception):
    pass


# tag::breaker[]
@dataclass
class Circuit:
    """Sequential teaching model, not a thread-safe breaker."""
    threshold: int = 2
    cooldown: int = 10
    failures: int = 0
    opened: int | None = None

    def __post_init__(self):
        if self.threshold < 1 or self.cooldown < 1:
            raise ValueError("invalid circuit policy")

    def call(self, operation, now):
        if (self.opened is not None
                and now < self.opened + self.cooldown):
            raise OpenCircuit()
        try:
            result = operation()
        except Retryable:
            self.failures += 1
            if self.failures >= self.threshold:
                self.opened = now
            raise
        self.failures = 0
        self.opened = None
        return result
# end::breaker[]
