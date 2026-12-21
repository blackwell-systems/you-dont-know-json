"""Refresh-family state model; identifiers are labels, not credentials."""
import threading


class RejectedRefresh(ValueError):
    pass


class RefreshFamily:
    def __init__(self, first, expires_at):
        self.active = first
        self.used = set()
        self.expires_at = expires_at
        self.revoked = False
        self.lock = threading.Lock()

    # tag::rotate-refresh[]
    def rotate(self, presented, successor, now):
        with self.lock:
            if self.revoked or now >= self.expires_at:
                raise RejectedRefresh("Family unavailable")
            if presented in self.used:
                self.revoked = True
                self.active = None
                raise RejectedRefresh("Family revoked")
            if presented != self.active:
                raise RejectedRefresh("Unknown identifier")
            if successor == presented or successor in self.used:
                raise ValueError("Successor must be fresh")
            self.used.add(presented)
            self.active = successor
            return successor
    # end::rotate-refresh[]
