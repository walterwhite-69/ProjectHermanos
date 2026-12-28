from __future__ import annotations

from dataclasses import dataclass
import math
import random

from mapdata import MapData

SPAN_WAITING = 1
SPAN_SHRINKING = 2
ZONE_DPS = (1, 2, 4, 7, 12)

BOMB_WARNING_S = 10.0
BOMB_RAIN_S = 24.0
BOMB_RADIUS = 8.0


@dataclass(frozen=True)
class ZoneSpan:
    stage: int
    outer_center: tuple[float, float]
    outer_radius: int
    inner_center: tuple[float, float]
    inner_radius: int
    kind: int
    start_ms: int
    end_ms: int


def pick_zone_center(
    terrain: MapData,
    center: tuple[float, float],
    outer_radius: float,
    inner_radius: float,
) -> tuple[float, float]:
    reach = max(0.0, outer_radius - inner_radius)
    best = None
    for _ in range(48):
        a = random.uniform(0.0, math.tau)
        d = reach * math.sqrt(random.random())
        x = center[0] + math.cos(a) * d
        z = center[1] + math.sin(a) * d
        if not terrain.is_walkable(x, z):
            continue
        land = terrain.land_fraction(x, z, max(12.0, inner_radius))
        if best is None or land > best[0]:
            best = (land, x, z)
        if land >= 0.92:
            break
    if best is None:
        return terrain.nearest_walkable(center[0], center[1], min(60.0, max(4.0, reach)))
    return best[1], best[2]


class SafeZone:

    def __init__(
        self,
        stages: list[tuple[int, int, int, int]],
        center: tuple[float, float],
        terrain: MapData,
        *,
        closed_from_start: bool = False,
    ) -> None:
        self.stages = stages
        self.closed_from_start = closed_from_start
        self.terrain = terrain
        self.stage = 0
        self.shrinking = False
        self.start_s = 0.0
        self.outer_center = [float(center[0]), float(center[1])]
        self.outer_radius = float(stages[0][2])
        self.inner_center = list(pick_zone_center(terrain, center, stages[0][2], stages[0][3]))
        self.inner_radius = float(stages[0][3])
        self._from_center = tuple(self.outer_center)
        self._damage_clock = 0.0

    @property
    def finished(self) -> bool:
        return self.stage >= len(self.stages)

    @property
    def harmful(self) -> bool:
        return self.closed_from_start or self.stage > 0 or self.shrinking

    def _shown_stage(self, stage: int) -> int:
        return stage + 1 if self.closed_from_start else stage

    def span(self) -> ZoneSpan:
        if self.finished:
            end = int(self.start_s * 1000)
            here = (self.outer_center[0], self.outer_center[1])
            return ZoneSpan(self._shown_stage(len(self.stages) - 1), here, int(self.outer_radius), here, int(self.outer_radius), SPAN_WAITING, end, end)
        wait_s, shrink_s, start_radius, _end = self.stages[self.stage]
        start = int(round(self.start_s * 1000))
        length = (shrink_s if self.shrinking else wait_s) * 1000
        return ZoneSpan(
            self._shown_stage(self.stage),
            self._from_center,
            int(start_radius),
            (self.inner_center[0], self.inner_center[1]),
            int(self.inner_radius),
            SPAN_SHRINKING if self.shrinking else SPAN_WAITING,
            start,
            start + int(length),
        )

    def step(self, elapsed: float) -> bool:
        changed = False
        while not self.finished:
            wait_s, shrink_s, start_radius, end_radius = self.stages[self.stage]
            if not self.shrinking:
                if elapsed < self.start_s + wait_s:
                    return changed
                self.shrinking = True
                self.start_s += wait_s
                changed = True
                continue
            t = min(1.0, (elapsed - self.start_s) / max(0.1, shrink_s))
            self.outer_radius = start_radius + (end_radius - start_radius) * t
            for axis in (0, 1):
                self.outer_center[axis] = self._from_center[axis] + (self.inner_center[axis] - self._from_center[axis]) * t
            if t < 1.0:
                return changed
            self._advance(shrink_s)
            changed = True
        return changed

    def _advance(self, shrink_s: float) -> None:
        self.stage += 1
        self.shrinking = False
        self.start_s += shrink_s
        self._from_center = (self.outer_center[0], self.outer_center[1])
        if self.finished:
            self.inner_center = list(self.outer_center)
            self.inner_radius = self.outer_radius
            return
        _wait, _shrink, start_radius, end_radius = self.stages[self.stage]
        self.inner_radius = float(end_radius)
        self.inner_center = list(pick_zone_center(self.terrain, self._from_center, start_radius, end_radius))

    def damage_due(self, dt: float, max_hp: int) -> int:
        self._damage_clock += dt
        if self._damage_clock < 1.0:
            return 0
        self._damage_clock -= 1.0
        dps = ZONE_DPS[min(self.stage, len(ZONE_DPS) - 1)]
        return max(1, round(dps * max_hp / 200))

    def is_outside(self, x: float, z: float) -> bool:
        return math.hypot(x - self.outer_center[0], z - self.outer_center[1]) > self.outer_radius

    def distance_to_safety(self, x: float, z: float) -> float:
        return math.hypot(x - self.inner_center[0], z - self.inner_center[1]) - self.inner_radius

    def time_left(self, elapsed: float) -> float:
        if self.finished:
            return 0.0
        wait_s, shrink_s, _r0, _r1 = self.stages[self.stage]
        return max(0.0, self.start_s + (shrink_s if self.shrinking else wait_s + shrink_s) - elapsed)


@dataclass(frozen=True)
class Bomb:
    at_s: float
    x: float
    z: float


class DangerZone:

    def __init__(self, terrain: MapData, x: float, z: float, radius: int, elapsed: float) -> None:
        self.x = x
        self.z = z
        self.radius = radius
        self.ends_at = elapsed + BOMB_WARNING_S + BOMB_RAIN_S + 1.0
        self.started_at = elapsed
        count = max(10, int(radius * radius / 420))
        self.bombs: list[Bomb] = []
        while len(self.bombs) < count:
            a = random.uniform(0.0, math.tau)
            d = (radius - BOMB_RADIUS) * math.sqrt(random.random())
            at = elapsed + BOMB_WARNING_S + BOMB_RAIN_S * random.random()
            self.bombs.append(Bomb(at, x + math.cos(a) * d, z + math.sin(a) * d))
        self.bombs.sort(key=lambda b: b.at_s)

    @classmethod
    def place(cls, terrain: MapData, zone: SafeZone, elapsed: float) -> DangerZone | None:
        radius = int(min(90, max(40, zone.outer_radius * 0.22)))
        reach = zone.outer_radius - radius
        if reach <= radius * 0.5:
            return None
        spot = None
        for _ in range(12):
            candidate = terrain.random_land(zone.outer_center[0], zone.outer_center[1], reach)
            if candidate and terrain.land_fraction(*candidate, radius) > 0.85:
                spot = candidate
                break
        return cls(terrain, spot[0], spot[1], radius, elapsed) if spot else None

    @property
    def duration_ms(self) -> int:
        return int((self.ends_at - self.started_at) * 1000)

    def contains(self, x: float, z: float, margin: float = 0.0) -> bool:
        return math.hypot(x - self.x, z - self.z) <= self.radius + margin

    def due(self, elapsed: float) -> list[Bomb]:
        ready = [b for b in self.bombs if b.at_s <= elapsed]
        self.bombs = [b for b in self.bombs if b.at_s > elapsed]
        return ready
