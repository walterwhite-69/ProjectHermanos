from __future__ import annotations

from typing import TYPE_CHECKING

from .airborne import step_airborne
from .combat import (
    begin_heal,
    begin_reload,
    cancel_heal,
    cease_fire,
    fight,
    fire_while_moving,
    step_heal,
    step_reload,
)
from .common import AIRBORNE, POSE_CROUCHING, POSE_DASHING, POSE_STANDING, flat_distance
from .driving import step_driving
from .looting import SCAN_RADIUS, is_equipped_for_war, release_claim, step_looting
from .mind import BotMind, Contact, brain_of
from .nav import walk_to
from .perception import is_zombie, look_around, pick_target
from .rotation import flee_bombs, follow_leader, pressed_by_zone, roam, safe_goal
from .squad import step_knocked, step_rescue, step_social
from .weapons import guns, rounds_left

if TYPE_CHECKING:
    from battle import MatchRoom, Participant

HEARD_ENGAGE_RANGE = 45.0
UNARMED_BRAWL_RANGE = 7.0
BRAWL_COMMIT_S = 1.5
FIGHT_COMMIT_S = 2.5
CATCH_UP_GAP = 12.0
MAX_DT = 0.25


def step_battle_bots(room: MatchRoom, dt: float) -> None:
    brain = brain_of(room)
    brain.begin_tick()
    dt = min(MAX_DT, max(0.01, dt))
    for p in brain.turn_order():
        if not p.alive:
            continue
        _step_bot(room, p, p.mind, dt)
        if room.ended:
            return


def _step_bot(room: MatchRoom, p: Participant, mind: BotMind, dt: float) -> None:
    vehicle = room.vehicles.get(p.vehicle_id)
    if vehicle is not None:
        step_driving(room, p, mind, vehicle, dt)
        return
    if p.physx_state in AIRBORNE:
        step_airborne(room, p, dt)
        return
    if p.knocked:
        cease_fire(room, p, mind)
        cancel_heal(room, p, mind)
        release_claim(room, p, mind)
        step_knocked(room, p, mind, dt)
        return
    p.vel = [0.0, 0.0, 0.0]
    if p.physx_pose not in (POSE_STANDING, POSE_CROUCHING):
        p.physx_pose = POSE_STANDING
    look_around(room, p, mind)
    contact = pick_target(room, p, mind)
    _act(room, p, mind, contact, dt)
    if p.physx_pose == POSE_DASHING and not any(p.vel):
        p.physx_pose = POSE_STANDING


def _act(room: MatchRoom, p: Participant, mind: BotMind, contact: Contact | None, dt: float) -> None:
    engaging = contact is not None and _wants_fight(room, p, mind, contact)
    if engaging or not _is_socialising(room, mind):
        p.physx_pose = POSE_STANDING
    aiming = contact is not None and contact.visible
    if flee_bombs(room, p, mind, dt, keep_facing=aiming):
        mind.tactic = ""
        cancel_heal(room, p, mind)
        fire_while_moving(room, p, mind, contact, dt)
        return
    if pressed_by_zone(room, p, mind) and not _duel_in_range(p, contact):
        mind.tactic = ""
        cancel_heal(room, p, mind)
        walk_to(room, p, mind, safe_goal(room, p, mind), dt, keep_facing=aiming)
        fire_while_moving(room, p, mind, contact if aiming else None, dt)
        return
    if step_rescue(room, p, mind, dt):
        mind.tactic = ""
        cancel_heal(room, p, mind)
        return
    if engaging:
        release_claim(room, p, mind)
        fight(room, p, mind, contact, dt)
        return
    cease_fire(room, p, mind)
    _live_peacefully(room, p, mind, dt)


def _is_socialising(room: MatchRoom, mind: BotMind) -> bool:
    return room.elapsed < max(mind.crouch_until, mind.emote_until)


def _duel_in_range(p: Participant, contact: Contact | None) -> bool:
    return contact is not None and contact.visible and not is_zombie(contact.entity) and flat_distance(p.pos, contact.pos) < 22.0


def _wants_fight(room: MatchRoom, p: Participant, mind: BotMind, contact: Contact) -> bool:
    gap = flat_distance(p.pos, contact.pos)
    armed = any(rounds_left(room, p, did, uid) > 0 for _slot, did, uid in guns(p))
    if not armed:
        if contact.visible and gap < UNARMED_BRAWL_RANGE:
            mind.engaged_until = room.elapsed + BRAWL_COMMIT_S
        return room.elapsed < mind.engaged_until and gap < UNARMED_BRAWL_RANGE * 2.0
    if contact.visible:
        wanted = gap < mind.skill.view_range
    else:
        wanted = gap < HEARD_ENGAGE_RANGE and (contact.seen_directly or mind.style.push > 0.3)
    if wanted:
        mind.engaged_until = room.elapsed + FIGHT_COMMIT_S
    return room.elapsed < mind.engaged_until or room.elapsed - mind.last_hurt < 4.0


def _live_peacefully(room: MatchRoom, p: Participant, mind: BotMind, dt: float) -> None:
    now = room.elapsed
    if step_heal(room, p, mind) or step_reload(room, p, mind):
        return
    if p.hp < p.max_hp * 0.7 and now - mind.last_hurt > 2.0 and begin_heal(room, p, mind):
        return
    if _top_up_magazine(room, p, mind):
        return
    if step_social(room, p, mind):
        return
    ready = is_equipped_for_war(room, p)
    leader = mind.squad.leader()
    if leader is None or leader is p:
        mind.trailing = False
    else:
        gap = flat_distance(p.pos, leader.pos)
        mind.trailing = gap > (CATCH_UP_GAP if mind.trailing else 28.0 if ready else 60.0)
    if mind.trailing:
        release_claim(room, p, mind)
    elif step_looting(room, p, mind, dt, 14.0 if ready else SCAN_RADIUS):
        return
    if follow_leader(room, p, mind, dt):
        return
    if room.zone.distance_to_safety(p.pos[0], p.pos[2]) > 0.0 and ready:
        walk_to(room, p, mind, safe_goal(room, p, mind), dt)
        return
    if leader is None or leader is p or mind.trailing:
        roam(room, p, mind, dt)


def _top_up_magazine(room: MatchRoom, p: Participant, mind: BotMind) -> bool:
    for _slot, did, uid in guns(p):
        if p.inventory[uid][2] < room.cfg.weapon_stats[did].clip * 0.7 and begin_reload(room, p, mind, did, uid):
            return True
    return False
