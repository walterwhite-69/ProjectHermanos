from __future__ import annotations

import math
import random
from typing import TYPE_CHECKING

import carparts

from .airborne import step_airborne
from .combat import begin_reload, face_towards, fire_at, step_heal, step_reload, begin_heal, stop_firing
from .common import (
    AIRBORNE,
    PHYSX_ONBOARD,
    PHYSX_PARACHUTING,
    PHYSX_SKYDIVING,
    PHYSX_WALKING,
    POSE_STANDING,
    flat_distance,
    heading,
    turn_gap,
)
from .looting import has_time_for
from .nav import follow_path, plan_path
from .perception import look_around, pick_target
from .rotation import pressed_by_zone, safe_goal
from .weapons import best_gun

if TYPE_CHECKING:
    from battle import MatchRoom, Participant, VehicleEntity
    from .mind import BotMind, Contact

CRUISE = 12.0
ACCELERATION = 6.0
TURN_RATE = 150.0
ORBIT = 24.0
SIGHT = 95.0
PART_REACH = 5.0
PART_SEARCH = 140.0
PART_DETOUR = 35.0
MISSILE_STOCK = 6
MISSILE_MIN_RANGE = 12.0
MISSILE_CONE = 60.0
MISSILE_PAUSE_S = (3.0, 7.0)
PARACHUTE_STATES = {PHYSX_WALKING: 0, PHYSX_ONBOARD: 1, PHYSX_SKYDIVING: 2, PHYSX_PARACHUTING: 3}


def step_vehicle_drop(room: MatchRoom, p: Participant, v: VehicleEntity, dt: float) -> None:
    step_airborne(room, p, dt)
    state = PARACHUTE_STATES.get(p.physx_state, 0)
    if v.parachute_state != state:
        room.set_parachute_state(v, state)
    if state == 0:
        x, z = p.pos[0], p.pos[2]
        spot = next((s for s in _ring(x, z) if room.terrain.has_room(*s, 1.6)), (x, z))
        _park(room, p, v, spot[0], spot[1], (0.0, 0.0, 0.0))
        return
    v.pos = list(p.pos)
    v.quat = room.yaw_quat(p.rot[1])
    v.vel = tuple(p.vel)
    v.moved = True


def _ring(x: float, z: float):
    yield x, z
    for radius in (2.0, 4.0, 7.0, 11.0):
        for k in range(8):
            yield x + math.cos(k * math.tau / 8) * radius, z + math.sin(k * math.tau / 8) * radius


def _park(room: MatchRoom, p: Participant, v: VehicleEntity, x: float, z: float, vel: tuple[float, float, float]) -> None:
    v.pos, v.quat = room.vehicle_pose(v.data_id, x, z, p.mind.drive_yaw)
    v.vel = vel
    v.moved = True
    p.pos = [x, room.terrain.ground(x, z), z]
    p.vel = list(vel)
    p.physx_pose = POSE_STANDING


def step_driving(room: MatchRoom, p: Participant, mind: BotMind, v: VehicleEntity, dt: float) -> None:
    if p.physx_state in AIRBORNE:
        mind.drive_yaw = p.rot[1]
        step_vehicle_drop(room, p, v, dt)
        return
    look_around(room, p, mind)
    contact = pick_target(room, p, mind)
    if v.driver() == p.player_id:
        _steer(room, p, mind, v, contact, dt)
    if not contact:
        p.rot = [0.0, mind.drive_yaw, 0.0]
        p.aim_xz = p.rot[1]
    if v.driver() == p.player_id:
        _collect_parts(room, p, mind, v)
        _repair_car(room, p, v)
        _fire_missile(room, p, mind, v, contact)
    if step_heal(room, p, mind):
        return
    if p.hp < p.max_hp * 0.5 and begin_heal(room, p, mind):
        return
    _shoot_from_vehicle(room, p, mind, contact, dt)


def _collect_parts(room: MatchRoom, p: Participant, mind: BotMind, v: VehicleEntity) -> None:
    if room.elapsed < mind.next_loot_scan:
        return
    mind.next_loot_scan = room.elapsed + 0.4
    for it in list(room.pickups.near(v.pos[0], v.pos[2], PART_REACH)):
        room.collect_part(v, p, it)


def _repair_car(room: MatchRoom, p: Participant, v: VehicleEntity) -> None:
    kit = v.kit
    if kit.repair_started_at is not None:
        if room.elapsed - kit.repair_started_at >= carparts.REPAIR_KIT_S:
            room.finish_car_repair(v)
    elif kit.count(carparts.REPAIR_KIT) and v.hp <= v.max_hp - carparts.REPAIR_KIT_HP:
        room.start_car_repair(v, p)


def _fire_missile(room: MatchRoom, p: Participant, mind: BotMind, v: VehicleEntity, contact: Contact | None) -> None:
    if contact is None or not contact.visible or not v.kit.rack or room.elapsed < mind.next_missile_t:
        return
    gap = flat_distance(p.pos, contact.pos)
    bearing = heading(p.pos[0], p.pos[2], contact.pos[0], contact.pos[2])
    if not MISSILE_MIN_RANGE <= gap <= carparts.LOCK_RANGE or turn_gap(mind.drive_yaw, bearing) > MISSILE_CONE:
        return
    mind.next_missile_t = room.elapsed + random.uniform(*MISSILE_PAUSE_S)
    yaw = math.radians(mind.drive_yaw)
    start = (v.pos[0] + math.sin(yaw), v.pos[1] + 1.2, v.pos[2] + math.cos(yaw))
    aim = (contact.pos[0], contact.pos[1] + 0.8, contact.pos[2])
    target_id, target_type = _missile_target(contact.entity)
    room.launch_missile(
        v, p, next(iter(v.kit.rack)), start, carparts.direction(start, aim), mind.drive_speed,
        target_id, target_type, aim,
    )


def _missile_target(entity: object) -> tuple[int, int]:
    if hasattr(entity, "ai_id"):
        return entity.ai_id, carparts.TARGET_ZOMBIE
    if entity.vehicle_id:
        return entity.vehicle_id, carparts.TARGET_VEHICLE
    return entity.player_id, carparts.TARGET_NONE


def _nearest_part(room: MatchRoom, p: Participant, mind: BotMind, radius: float) -> tuple[float, float] | None:
    v = room.vehicles[p.vehicle_id]
    if stocked := v.kit.count(carparts.MISSILE) >= MISSILE_STOCK:
        radius *= 0.5
    options = [
        it for it in room.pickups.near(p.pos[0], p.pos[2], radius)
        if room.wants_part(v, it.data_id) and not (stocked and it.data_id == carparts.MISSILE)
        and has_time_for(room, mind, it)
    ]
    if not options:
        return None
    it = min(options, key=lambda it: flat_distance(p.pos, it.pos))
    return room.terrain.nearest_walkable(it.pos[0], it.pos[2], PART_REACH)


def _choose_goal(room: MatchRoom, p: Participant, mind: BotMind, contact: Contact | None) -> tuple[float, float]:
    zone = room.zone
    if pressed_by_zone(room, p, mind):
        return safe_goal(room, p, mind)
    part = _nearest_part(room, p, mind, PART_DETOUR if contact else PART_SEARCH)
    if part is not None:
        return part
    if contact is not None:
        bearing = math.atan2(p.pos[2] - contact.pos[2], p.pos[0] - contact.pos[0]) + 0.9 * mind.strafe_dir
        x, z = contact.pos[0] + math.cos(bearing) * ORBIT, contact.pos[2] + math.sin(bearing) * ORBIT
        return room.terrain.nearest_walkable(x, z, 12.0)
    points = room.spec["vehicle_points"]
    options = [q for q in random.sample(points, min(50, len(points))) if zone.distance_to_safety(q[0], q[2]) < 0.0]
    if options:
        q = min(options, key=lambda q: abs(flat_distance(q, p.pos) - 120.0))
        return q[0], q[2]
    return room.terrain.nearest_walkable(*zone.inner_center, 30.0)


def _steer(room: MatchRoom, p: Participant, mind: BotMind, v: VehicleEntity, contact: Contact | None, dt: float) -> None:
    now = room.elapsed
    x, z = p.pos[0], p.pos[2]
    if mind.drive_goal is None or now >= mind.drive_until or math.hypot(mind.drive_goal[0] - x, mind.drive_goal[1] - z) < 5.0:
        mind.drive_goal = _choose_goal(room, p, mind, contact)
        mind.drive_until = now + (3.0 if contact else 14.0)
        mind.path.clear()
    if not mind.path:
        if not mind.brain.take_path_slot():
            return
        mind.path = plan_path(room, mind, x, z, mind.drive_goal)
        if not mind.path:
            mind.drive_goal = None
            mind.strafe_dir = -mind.strafe_dir
            mind.drive_speed = 0.0
            _park(room, p, v, x, z, (0.0, 0.0, 0.0))
            return
    mind.drive_speed = min(CRUISE, mind.drive_speed + ACCELERATION * dt)
    nx, nz, yaw = follow_path(room.terrain, x, z, mind.path, mind.drive_speed * dt)
    if yaw is None:
        mind.drive_speed = 0.0
        return
    mind.drive_yaw = _turn(mind.drive_yaw, yaw, TURN_RATE * dt)
    if turn_gap(mind.drive_yaw, yaw) > 60.0:
        mind.drive_speed = min(mind.drive_speed, 4.0)
    p.moving_distance += math.hypot(nx - x, nz - z)
    _park(room, p, v, nx, nz, ((nx - x) / dt, 0.0, (nz - z) / dt))
    mind.note_progress(now, nx, nz)


def _turn(current: float, wanted: float, step: float) -> float:
    gap = turn_gap(current, wanted)
    if gap <= step:
        return wanted
    clockwise = (wanted - current) % 360.0 < 180.0
    return (current + (step if clockwise else -step)) % 360.0


def _shoot_from_vehicle(room: MatchRoom, p: Participant, mind: BotMind, contact: Contact | None, dt: float) -> None:
    if contact is None:
        stop_firing(room, p)
        return
    gap = flat_distance(p.pos, contact.pos)
    aim_gap = face_towards(p, mind, contact.pos[0], contact.pos[2], dt)
    gun = best_gun(room, p, mind, gap)
    if gun is None or step_reload(room, p, mind):
        return
    did, uid = gun
    room.hold_item(p, uid)
    if p.inventory[uid][2] <= 0:
        begin_reload(room, p, mind, did, uid)
    elif contact.visible and aim_gap < 14.0 and gap <= SIGHT:
        fire_at(room, p, mind, contact, did, uid, gap)
    else:
        stop_firing(room, p)
