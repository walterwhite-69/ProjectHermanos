from __future__ import annotations

import math
import random
from typing import TYPE_CHECKING

from .common import (
    ATTACHMENTS,
    GLOO,
    GRENADE,
    MEDKIT,
    SLOT_BAG,
    SLOT_HELMET,
    SLOT_VEST,
    SLOT_WEAPON_P1,
    SLOT_WEAPON_P2,
    SLOT_WEAPON_S1,
    flat_distance,
)
from .nav import walk_to
from .rotation import KEEP_ROTATING_S, spare_time
from .weapons import CLASS_OF, guns, is_gun, value_of

if TYPE_CHECKING:
    from battle import MatchRoom, Participant, PickupItem
    from .mind import BotMind

SUPPLY_CAP = {MEDKIT: 4, GLOO: 4, GRENADE: 2}
SUPPLY_NEED = {MEDKIT: 26.0, GLOO: 22.0, GRENADE: 16.0}
MUSHROOMS = (701, 702, 703, 707)
AMMO_CLIPS = 6
REACH = 2.2
GOAL_SLACK = 1.6
FLOOR_TOLERANCE = 1.3
SCAN_RADIUS = 34.0


def is_equipped_for_war(room: MatchRoom, p: Participant) -> bool:
    held = guns(p)
    primaries = [g for g in held if g[0] != SLOT_WEAPON_S1]
    if not primaries or not p.equipped(SLOT_VEST) or not p.equipped(SLOT_HELMET):
        return False
    stats = room.cfg.weapon_stats[primaries[0][1]]
    return p.count_item(stats.ammo_id) >= stats.clip * 2 and p.count_item(MEDKIT) >= 2


def appraise(room: MatchRoom, p: Participant, mind: BotMind, did: int) -> tuple[float, int | None]:
    held = guns(p)
    if is_gun(did):
        return _appraise_gun(mind, held, did)
    if did in SUPPLY_CAP:
        missing = SUPPLY_CAP[did] - p.count_item(did)
        return (SUPPLY_NEED[did] * missing / SUPPLY_CAP[did], None) if missing > 0 else (0.0, None)
    if did in MUSHROOMS:
        return (9.0, None) if p.ep < p.max_ep * 0.6 else (0.0, None)
    for _slot, gun_did, _uid in held:
        stats = room.cfg.weapon_stats[gun_did]
        if stats.ammo_id == did:
            carried = p.count_item(did)
            cap = max(20, stats.clip * AMMO_CLIPS)
            return (34.0 * (1.0 - carried / cap), None) if carried < cap else (0.0, None)
    slot = room.auto_equip_slot(p, did)
    if slot in (SLOT_VEST, SLOT_HELMET):
        return 38.0 if not p.equipped(slot) else 24.0, slot
    if slot == SLOT_BAG:
        return 12.0, slot
    return 0.0, None


def _appraise_gun(mind: BotMind, held: list[tuple[int, int, int]], did: int) -> tuple[float, int | None]:
    slots = {slot: value_of(gun, mind) for slot, gun, _uid in held}
    if CLASS_OF[did] == "pistol":
        return (40.0 if not held else 0.0), SLOT_WEAPON_S1
    if any(gun == did for _slot, gun, _uid in held):
        return 0.0, None
    primaries = [slots.get(SLOT_WEAPON_P1), slots.get(SLOT_WEAPON_P2)]
    if primaries[0] is None and primaries[1] is None:
        return 90.0 * value_of(did, mind), SLOT_WEAPON_P1
    free = next((s for s, v in zip((SLOT_WEAPON_P1, SLOT_WEAPON_P2), primaries) if v is None), None)
    if free is not None:
        return 26.0 * value_of(did, mind), free
    worst = SLOT_WEAPON_P1 if primaries[0] <= primaries[1] else SLOT_WEAPON_P2
    gain = value_of(did, mind) - min(primaries)
    return (60.0 * gain, worst) if gain > 0.15 else (0.0, None)


def has_time_for(room: MatchRoom, mind: BotMind, it: PickupItem) -> bool:
    x, z = it.pos[0], it.pos[2]
    return not room.zone.is_outside(x, z) and spare_time(room, mind, x, z) > KEEP_ROTATING_S


def _choose_loot(room: MatchRoom, p: Participant, mind: BotMind, radius: float) -> int:
    now = room.elapsed
    best, best_score = 0, 0.35
    for it in room.pickups.near(p.pos[0], p.pos[2], radius):
        if it.bounty_owner not in (0, p.player_id):
            continue
        if it.data_id in ATTACHMENTS or mind.skipped_loot.get(it.unique_id, 0.0) > now:
            continue
        if room.brain.claims.get(it.unique_id, p.player_id) != p.player_id:
            continue
        need, _slot = appraise(room, p, mind, it.data_id)
        if need <= 0.0 or not has_time_for(room, mind, it):
            continue
        if room.danger is not None and room.danger.contains(it.pos[0], it.pos[2]):
            continue
        if abs(it.pos[1] - room.terrain.ground(it.pos[0], it.pos[2])) > FLOOR_TOLERANCE:
            continue
        score = need / (flat_distance(p.pos, it.pos) + 5.0)
        if score > best_score:
            best, best_score = it.unique_id, score
    return best


def release_claim(room: MatchRoom, p: Participant, mind: BotMind) -> None:
    if room.brain.claims.get(mind.loot_target) == p.player_id:
        del room.brain.claims[mind.loot_target]
    mind.loot_target = 0


def _skip(room: MatchRoom, p: Participant, mind: BotMind) -> None:
    mind.skipped_loot[mind.loot_target] = room.elapsed + 45.0
    release_claim(room, p, mind)
    mind.next_loot_scan = 0.0


def step_looting(room: MatchRoom, p: Participant, mind: BotMind, dt: float, radius: float = SCAN_RADIUS) -> bool:
    now = room.elapsed
    it = room.pickups.get(mind.loot_target)
    if it is None:
        release_claim(room, p, mind)
        if now < mind.next_loot_scan:
            return False
        mind.next_loot_scan = now + random.uniform(0.6, 1.0)
        mind.loot_target = _choose_loot(room, p, mind, radius)
        if not mind.loot_target:
            return False
        room.brain.claims[mind.loot_target] = p.player_id
        mind.loot_deadline = now + 5.0 + radius * 0.8
        it = room.pickups[mind.loot_target]
    if now > mind.loot_deadline or mind.stuck >= 2 or not has_time_for(room, mind, it):
        mind.stuck = 0
        _skip(room, p, mind)
        return False
    if flat_distance(p.pos, it.pos) > REACH:
        goal = room.terrain.nearest_walkable(it.pos[0], it.pos[2], 2.0)
        if math.hypot(goal[0] - it.pos[0], goal[1] - it.pos[2]) > GOAL_SLACK:
            _skip(room, p, mind)
            return False
        walk_to(room, p, mind, goal, dt)
        mind.loot_ready_at = now + 0.35
        return True
    mind.path.clear()
    if now >= mind.loot_ready_at:
        _collect(room, p, mind, it)
    return True


def _collect(room: MatchRoom, p: Participant, mind: BotMind, it: PickupItem) -> None:
    need, slot = appraise(room, p, mind, it.data_id)
    release_claim(room, p, mind)
    mind.next_loot_scan = 0.0
    mind.loot_ready_at = room.elapsed + 0.35
    if need > 0.0:
        room.bot_collect(p, it, slot)
