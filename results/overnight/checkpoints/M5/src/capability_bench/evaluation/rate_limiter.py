import asyncio
import time
from collections import deque


class Window:
    """Single coordinator. Admission lock is held through durable reservation."""

    def __init__(self, rpm, tpm, clock=time.monotonic, sleep=asyncio.sleep):
        if min(rpm, tpm) < 1:
            raise ValueError("Positive quotas required")
        self.rpm, self.tpm = rpm, tpm
        self.clock, self.sleep = clock, sleep
        self.lock = asyncio.Lock()
        self.events = deque()
        self.tokens = 0

    async def wait(self, tokens):
        if tokens > self.tpm:
            raise ValueError("Request exceeds TPM")
        while True:
            now = self.clock()
            while self.events and self.events[0][0] <= now - 60:
                self.tokens -= self.events.popleft()[1]
            if len(self.events) < self.rpm and self.tokens + tokens <= self.tpm:
                return
            await self.sleep(max(0.001, self.events[0][0] + 60 - now))

    def record(self, tokens):
        self.events.append((self.clock(), tokens))
        self.tokens += tokens
