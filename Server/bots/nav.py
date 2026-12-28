from __future__ import annotations

import math
from typing import TYPE_CHECKING

from .common import DASH_SPEED, POSE_DASHING, POSE_STANDING, RUN_SPEED, heading, turn_body

if TYPE_CHECKING:
    from battle import MatchRoom, Participant
    from .mind import BotMind

ARRIVE = 0.45
PATHS_PER_TICK = 8
PATH_NODES = 2200
WALL_DETOUR = 2.1
WALK_TURN_RATE = 540.0


def follow_path(
    terrain,
    x: float,
    z: float,
    path: list[tuple[float, float]],
    step: float,
) -> tuple[float, float, float | None]:
    yaw = None
    while path and step > 1e-4:
        gx, gz = path[0]
        gap = math.hypot(gx - x, gz - z)
        if gap < 0.05:
            path.pop(0)
            continue
        move = min(gap, step)
        nx = x + (gx - x) / gap * move
        nz = z + (gz - z) / gap * move
        if not terrain.is_walkable(nx, nz) and terrain.is_walkable(x, z):
            nx, nz = terrain.nearest_walkable(nx, nz, 1.0)
            if math.hypot(gx - nx, gz - nz) >= gap - 0.02 or math.hypot(nx - x, nz - z) > move + 0.5:
                path.clear()
                break
        yaw = heading(x, z, gx, gz)
        step -= max(move, math.hypot(nx - x, nz - z))
        x, z = nx, nz
    return x, z, yaw


def place(room: MatchRoom, p: Participant, x: float, z: float, dt: float) -> None:
    old_x, old_z = p.pos[0], p.pos[2]
    p.pos = [x, room.terrain.ground(x, z), z]
    if dt > 0.0:
        p.vel = [(x - old_x) / dt, 0.0, (z - old_z) / dt]
    p.moving_distance += math.hypot(x - old_x, z - old_z)


def plan_path(room: MatchRoom, mind: BotMind, x: float, z: float, goal: tuple[float, float]) -> list[tuple[float, float]]:
    terrain = room.terrain
    path = terrain.find_path(x, z, *goal, PATH_NODES * min(3, 1 + mind.stuck))
    if path and math.dist(path[-1], (x, z)) > 1.0:
        return path
    mind.stuck += 1
    for reach in (30.0, 18.0, 9.0):
        spot = terrain.random_land(x, z, reach)
        detour = terrain.find_path(x, z, *spot, 900) if spot else []
        if detour and math.dist(detour[-1], (x, z)) > 2.0:
            return detour
    return []


def _ahead(x: float, z: float, yaw: float, reach: float) -> tuple[float, float]:
    a = math.radians(yaw)
    return x + math.sin(a) * reach, z + math.cos(a) * reach


def _go_around(room: MatchRoom, mind: BotMind, wall_id: int, x: float, z: float, goal: tuple[float, float]) -> None:
    wall = room.icewalls[wall_id]
    nx, nz = wall["normal"]
    wx, wz = wall["pos"][0], wall["pos"][2]
    side = 1.0 if (x - wx) * nx + (z - wz) * nz > 0.0 else -1.0
    ends = []
    for sign in (1.0, -1.0):
        ex, ez = wx + nz * sign * WALL_DETOUR, wz - nx * sign * WALL_DETOUR
        near = (ex + nx * side * 0.9, ez + nz * side * 0.9)
        far = (ex - nx * side * 0.9, ez - nz * side * 0.9)
        if room.terrain.line_walkable(x, z, *near) and room.terrain.line_walkable(*near, *far):
            ends.append((math.dist((x, z), near) + math.dist(far, goal), near, far))
    if ends:
        _cost, near, far = min(ends)
        mind.path[:] = [near, far]
        mind.repath_at = room.elapsed + 0.8
    else:
        mind.path.clear()
        mind.stuck += 1
        mind.repath_at = room.elapsed + 0.5


def walk_to(
    room: MatchRoom,
    p: Participant,
    mind: BotMind,
    goal: tuple[float, float],
    dt: float,
    *,
    dash: bool = True,
    keep_facing: bool = False,
) -> bool:
    x, z = p.pos[0], p.pos[2]
    if math.hypot(goal[0] - x, goal[1] - z) <= ARRIVE:
        mind.path.clear()
        return True
    now = room.elapsed
    moved_goal = mind.path_goal is None or math.hypot(goal[0] - mind.path_goal[0], goal[1] - mind.path_goal[1]) > 2.0
    if (moved_goal or not mind.path) and now >= mind.repath_at:
        if room.terrain.line_walkable(x, z, *goal):
            mind.path = [goal]
        elif mind.brain.take_path_slot():
            mind.path = plan_path(room, mind, x, z, goal)
            mind.repath_at = now + 0.2
        elif not mind.path:
            return False
        mind.path_goal = goal
    speed = DASH_SPEED if dash else RUN_SPEED
    nx, nz, yaw = follow_path(room.terrain, x, z, mind.path, speed * dt)
    if yaw is None:
        return False
    wall = room.icewall_between(x, z, *_ahead(x, z, yaw, speed * dt + 0.5)) if room.icewalls else 0
    if wall:
        _go_around(room, mind, wall, x, z, goal)
        return False
    place(room, p, nx, nz, dt)
    p.physx_pose = POSE_DASHING if dash else POSE_STANDING
    if not keep_facing:
        turn_body(p, yaw, WALK_TURN_RATE * dt)
    mind.note_progress(now, nx, nz)
    return False


def sidestep(room: MatchRoom, p: Participant, dx: float, dz: float, speed: float, dt: float) -> bool:
    length = math.hypot(dx, dz)
    if length < 1e-3:
        return False
    nx = p.pos[0] + dx / length * speed * dt
    nz = p.pos[2] + dz / length * speed * dt
    if not room.terrain.is_walkable(nx, nz):
        return False
    if room.icewalls and room.icewall_between(p.pos[0], p.pos[2], nx + dx / length * 0.4, nz + dz / length * 0.4):
        return False
    place(room, p, nx, nz, dt)
    p.physx_pose = POSE_STANDING
    return True
