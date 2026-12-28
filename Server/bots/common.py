from __future__ import annotations

import math

SLOT_WEAPON_P1 = 0
SLOT_WEAPON_P2 = 1
SLOT_WEAPON_S1 = 2
SLOT_EXPLOSIVE = 3
SLOT_WEAPON_M1 = 4
SLOT_HELMET = 5
SLOT_BAG = 6
SLOT_VEST = 7
SLOT_CAMOUFLAGE = 11

PHYSX_WALKING = 0
PHYSX_FALLING = 1
PHYSX_PARACHUTING = 2
PHYSX_ONBOARD = 3
PHYSX_SKYDIVING = 4
PHYSX_SWIMMING = 6
AIRBORNE = (PHYSX_ONBOARD, PHYSX_SKYDIVING, PHYSX_PARACHUTING)

POSE_STANDING = 0
POSE_CROUCHING = 1
POSE_DASHING = 2
POSE_CREEPING = 3
POSE_SKYDIVING = 5
POSE_KNOCKDOWN = 8
POSE_HIGHFALLING = 10

RUN_SPEED = 3.25
DASH_SPEED = 4.55
CRAWL_SPEED = 0.8
EYE = 1.5
CHEST = 1.1

MEDKIT = 102
GRENADE = 601
GLOO = 1201
ATTACHMENTS = range(500, 550)

BOT_NAMES = [
    "ShadowFox", "IronWolf", "ViperStrike", "BlazeHawk", "FrostBite",
    "GhostRider", "StormBreaker", "NightOwl", "CrimsonFang", "ThunderBolt",
    "CyberKnight", "LoneRanger", "ApexPredator", "SilverBullet", "DarkPhoenix",
    "CobaltVortex", "SilentBlade", "TitanFury", "NeonReaper", "ArcticSniper",
    "VenomClaw", "AlphaOmega", "RogueAgent", "SolarFlare", "PhantomAce",
    "SteelValkyrie", "ObsidianWolf", "InfernoRex", "TurboFalcon", "OmegaZero",
    "NovaHunter", "PulseRunner", "KobraKai", "DeltaForce", "HawkEye",
    "RavenClaw", "FrostNova", "BlitzKrieg", "WraithKing", "VoltEdge",
    "DuskWalker", "EmberStrike", "GlacierByte", "SandStorm", "RapidFire",
    "VortexZero", "MagmaCore", "IroncladX", "GhostRecon", "Hyperion",
]


def make_player_id(team_id: int, short_id: int) -> int:
    return ((team_id & 0xFF) << 24) | (short_id & 0xFF)


def player_team_id(player_id: int) -> int:
    return (player_id >> 24) & 0xFF


def player_short_id(player_id: int) -> int:
    return player_id & 0xFF


def team_size_for_group_mode(group_mode: int) -> int:
    return max(1, min(4, group_mode + 1))


def flat_distance(a, b) -> float:
    return math.hypot(a[0] - b[0], a[2] - b[2])


def heading(from_x: float, from_z: float, to_x: float, to_z: float) -> float:
    return math.degrees(math.atan2(to_x - from_x, to_z - from_z)) % 360.0


def turn_body(p, wanted: float, limit: float) -> float:
    gap = (wanted - p.rot[1] + 180.0) % 360.0 - 180.0
    yaw = (p.rot[1] + max(-limit, min(limit, gap))) % 360.0
    p.rot = [0.0, yaw, 0.0]
    p.aim_xz = yaw
    return turn_gap(yaw, wanted)


def turn_gap(a: float, b: float) -> float:
    return abs((b - a + 180.0) % 360.0 - 180.0)
