from __future__ import annotations

import math
import random
from typing import TYPE_CHECKING

from .common import DASH_SPEED, flat_distance
from .nav import walk_to
from .squad import formation_spot

if TYPE_CHECKING:
    from battle import MatchRoom, Participant
    from .mind import BotMind

FOLLOW_GAP = 14.0
HUMAN_GAP = 10.0
KEEP_ROTATING_S = 15.0
EDGE_MARGIN = 25.0
SETTLE_DEPTH = 6.0


def spare_time(room: MatchRoom, mind: BotMind, x: float, z: float) -> float:
    gap = room.zone.distance_to_safety(x, z)
    if gap <= 0.0:
        return math.inf
    return room.zone.time_left(room.elapsed) - gap / DASH_SPEED * 1.4 - mind.skill.rotate_margin


def pressed_by_zone(room: MatchRoom, p: Participant, mind: BotMind) -> bool:
    zone = room.zone
    x, z = p.pos[0], p.pos[2]
    if zone.is_outside(x, z):
        mind.rotating = True
    elif zone.distance_to_safety(x, z) <= (-SETTLE_DEPTH if mind.rotating else 0.0):
        mind.rotating = False
    else:
        spare = spare_time(room, mind, x, z)
        inside = zone.outer_radius - math.hypot(x - zone.outer_center[0], z - zone.outer_center[1])
        settling = spare == math.inf or spare < KEEP_ROTATING_S or inside < EDGE_MARGIN
        mind.rotating = spare < 0.0 or (mind.rotating and settling)
    return mind.rotating


def safe_goal(room: MatchRoom, p: Participant, mind: BotMind) -> tuple[float, float]:
    zone = room.zone
    if mind.zone_goal is None or mind.zone_goal_stage != zone.stage or mind.stuck >= 3:
        mind.stuck = 0
        cx, cz = zone.inner_center
        bearing = math.atan2(p.pos[2] - cz, p.pos[0] - cx) + random.uniform(-0.6, 0.6)
        depth = zone.inner_radius * random.uniform(0.35, 0.85)
        mind.zone_goal = room.terrain.nearest_walkable(cx + math.cos(bearing) * depth, cz + math.sin(bearing) * depth, 25.0)
        mind.zone_goal_stage = zone.stage
    return mind.zone_goal


def flee_bombs(room: MatchRoom, p: Participant, mind: BotMind, dt: float, *, keep_facing: bool) -> bool:
    danger = room.danger
    if danger is None or not danger.contains(p.pos[0], p.pos[2], 2.0):
        mind.shelter = None
        return False
    if room.terrain.is_covered(p.pos[0], p.pos[2]):
        mind.shelter = None
        return False
    if mind.shelter is None or mind.stuck >= 2:
        mind.stuck = 0
        mind.shelter = _find_shelter(room, p, danger)
    return not walk_to(room, p, mind, mind.shelter, dt, keep_facing=keep_facing)


def _find_shelter(room: MatchRoom, p: Participant, danger) -> tuple[float, float]:
    x, z = p.pos[0], p.pos[2]
    dx, dz = x - danger.x, z - danger.z
    length = max(0.5, math.hypot(dx, dz))
    exit_gap = danger.radius + 5.0 - length
    for _ in range(24):
        spot = room.terrain.random_land(x, z, min(22.0, max(6.0, exit_gap)), 3)
        if spot and room.terrain.is_covered(*spot) and not room.zone.is_outside(*spot):
            return spot
    reach = danger.radius + 6.0
    return room.terrain.nearest_walkable(danger.x + dx / length * reach, danger.z + dz / length * reach, 20.0)


def follow_leader(room: MatchRoom, p: Participant, mind: BotMind, dt: float) -> bool:
    leader = mind.squad.leader()
    if leader is None or leader is p or leader.physx_state in (2, 3, 4):
        return False
    gap = flat_distance(p.pos, leader.pos)
    limit = FOLLOW_GAP if leader.is_bot else HUMAN_GAP
    if gap > 220.0 or room.zone.is_outside(leader.pos[0], leader.pos[2]):
        return False
    if gap <= limit and not mind.following:
        return False
    mind.following = gap > 6.0
    walk_to(room, p, mind, formation_spot(room, p, leader), dt, dash=gap > 9.0)
    return True


def roam(room: MatchRoom, p: Participant, mind: BotMind, dt: float) -> None:
    now = room.elapsed
    if mind.roam_goal is None or now >= mind.roam_until or mind.stuck >= 2:
        mind.stuck = 0
        mind.roam_goal = _pick_roam_goal(room, p)
        mind.roam_until = now + 45.0
    if walk_to(room, p, mind, mind.roam_goal, dt, dash=True):
        mind.roam_until = min(mind.roam_until, now + random.uniform(2.0, 6.0))
        look = p.rot[1] + math.sin(now * 0.7 + p.rep_id) * 40.0 * dt
        p.rot = [0.0, look % 360.0, 0.0]
        p.aim_xz = p.rot[1]


def _pick_roam_goal(room: MatchRoom, p: Participant) -> tuple[float, float]:
    zone = room.zone
    options = []
    houses = room.spec["landing_points"]
    for point in random.sample(houses, min(60, len(houses))):
        gap = math.hypot(point[0] - p.pos[0], point[2] - p.pos[2])
        if zone.distance_to_safety(point[0], point[2]) < 0.0 and gap > 18.0:
            options.append((abs(gap - 90.0) * random.uniform(0.6, 1.4), point[0], point[2]))
    if options:
        _score, x, z = min(options)
        return room.terrain.nearest_walkable(x, z, 6.0)
    reach = max(4.0, zone.inner_radius * 0.9)
    return room.terrain.random_land(*zone.inner_center, reach) or room.terrain.nearest_walkable(*zone.inner_center, 30.0)
