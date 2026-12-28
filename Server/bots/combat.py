from __future__ import annotations

import math
import random
from typing import TYPE_CHECKING

from .common import (
    GLOO,
    GRENADE,
    MEDKIT,
    RUN_SPEED,
    flat_distance,
    heading,
    turn_body,
)
from .cover import find_cover, find_peek, hidden_from
from .mind import BotMind, Contact
from .nav import sidestep, walk_to
from .perception import hear_shot, is_zombie
from .weapons import CLASS_OF, FALLOFF, REACH, RELOAD_S, SHOTGUN_BLAST, best_gun, is_gun

if TYPE_CHECKING:
    from battle import MatchRoom, Participant

HEAL_TIME = 4.0
HEAL_AMOUNT = 75
HIT_HEAD, HIT_BODY, HIT_LIMB = 1, 2, 3
HEAD_SCALE = 2.6
LIMB_SCALE = 0.75
HUMAN_MERCY = 0.72
DRIVE_BY_PENALTY = 0.55


def stop_firing(room: MatchRoom, p: Participant) -> None:
    if p.firing:
        p.firing = False
        room.broadcast_bot_fire(p, False)


def cease_fire(room: MatchRoom, p: Participant, mind: BotMind) -> None:
    mind.burst_left = 0
    mind.tactic = ""
    stop_firing(room, p)


def face_towards(p: Participant, mind: BotMind, x: float, z: float, dt: float) -> float:
    return turn_body(p, heading(p.pos[0], p.pos[2], x, z), mind.skill.turn_rate * dt)


def begin_reload(room: MatchRoom, p: Participant, mind: BotMind, did: int, uid: int) -> bool:
    stats = room.cfg.weapon_stats[did]
    if p.inventory[uid][2] >= stats.clip or p.count_item(stats.ammo_id) <= 0:
        return False
    stop_firing(room, p)
    room.hold_item(p, uid)
    mind.reload_until = room.elapsed + RELOAD_S[CLASS_OF[did]]
    room.bot_start_reload(p)
    return True


def step_reload(room: MatchRoom, p: Participant, mind: BotMind) -> bool:
    if not mind.reload_until:
        return False
    if room.elapsed < mind.reload_until:
        return True
    mind.reload_until = 0.0
    entry = p.inventory.get(p.item_on_hand)
    if entry is None or not is_gun(entry[0]):
        return False
    stats = room.cfg.weapon_stats[entry[0]]
    clip = entry[2] + p.take_item(stats.ammo_id, stats.clip - entry[2])
    room.bot_finish_reload(p, p.item_on_hand, clip)
    return False


def begin_heal(room: MatchRoom, p: Participant, mind: BotMind) -> bool:
    if p.count_item(MEDKIT) <= 0 or p.hp >= p.max_hp:
        return False
    stop_firing(room, p)
    mind.reload_until = 0.0
    mind.heal_until = room.elapsed + HEAL_TIME
    room.broadcast_item_use(p, MEDKIT, True)
    return True


def cancel_heal(room: MatchRoom, p: Participant, mind: BotMind) -> None:
    if mind.heal_until:
        mind.heal_until = 0.0
        room.broadcast_item_use(p, MEDKIT, False)


def step_heal(room: MatchRoom, p: Participant, mind: BotMind) -> bool:
    if not mind.heal_until:
        return False
    if room.elapsed - mind.last_hurt < 0.3 and any(flat_distance(p.pos, c.pos) < 25.0 for c in mind.visible_threats()):
        cancel_heal(room, p, mind)
        return False
    if room.elapsed < mind.heal_until:
        return True
    cancel_heal(room, p, mind)
    if p.take_item(MEDKIT):
        room.heal(p, HEAL_AMOUNT)
    return False


def raise_wall(room: MatchRoom, p: Participant, mind: BotMind, threat: tuple[float, float, float]) -> bool:
    now = room.elapsed
    if now < mind.gloo_ready_at or p.count_item(GLOO) <= 0:
        return False
    if room.icewall_between(p.pos[0], p.pos[2], threat[0], threat[2]):
        return False
    if not room.place_bot_icewall(p, (threat[0], threat[2])):
        mind.gloo_ready_at = now + 1.0
        return False
    stop_firing(room, p)
    mind.gloo_ready_at = now + random.uniform(4.0, 7.0)
    mind.cover = (p.pos[0], p.pos[2])
    mind.peek = find_peek(room, p.pos[0], p.pos[2], threat)
    mind.peeking = False
    return True


def fight(room: MatchRoom, p: Participant, mind: BotMind, contact: Contact, dt: float) -> None:
    now = room.elapsed
    gap = flat_distance(p.pos, contact.pos)
    gun = best_gun(room, p, mind, gap)
    if gun is None:
        _fight_unarmed(room, p, mind, contact, gap, dt)
        return
    if now >= mind.tactic_until or not mind.tactic:
        _choose_tactic(room, p, mind, contact, gap)
    if step_heal(room, p, mind):
        face_towards(p, mind, contact.pos[0], contact.pos[2], dt)
        return
    _move(room, p, mind, contact, gap, REACH[CLASS_OF[gun[0]]], dt)
    if mind.heal_until:
        return
    aim_gap = face_towards(p, mind, contact.pos[0], contact.pos[2], dt) if contact.visible or not mind.path or mind.tactic == "peek" else 180.0
    if _maybe_throw(room, p, mind, contact, gap):
        return
    if step_reload(room, p, mind):
        return
    did, uid = gun
    room.hold_item(p, uid)
    if p.inventory[uid][2] <= 0:
        begin_reload(room, p, mind, did, uid)
        return
    if contact.visible and aim_gap < 14.0 and gap <= REACH[CLASS_OF[did]]:
        fire_at(room, p, mind, contact, did, uid, gap)
    else:
        mind.burst_left = 0
        stop_firing(room, p)
        if not contact.visible and p.inventory[uid][2] < room.cfg.weapon_stats[did].clip * 0.4:
            begin_reload(room, p, mind, did, uid)


def fire_while_moving(room: MatchRoom, p: Participant, mind: BotMind, contact: Contact | None, dt: float) -> None:
    if contact is None or step_reload(room, p, mind):
        stop_firing(room, p)
        return
    gap = flat_distance(p.pos, contact.pos)
    gun = best_gun(room, p, mind, gap)
    if gun is None or not contact.visible or gap > REACH[CLASS_OF[gun[0]]]:
        stop_firing(room, p)
        return
    did, uid = gun
    room.hold_item(p, uid)
    if p.inventory[uid][2] <= 0:
        begin_reload(room, p, mind, did, uid)
    elif face_towards(p, mind, contact.pos[0], contact.pos[2], dt) < 14.0:
        fire_at(room, p, mind, contact, did, uid, gap)


def _choose_tactic(room: MatchRoom, p: Participant, mind: BotMind, contact: Contact, gap: float) -> None:
    now = room.elapsed
    skill, style = mind.skill, mind.style
    under_fire = now - mind.last_hurt < 1.8
    hurt = p.hp < p.max_hp * style.heal_ratio
    enemy = contact.entity
    mind.cover = mind.peek = None
    mind.peeking = False
    mind.path.clear()

    def adopt(name: str, low: float, high: float) -> None:
        mind.tactic = name
        mind.tactic_until = now + random.uniform(low, high)
        mind.phase_until = 0.0

    if is_zombie(enemy):
        adopt("kite", 1.0, 2.0)
        return
    if hurt and (under_fire or contact.visible):
        if random.random() < skill.gloo and raise_wall(room, p, mind, contact.pos):
            adopt("recover", 6.0, 8.0)
            return
        spot = find_cover(room, p, contact.pos, 17.0)
        if spot is not None:
            mind.cover, mind.peek = spot
            adopt("recover", 6.0, 9.0)
            return
    if hurt and not contact.visible and p.count_item(MEDKIT):
        mind.cover = (p.pos[0], p.pos[2])
        adopt("recover", 5.0, 6.0)
        return
    weak = enemy.knocked or enemy.hp < enemy.max_hp * 0.35
    if contact.visible and weak and not hurt and gap > style.engage_min and random.random() < style.push + 0.2:
        adopt("push", 2.0, 3.5)
        return
    if under_fire and gap > 13.0 and random.random() < skill.gloo * 0.45 and raise_wall(room, p, mind, contact.pos):
        adopt("peek", 6.0, 10.0)
        return
    if not contact.visible:
        if random.random() < style.push or gap > style.engage_max:
            adopt("push", 2.5, 4.5)
        else:
            adopt("hold", 1.5, 3.0)
        return
    if gap > style.engage_max:
        adopt("push", 1.5, 3.0)
        return
    if gap > 8.0 and random.random() < skill.cover:
        spot = find_cover(room, p, contact.pos, 12.0)
        if spot is not None and spot[1] is not None:
            mind.cover, mind.peek = spot
            adopt("peek", 6.0, 11.0)
            return
    adopt("strafe", 1.2, 2.6)


def _move(room: MatchRoom, p: Participant, mind: BotMind, contact: Contact, gap: float, reach: float, dt: float) -> None:
    threat = contact.pos
    if mind.tactic == "recover":
        _recover(room, p, mind, threat, dt)
    elif mind.tactic == "peek":
        _peek_and_hide(room, p, mind, dt)
    elif mind.tactic == "push":
        if gap > max(mind.style.engage_min, 3.0) or not contact.visible:
            walk_to(room, p, mind, (threat[0], threat[2]), dt, dash=not contact.visible, keep_facing=contact.visible)
            if not contact.visible and gap < 3.0:
                mind.contacts.pop(mind.last_target, None)
        else:
            _strafe(room, p, mind, threat, gap, reach, dt)
    elif mind.tactic == "kite":
        if gap < 7.0:
            away = (p.pos[0] - threat[0], p.pos[2] - threat[2])
            sidestep(room, p, away[0] + away[1] * 0.5 * mind.strafe_dir, away[1] - away[0] * 0.5 * mind.strafe_dir, RUN_SPEED, dt)
    elif mind.tactic != "hold" or room.elapsed - mind.last_hurt < 1.0:
        _strafe(room, p, mind, threat, gap, reach, dt)


def _recover(room: MatchRoom, p: Participant, mind: BotMind, threat, dt: float) -> None:
    if mind.cover is None or not walk_to(room, p, mind, mind.cover, dt):
        return
    if not hidden_from(room, p.pos[0], p.pos[2], threat):
        mind.tactic_until = min(mind.tactic_until, room.elapsed + 0.3)
        return
    if p.hp < p.max_hp * 0.8 and begin_heal(room, p, mind):
        mind.tactic_until = max(mind.tactic_until, mind.heal_until + 0.2)
    else:
        mind.tactic_until = min(mind.tactic_until, room.elapsed + 0.5)


def _peek_and_hide(room: MatchRoom, p: Participant, mind: BotMind, dt: float) -> None:
    now = room.elapsed
    if mind.cover is None or mind.peek is None:
        mind.tactic_until = now
        return
    if now >= mind.phase_until:
        mind.peeking = not mind.peeking
        mind.phase_until = now + (random.uniform(1.6, 3.2) if mind.peeking else random.uniform(0.7, 1.5))
    if mind.peeking and (now - mind.last_hurt < 0.35 or mind.reload_until):
        mind.peeking = False
        mind.phase_until = now + random.uniform(0.9, 1.7)
    walk_to(room, p, mind, mind.peek if mind.peeking else mind.cover, dt, dash=False, keep_facing=True)


def _strafe(room: MatchRoom, p: Participant, mind: BotMind, threat, gap: float, reach: float, dt: float) -> None:
    now = room.elapsed
    if now >= mind.strafe_until:
        mind.strafe_until = now + random.uniform(0.7, 1.7)
        mind.strafe_dir = -mind.strafe_dir if random.random() < 0.75 else mind.strafe_dir
    dx, dz = threat[0] - p.pos[0], threat[2] - p.pos[2]
    length = max(0.1, gap)
    ux, uz = dx / length, dz / length
    close_in = 0.0
    if gap > min(mind.style.engage_max, reach * 0.75):
        close_in = 0.9
    elif gap < mind.style.engage_min:
        close_in = -0.7
    for sign in (mind.strafe_dir, -mind.strafe_dir):
        if sidestep(room, p, -uz * sign + ux * close_in, ux * sign + uz * close_in, RUN_SPEED, dt):
            mind.strafe_dir = sign
            return


def fire_at(room: MatchRoom, p: Participant, mind: BotMind, contact: Contact, did: int, uid: int, gap: float) -> None:
    now = room.elapsed
    if now < mind.next_shot:
        return
    stats = room.cfg.weapon_stats[did]
    if mind.burst_left <= 0:
        kind = CLASS_OF[did]
        low, high = mind.skill.burst
        mind.burst_left = 1 if kind in ("sniper", "shotgun") else random.randint(low, high) + (4 if gap < 12.0 else 0)
        mind.burst_shots = 0
        if not p.firing:
            p.firing = True
            room.broadcast_bot_fire(p, True)
        hear_shot(room, p)
    mind.next_shot = max(mind.next_shot, now - 0.1)
    while mind.next_shot <= now and mind.burst_left > 0:
        clip = p.inventory[uid][2]
        if clip <= 0 or not contact.entity.alive:
            mind.burst_left = 0
            break
        p.inventory[uid] = (did, 1, clip - 1)
        mind.burst_left -= 1
        mind.burst_shots += 1
        mind.next_shot += stats.interval
        _resolve_shot(room, p, mind, contact, did, gap)
        if room.ended or not p.fighting_fit:
            return
    if mind.burst_left <= 0:
        stop_firing(room, p)
        mind.next_shot = now + max(stats.interval, random.uniform(*mind.skill.pause) * (0.45 if gap < 12.0 else 1.0))


def hit_chance(p: Participant, mind: BotMind, contact: Contact, did: int, gap: float, now: float) -> float:
    kind = CLASS_OF[did]
    settle = min(1.0, contact.settled_for(now) / max(0.1, mind.skill.aim_time + mind.skill.reaction))
    chance = mind.skill.accuracy * math.exp(-gap / FALLOFF[kind]) * (0.45 + 0.55 * settle)
    if kind == "shotgun":
        chance *= 1.5
    chance *= max(0.55, 1.0 - 0.045 * mind.burst_shots)
    vel = getattr(contact.entity, "vel", None)
    speed = math.hypot(vel[0], vel[2]) if vel else 1.5
    chance *= 1.0 - 0.3 * min(1.0, speed / 6.0)
    if math.hypot(p.vel[0], p.vel[2]) > 0.5:
        chance *= DRIVE_BY_PENALTY if p.vehicle_id else 0.82
    if not getattr(contact.entity, "is_bot", True):
        chance *= HUMAN_MERCY
    return min(0.92, chance)


def _resolve_shot(room: MatchRoom, p: Participant, mind: BotMind, contact: Contact, did: int, gap: float) -> None:
    entity = contact.entity
    wall = room.icewall_between(p.pos[0], p.pos[2], entity.pos[0], entity.pos[2])
    stats = room.cfg.weapon_stats[did]
    if wall:
        room.damage_icewall(wall, stats.damage)
        return
    if random.random() > hit_chance(p, mind, contact, did, gap, room.elapsed):
        return
    dmg = SHOTGUN_BLAST * max(0.15, 1.0 - gap / 20.0) if CLASS_OF[did] == "shotgun" else stats.damage_at(gap)
    room.bot_hit(p, entity, dmg, did, _roll_body_part(mind))


def _roll_body_part(mind: BotMind) -> tuple[int, float]:
    roll = random.random()
    if roll < mind.skill.headshot:
        return HIT_HEAD, HEAD_SCALE
    return (HIT_LIMB, LIMB_SCALE) if roll > 0.78 else (HIT_BODY, 1.0)


def _maybe_throw(room: MatchRoom, p: Participant, mind: BotMind, contact: Contact, gap: float) -> bool:
    now = room.elapsed
    if now < mind.grenade_ready_at or not 8.5 <= gap <= 16.0 or is_zombie(contact.entity):
        return False
    if contact.visible and now - contact.first_seen < 3.0:
        return False
    mind.grenade_ready_at = now + random.uniform(3.0, 6.0)
    if p.count_item(GRENADE) <= 0 or random.random() > mind.skill.grenade:
        return False
    if any(flat_distance(m.pos, contact.pos) < 9.0 for m in mind.squad.members if m.alive and m is not p):
        return False
    stop_firing(room, p)
    mind.grenade_ready_at = now + random.uniform(12.0, 20.0)
    mind.next_shot = now + 0.9
    return room.throw_bot_projectile(p, GRENADE, contact.pos)


def _fight_unarmed(room: MatchRoom, p: Participant, mind: BotMind, contact: Contact, gap: float, dt: float) -> None:
    now = room.elapsed
    stop_firing(room, p)
    cancel_heal(room, p, mind)
    if gap > 1.8:
        walk_to(room, p, mind, (contact.pos[0], contact.pos[2]), dt)
        return
    face_towards(p, mind, contact.pos[0], contact.pos[2], dt)
    if now >= mind.next_shot and contact.visible:
        mind.next_shot = now + 0.6
        room.bot_swing(p)
        if random.random() < 0.7:
            room.bot_hit(p, contact.entity, 20.0, 1, (HIT_BODY, 1.0))
