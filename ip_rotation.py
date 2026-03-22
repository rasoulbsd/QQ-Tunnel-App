import random
import time


class IPRotator:
    def __init__(self, ips_file: str, strategy: str = "per_packet", interval_seconds: float = 60.0):
        self.strategy = strategy
        self.interval = interval_seconds
        self.index = 0
        self.last_rotation_time = time.monotonic()
        self.ips: list[str] = []
        self._load_ips(ips_file)
        if not self.ips:
            raise ValueError(f"No IPs loaded from {ips_file}")

    def _load_ips(self, path: str) -> None:
        with open(path) as f:
            for line in f:
                line = line.split("//")[0].strip()
                if line:
                    self.ips.append(line)

    def next_ip(self) -> str:
        if self.strategy == "per_packet":
            ip = self.ips[self.index]
            self.index = (self.index + 1) % len(self.ips)
            return ip
        elif self.strategy == "random":
            return random.choice(self.ips)
        elif self.strategy == "time_based":
            now = time.monotonic()
            if now - self.last_rotation_time >= self.interval:
                self.index = (self.index + 1) % len(self.ips)
                self.last_rotation_time = now
            return self.ips[self.index]
        else:
            raise ValueError(f"Unknown rotation strategy: {self.strategy}")
