from __future__ import annotations

from dataclasses import dataclass, field
import math
import random
from typing import TYPE_CHECKING

from .nav import PATHS_PER_TICK
from .profiles import DIFFICULTIES, PERSONALITIES, Difficulty, Personality

if TYPE_CHECKING:
    from battle import MatchRoom, Participant


@dataclass
class Contact:
    entity: object
    pos: tuple[float, float, float]
    first_seen: float
    last_seen: float
    visible: bool = False
    seen_directly: bool = False

    def settled_for(self, now: float) -> float:
        return now - self.first_seen


@dataclass
class Squad:
    team_id: int
    members: list[Participant]
    contacts: dict[int, tuple[object, tuple[float, float, float], float]] = field(default_factory=dict)
    rescuers: dict[int, int] = field(default_factory=dict)
    last_threat: float = -99.0

    def leader(self) -> Participant | None:
        fit = [m for m in self.members if m.alive and not m.knocked]
        return next((m for m in fit if not m.is_bot), fit[0] if fit else None)

    def report(self, entity_id: int, entity: object, pos: tuple[float, float, float], now: float) -> None:
        self.contacts[entity_id] = (entity, pos, now)
        self.last_threat = now


@dataclass
class BotMind:
    brain: Brain
    skill: Difficulty
    style: Personality
    squad: Squad
    contacts: dict[int, Contact] = field(default_factory=dict)
    next_look: float = 0.0
    last_hurt: float = -99.0
    last_attacker: int = 0
    last_target: int = 0
    last_threat: float = -99.0
    path: list[tuple[float, float]] = field(default_factory=list)
    path_goal: tuple[float, float] | None = None
    repath_at: float = 0.0
    progress_pos: tuple[float, float] = (0.0, 0.0)
    progress_at: float = 0.0
    stuck: int = 0
    tactic: str = ""
    tactic_until: float = 0.0
    cover: tuple[float, float] | None = None
    peek: tuple[float, float] | None = None
    peeking: bool = False
    phase_until: float = 0.0
    strafe_dir: int = 1
    strafe_until: float = 0.0
    burst_left: int = 0
    burst_shots: int = 0
    next_shot: float = 0.0
    reload_until: float = 0.0
    heal_until: float = 0.0
    gloo_ready_at: float = 0.0
    grenade_ready_at: float = 0.0
    loot_target: int = 0
    loot_ready_at: float = 0.0
    loot_deadline: float = 0.0
    next_loot_scan: float = 0.0
    next_missile_t: float = 0.0
    skipped_loot: dict[int, float] = field(default_factory=dict)
    roam_goal: tuple[float, float] | None = None
    roam_until: float = 0.0
    zone_goal: tuple[float, float] | None = None
    zone_goal_stage: int = -1
    shelter: tuple[float, float] | None = None
    following: bool = False
    trailing: bool = False
    rotating: bool = False
    engaged_until: float = 0.0
    crouch_until: float = 0.0
    next_social: float = 0.0
    emote_until: float = 0.0
    drive_goal: tuple[float, float] | None = None
    drive_until: float = 0.0
    drive_yaw: float = 0.0
    drive_speed: float = 0.0

    def note_progress(self, now: float, x: float, z: float) -> None:
        if math.hypot(x - self.progress_pos[0], z - self.progress_pos[1]) > 1.0:
            self.progress_pos = (x, z)
            self.progress_at = now
        elif now - self.progress_at > 2.5:
            self.progress_at = now
            self.path.clear()
            self.stuck += 1

    def visible_threats(self) -> list[Contact]:
        return [c for c in self.contacts.values() if c.visible]


class Brain:

    def __init__(self, room: MatchRoom) -> None:
        self.room = room
        self.squads: dict[int, Squad] = {}
        self.claims: dict[int, int] = {}
        self._path_slots = PATHS_PER_TICK
        self._offset = 0
        self.bots = [p for p in room.players.values() if p.is_bot]
        for p in room.players.values():
            squad = self.squads.setdefault(p.team_id, Squad(p.team_id, []))
            squad.members.append(p)
        for p in self.bots:
            p.mind = self._make_mind(p)

    def _make_mind(self, p: Participant) -> BotMind:
        return BotMind(
            brain=self,
            skill=DIFFICULTIES[p.profile.get("bot_difficulty", "normal")],
            style=PERSONALITIES[p.profile.get("bot_personality", "tactical")],
            squad=self.squads[p.team_id],
            next_look=random.uniform(0.0, 0.3),
        )

    def begin_tick(self) -> None:
        self._path_slots = PATHS_PER_TICK

    def turn_order(self) -> list[Participant]:
        self._offset = (self._offset + 1) % max(1, len(self.bots))
        return self.bots[self._offset:] + self.bots[:self._offset]

    def take_path_slot(self) -> bool:
        if self._path_slots <= 0:
            return False
        self._path_slots -= 1
        return True


def brain_of(room: MatchRoom) -> Brain:
    if room.brain is None:
        room.brain = Brain(room)
    return room.brain
