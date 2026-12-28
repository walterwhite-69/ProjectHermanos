from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
import math
import random
from typing import Iterator

CELL = 16.0
GROUND_FLOOR, UPPER_FLOOR, ROOF, YARD = range(4)

ASSAULT_COMMON = (2, 6, 11, 12, 24, 28)
SMG_COMMON = (7, 8, 15, 32)
SHOTGUNS = (5, 20, 29)
PISTOLS = (3, 9, 10, 25)
MARKSMAN = (13, 18, 21, 26)
MELEE = (16, 17, 27)
HEAVY = (19, 30)
SPECIAL = (4, 14, 22, 23, 31, 93)
AIRDROP_WEAPONS = (4, 14, 19, 23, 30, 31)

AMMO_STACK = {201: 30, 202: 20, 203: 5, 204: 8, 205: 30, 206: 5, 207: 2, 208: 20}

CATEGORY_WEIGHTS = {
    GROUND_FLOOR: {"weapon": 26, "ammo": 15, "heal": 13, "armor": 13, "bag": 6, "attachment": 14, "throwable": 7, "gloo": 5, "utility": 1},
    UPPER_FLOOR: {"weapon": 28, "ammo": 11, "heal": 13, "armor": 16, "bag": 6, "attachment": 14, "throwable": 6, "gloo": 5, "utility": 1},
    ROOF: {"weapon": 32, "ammo": 10, "heal": 11, "armor": 17, "bag": 5, "attachment": 14, "throwable": 5, "gloo": 5, "utility": 1},
    YARD: {"weapon": 20, "ammo": 20, "heal": 14, "armor": 9, "bag": 6, "attachment": 12, "throwable": 12, "gloo": 5, "utility": 2},
}

KIND_KEEP = {GROUND_FLOOR: 1.0, UPPER_FLOOR: 1.0, ROOF: 0.8, YARD: 0.55}
KIND_QUALITY = {GROUND_FLOOR: 0.0, UPPER_FLOOR: 0.12, ROOF: 0.18, YARD: -0.12}

ATTACHMENTS_BY_TIER = (
    (501, 511, 521, 532, 541),
    (502, 512, 522, 533, 534, 542),
    (503, 504, 513, 523, 524, 535, 536, 537, 543),
)


@dataclass(frozen=True)
class LootSpot:
    pos: tuple[float, float, float]
    items: list[tuple[int, int]] = field(default_factory=list)


class PickupStore(dict):

    def __init__(self) -> None:
        super().__init__()
        self._cells: dict[tuple[int, int], dict[int, object]] = defaultdict(dict)

    @staticmethod
    def _key(pos) -> tuple[int, int]:
        return math.floor(pos[0] / CELL), math.floor(pos[2] / CELL)

    def __setitem__(self, uid: int, item) -> None:
        old = self.get(uid)
        if old is not None:
            self._cells[self._key(old.pos)].pop(uid, None)
        super().__setitem__(uid, item)
        self._cells[self._key(item.pos)][uid] = item

    def __delitem__(self, uid: int) -> None:
        self._cells[self._key(self[uid].pos)].pop(uid, None)
        super().__delitem__(uid)

    def pop(self, uid: int, default=None):
        item = self.get(uid)
        if item is None:
            return default
        del self[uid]
        return item

    def near(self, x: float, z: float, radius: float) -> Iterator:
        r2 = radius * radius
        for cx in range(math.floor((x - radius) / CELL), math.floor((x + radius) / CELL) + 1):
            for cz in range(math.floor((z - radius) / CELL), math.floor((z + radius) / CELL) + 1):
                for item in list(self._cells.get((cx, cz), {}).values()):
                    if (item.pos[0] - x) ** 2 + (item.pos[2] - z) ** 2 <= r2:
                        yield item


class LootGenerator:

    def __init__(self, valid_ids: set[int], weapon_meta: dict[int, tuple[str, int, int, int]]) -> None:
        self.valid = valid_ids
        self.weapon_meta = weapon_meta

    def usable(self, ids) -> list[int]:
        return [i for i in ids if not self.valid or i in self.valid]

    def _pick(self, ids) -> int:
        return random.choice(self.usable(ids) or [102])

    def weapon(self, quality: float) -> list[tuple[int, int]]:
        roll = random.random() + quality * 0.5
        if roll > 1.05:
            pool = HEAVY + SPECIAL
        elif roll > 0.92:
            pool = MARKSMAN + HEAVY
        elif roll > 0.62:
            pool = ASSAULT_COMMON
        elif roll > 0.28:
            pool = SMG_COMMON
        elif roll > 0.12:
            pool = SHOTGUNS
        elif roll > 0.03:
            pool = PISTOLS
        else:
            pool = MELEE
        did = self._pick(pool)
        ammo = self.weapon_meta.get(did, ("", 0, 0, 0))[2]
        return [(did, 1)] + self.ammo(ammo, random.randint(1, 2))

    def ammo(self, did: int, stacks: int = 1) -> list[tuple[int, int]]:
        if did not in AMMO_STACK or not self.usable([did]):
            return []
        return [(did, AMMO_STACK[did] * stacks)]

    def _tier(self, quality: float) -> int:
        roll = random.random() + quality * 0.45
        return 2 if roll > 0.93 else (1 if roll > 0.6 else 0)

    def roll(self, category: str, quality: float) -> list[tuple[int, int]]:
        if category == "weapon":
            return self.weapon(quality)
        if category == "ammo":
            did = random.choices((201, 205, 202, 204, 203, 206, 207), (30, 30, 12, 12, 10, 3, 3))[0]
            return self.ammo(did, random.randint(1, 3))
        tier = self._tier(quality)
        if category == "armor":
            return [(self._pick(((301, 304), (302, 305), (303, 306))[tier]), 1)]
        if category == "bag":
            return [(self._pick((401 + tier,)), 1)]
        if category == "attachment":
            return [(self._pick(ATTACHMENTS_BY_TIER[tier]), 1)]
        if category == "throwable":
            return [(self._pick((601, 601, 602, 603, 1401)), 1)]
        if category == "gloo":
            return [(self._pick((1201,)), random.randint(1, 2))]
        if category == "utility":
            return [(self._pick((705, 1002, 1101, 1102)), 1)]
        return [(self._pick((102,)), 1)]

    def _house_quality(self, points) -> dict[int, float]:
        centres: dict[int, tuple[float, float]] = {}
        for _k, house, x, _y, z in points:
            centres.setdefault(house, (x, z))
        grid: dict[tuple[int, int], int] = defaultdict(int)
        for x, z in centres.values():
            grid[int(x // 90), int(z // 90)] += 1
        out = {}
        for house, (x, z) in centres.items():
            cx, cz = int(x // 90), int(z // 90)
            nearby = sum(grid.get((cx + a, cz + b), 0) for a in (-1, 0, 1) for b in (-1, 0, 1))
            out[house] = min(0.45, nearby * 0.018) + random.uniform(-0.05, 0.12)
        return out

    def spread(self, points, limit: int) -> list[LootSpot]:
        quality = self._house_quality(points)
        by_house: dict[int, list] = defaultdict(list)
        for p in points:
            by_house[p[1]].append(p)
        guaranteed = []
        extra = []
        for house, pts in by_house.items():
            random.shuffle(pts)
            indoor = [p for p in pts if p[0] in (GROUND_FLOOR, UPPER_FLOOR)] or pts
            starters = indoor[:3]
            for p, category in zip(starters, ("weapon", random.choice(("armor", "heal")), "ammo")):
                guaranteed.append((p, category))
            extra.extend(p for p in pts if p not in starters and random.random() < KIND_KEEP[p[0]])
        random.shuffle(extra)
        spots = []
        for p, category in guaranteed + [(p, None) for p in extra[:max(0, limit - len(guaranteed))]]:
            kind, house, x, y, z = p
            q = quality[house] + KIND_QUALITY[kind]
            if category is None:
                weights = CATEGORY_WEIGHTS[kind]
                category = random.choices(list(weights), list(weights.values()))[0]
            items = self.roll(category, q)
            if items:
                spots.append(LootSpot((x, y, z), items))
        return spots

    def airdrop(self) -> list[tuple[int, int]]:
        did = self._pick(AIRDROP_WEAPONS)
        items = [(did, 1)] + self.ammo(self.weapon_meta.get(did, ("", 0, 0, 0))[2], 3)
        items += [(self._pick((303,)), 1), (self._pick((306,)), 1), (self._pick((403,)), 1), (102, 3), (self._pick((1201,)), 3)]
        items.append((self._pick(ATTACHMENTS_BY_TIER[2]), 1))
        return items

    def resupply(self) -> list[tuple[int, int]]:
        return [item for category in ("weapon", "armor", "heal", "gloo") for item in self.roll(category, KIND_QUALITY[ROOF])]
