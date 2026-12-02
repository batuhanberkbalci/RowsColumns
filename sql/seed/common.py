"""Helpers shared by the seed modules (deterministic randomness, reference time, slugs)."""
import random
from dataclasses import dataclass
from datetime import datetime

from faker import Faker

SEED = 302  # BBF 302E — same data on every machine
DEMO_PASSWORD = "demo1234"  # documented in README; every seeded account uses it

_TR = str.maketrans("çğıöşüÇĞİÖŞÜ", "cgiosuCGIOSU")


def slug(text):
    """'Şule Çelik' -> 'sule.celik' (ASCII e-mail local part)."""
    ascii_text = text.translate(_TR).lower()
    parts = ["".join(ch for ch in p if ch.isalnum()) for p in ascii_text.split()]
    return ".".join(p for p in parts if p)


@dataclass
class SeedContext:
    rng: random.Random
    fake: Faker
    now: datetime  # database NOW() in Europe/Istanbul, as naive TIMESTAMP

    @classmethod
    def create(cls, cur):
        cur.execute("SELECT date_trunc('minute', NOW())::timestamp AS now")
        now = cur.fetchone()["now"]
        fake = Faker("tr_TR")
        fake.seed_instance(SEED)
        return cls(rng=random.Random(SEED), fake=fake, now=now)
