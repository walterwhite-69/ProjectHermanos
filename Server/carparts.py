from __future__ import annotations

from dataclasses import dataclass, field
import math
import random

SLOT_RAM, SLOT_ARMOR, SLOT_BOOST, SLOT_JUMP, SLOT_LAUNCHER, SLOT_TURRET = range(6)
SLOT_CARRIED = 255

RAM, ARMOR, BOOST, REPAIR, JUMP, REPAIR_KIT, MISSILE, LAUNCHER = 901, 902, 903, 904, 905, 906, 912, 913
PART_SLOTS = {RAM: SLOT_RAM, ARMOR: SLOT_ARMOR, BOOST: SLOT_BOOST, JUMP: SLOT_JUMP, LAUNCHER: SLOT_LAUNCHER}
PARTS = (*PART_SLOTS, REPAIR, REPAIR_KIT, MISSILE)
PART_WEIGHTS = {RAM: 12, ARMOR: 12, BOOST: 14, JUMP: 9, LAUNCHER: 14, REPAIR: 14, REPAIR_KIT: 10, MISSILE: 15}
PICKUP_COUNT = {MISSILE: 2}

COOLDOWN_S = {BOOST: 10.0, JUMP: 10.0}
ARMOR_SHIELD = 0.20
JUMP_HP_COST = 10
JUMP_MIN_HP = 50
REPAIR_HP = 100
REPAIR_KIT_HP = 200
REPAIR_KIT_S = 5.0

MISSILE_CONFIG_ID = 12
RACK_SIZE = 2
RELOAD_S = 2.0
FLIGHT_S = 6.0
ACCELERATE_S = 1.25
TOP_SPEED = 50.0
TURN_RATE = 60.0
LOCK_RANGE = 45.0
CORE_RADIUS = 3.0
CORE_DAMAGE = 80.0
BLAST_RADIUS = 8.0
EDGE_DAMAGE = 40.0
MISSILE_LENGTH = 2.0

STATE_MOUNTED = 0x40
TARGET_NONE, TARGET_VEHICLE, TARGET_ZOMBIE = range(3)


def random_part() -> tuple[int, int]:
    did = random.choices(tuple(PART_WEIGHTS), tuple(PART_WEIGHTS.values()))[0]
    return did, PICKUP_COUNT.get(did, 1)


@dataclass
class CarKit:
    items: dict[int, list[int]] = field(default_factory=dict)
    slots: dict[int, int] = field(default_factory=dict)
    ready_at: dict[int, float] = field(default_factory=dict)
    rack: dict[int, int] = field(default_factory=dict)
    next_load_t: float = 0.0
    repair_started_at: float | None = None

    def uid_of(self, data_id: int) -> int:
        return next((uid for uid, (did, _count) in self.items.items() if did == data_id), 0)

    def count(self, data_id: int) -> int:
        return self.items.get(self.uid_of(data_id), (0, 0))[1]

    def has(self, slot: int) -> bool:
        return slot in self.slots

    def fit(self, uid: int, data_id: int) -> None:
        self.items[uid] = [data_id, 1]
        self.slots[PART_SLOTS[data_id]] = uid

    def stack(self, uid: int, data_id: int, count: int) -> int:
        held = self.uid_of(data_id)
        if held:
            self.items[held][1] += count
            return held
        self.items[uid] = [data_id, count]
        return uid

    def spend(self, uid: int) -> int:
        self.items[uid][1] -= 1
        left = self.items[uid][1]
        if left <= 0:
            del self.items[uid]
        return max(0, left)

    def shielded(self, dmg: int) -> int:
        return max(1, round(dmg * (1.0 - ARMOR_SHIELD))) if self.has(SLOT_ARMOR) else dmg

    def start(self, data_id: int, now: float) -> bool:
        if now < self.ready_at.get(data_id, 0.0):
            return False
        self.ready_at[data_id] = now + COOLDOWN_S[data_id]
        return True

    def free_rail(self) -> int | None:
        if not self.has(SLOT_LAUNCHER) or self.count(MISSILE) <= len(self.rack):
            return None
        return next((rail for rail in range(RACK_SIZE) if rail not in self.rack), None)

    def rows(self, now: float) -> list[tuple[int, int, int, int, int]]:
        fitted = {uid: slot for slot, uid in self.slots.items()}
        return [
            (fitted.get(uid, SLOT_CARRIED), did, uid, count, int(max(0.0, self.ready_at.get(did, 0.0) - now) * 1000))
            for uid, (did, count) in self.items.items()
        ]


@dataclass
class Missile:
    missile_id: int
    owner_id: int
    car_id: int
    pos: list[float]
    heading: tuple[float, float, float]
    launch_speed: float
    target_id: int
    target_type: int
    aim: tuple[float, float, float]
    age: float = 0.0

    @property
    def speed(self) -> float:
        return min(TOP_SPEED, self.launch_speed + TOP_SPEED * self.age / ACCELERATE_S)

    @property
    def velocity(self) -> tuple[float, float, float]:
        return tuple(axis * self.speed for axis in self.heading)

    def fly(self, target: tuple[float, float, float] | None, dt: float) -> None:
        self.age += dt
        if target is not None:
            self.heading = turn(self.heading, direction(self.pos, target), math.radians(TURN_RATE) * dt)
        self.pos = [at + axis * self.speed * dt for at, axis in zip(self.pos, self.heading)]


def direction(start, end) -> tuple[float, float, float]:
    gap = [b - a for a, b in zip(start, end)]
    length = math.hypot(*gap)
    return tuple(axis / length for axis in gap) if length > 1e-4 else (0.0, 0.0, 1.0)


def turn(heading, wanted, limit: float) -> tuple[float, float, float]:
    dot = max(-1.0, min(1.0, sum(a * b for a, b in zip(heading, wanted))))
    angle = math.acos(dot)
    if angle <= limit:
        return wanted
    side = direction((0.0, 0.0, 0.0), [w - h * dot for h, w in zip(heading, wanted)])
    return tuple(h * math.cos(limit) + s * math.sin(limit) for h, s in zip(heading, side))
