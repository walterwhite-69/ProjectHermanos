
from __future__ import annotations

import base64
from dataclasses import dataclass, field
import json
import logging
import math
from pathlib import Path
import random
import socket
import struct
import threading
import time
from typing import Callable
import zlib

import bot as bot_ai
import carparts
import companions
import drones
import loadouts
from loot import LootGenerator, PickupStore
from mapdata import MAP_FILES, MapData, load_map
import regions
import tally
import weaponbuffs
from zones import BOMB_RADIUS, DangerZone, SafeZone, ZoneSpan


UDP_MSG_KEY = 0x6C

SEND_OPTION_NONE = 0
SEND_OPTION_HELLO = 1
SEND_OPTION_RELIABLE = 2
SEND_OPTION_BYEBYE = 3
SEND_OPTION_VAR = 4
SEND_OPTION_VAR_RELIABLE = 5

UDP_FLAG_ENCRYPTION = 1

UDP_CMD_HELLO = 1
UDP_CMD_ACK = 2
UDP_CMD_PING = 3
UDP_CMD_BYEBYE = 4
UDP_CMD_LONGTIMENOSEE = 5

RUDP_JOIN_MATCH = 100
RUDP_PLAYER_JOIN = 101
RUDP_PLAYER_QUIT = 102
RUDP_MATCH_END = 103
RUDP_START_FIRE = 104
RUDP_STOP_FIRE = 105
RUDP_TAKE_DAMAGE = 106
RUDP_DEAD = 107
RUDP_CHANGE_INVENTORY_ON_HAND = 108
RUDP_OPEN_DOOR = 109
RUDP_BATTLE_START = 110
RUDP_PICKUP_INVENTORY = 111
RUDP_DROP_INVENTORY = 112
RUDP_USE_INVENTORY = 113
RUDP_ADD_PICKUP = 114
RUDP_DEL_PICKUP = 115
RUDP_SYNC_SCENE_INFO = 116
RUDP_SAFE_ZONE_CHANGE = 117
RUDP_BIND_PRI = 118
RUDP_EQUIP = 119
RUDP_UNEQUIP = 120
RUDP_EQUIPMENT_CHANGED = 121
RUDP_EQUIP_ATTACHMENT = 122
RUDP_UNEQUIP_ATTACHMENT = 123
RUDP_ATTACHMENT_CHANGED = 124
RUDP_GETON_VEHICLE = 125
RUDP_GETOFF_VEHICLE = 126
RUDP_VEHICLE_TAKE_DAMAGE = 127
RUDP_VEHICLE_DEAD = 128
RUDP_FORCE_SYNC_VEHICLE_STATE = 129
RUDP_JOIN_MATCH_FINISHED = 130
RUDP_TRYUSE_INVENTORY = 131
RUDP_CANCELUSE_INVENTORY = 132
RUDP_START_RELOAD = 133
RUDP_STOP_RELOAD = 134
RUDP_SYNC_PLAYERS_VISIBILITY = 135
RUDP_READY_FIRE = 137
RUDP_KNOCK_DOWN = 140
RUDP_KNOCK_REVIVE = 141
RUDP_START_RESCURE = 142
RUDP_STOP_RESCURE = 143
RUDP_FORCE_SYNC_PLAYER_STATE = 144
RUDP_INIT_VEHICLE_STATE = 145
RUDP_MAPMARK_CHANGED = 146
RUDP_SWITCH_OBSERVE = 147
RUDP_SPECTATOR_JOIN = 180
RUDP_SPECTATOR_REJOIN_DEADPLAYERINFO = 204
RUDP_SPECTATOR_ITEM_COUNT_SYNC = 215
RUDP_SPECTATOR_JOIN_ITEM_COUNT_SYNC = 216
RUDP_SWITCH_CERTAIN_OBSERVE = 223
RUDP_OBSERVER_LIKE = 415
RUDP_NOTIFY_AI_INFO = 148
RUDP_AIRDROP_START = 149
RUDP_AIRDROP_REENTER = 188
RUDP_LOADOUT_CAMPFIRE_SYNCSTATE = 198
RUDP_LOADOUT_CAMPFIRE_REENTERSYNC = 199
RUDP_LOADOUT_TREASURE_SYNCSTATE = 200
RUDP_LOADOUT_TREASURE_REENTERSYNC = 201
RUDP_DIGOUTTREASURE_REQ = 202
RUDP_LOADOUT_SYNCRUNTIMEVALUE = 214
RUDP_BOMB = 150
RUDP_PROJECTILE_STATE_SYNC = 152
RUDP_PROJECTILE_THROW = 153
RUDP_PROJECTILE_EXPLODE = 154
RUDP_START_GRENADE = 155
RUDP_STOP_GRENADE = 156
RUDP_CUSTOM_ANIMATION = 157
RUDP_SHOW_DAMAGE = 161
RUDP_UAV_REVEAL_PLAYERS = 158
RUDP_UAV_TAKE_DAMAGE = 159
RUDP_UAV_DEAD = 160
RUDP_UPDATE_BUFFBEHAVIOR = 162
RUDP_VEHICLE_EXPLODE = 163
RUDP_SYNC_OTHER_ATTACHMENT_INFO = 167
RUDP_SYNC_REGION_ACTIVITIES = 168
RUDP_SYNC_AI_SKILL = 230
RUDP_SYNC_ACTIVE_SKILL_STATE = 237
UDP_UAV_STATE_SYNC = 1005
RUDP_SWITCH_ATTACHMENT = 165
RUDP_SYNC_INVENTORY_INFO = 166
RUDP_VEHICLE_CHANGE_SHAPE = 169
RUDP_VEHICLE_INIT_INVENTORY = 170
RUDP_VEHICLE_SYNC_INVENTORY = 171
RUDP_VEHICLE_PICKUP_INVENTORY = 172
RUDP_VEHICLE_DROP_INVENTORY = 173
RUDP_VEHICLE_EQUIPMENT_CHANGED = 174
RUDP_VEHICLE_USE_INVENTORY = 175
RUDP_VEHICLE_TRYUSE_INVENTORY = 176
RUDP_VEHICLE_CANCELUSE_INVENTORY = 177
RUDP_VEHICLE_PICKUP_SOUND = 197
RUDP_MISSILE_FIRE = 207
RUDP_MISSILE_STATE_SYNC = 208
RUDP_MISSILE_EXPLODE = 209
RUDP_VEHICLE_CHANGE_SEAT = 179
RUDP_VEHICLE_ASK_CHANGE_SEAT = 181
RUDP_VEHICLE_CONFIRM_CHANGE_SEAT = 182
RUDP_PLAYER_QUIT_REQ = 183
RUDP_PLAYER_QUIT_RES = 184
RUDP_START_CLIMB = 185
RUDP_VEHICLE_CHANGE_PARACHUTE_STATE = 186
RUDP_TEAM_INFO = 187
RUDP_GETON_STROP = 190
RUDP_GETOFF_STROP = 191
RUDP_PLAYER_DO_ACTION = 193
RUDP_OILDRUMS_TAKE_DAMAGE = 194
RUDP_OILDRUMS_BROKEN = 196
RUDP_WEAPON_AMMO_IN_CLIP_SYNC = 205
RUDP_PICKUP_INVENTORY_CHECK_TIME = 206
RUDP_ADD_ICEWALL = 210
RUDP_ICEWALL_TAKE_DAMAGE = 211
RUDP_REMOVE_ICEWALL = 213
RUDP_ADD_PICKUPLIST = 217
RUDP_UPDATE_PICKUPLIST = 218
RUDP_ADD_CONTAINER = 219
RUDP_DEL_CONTAINER = 220
RUDP_PLAYER_RANK = 224
RUDP_LANDMINE_ADD = 225
RUDP_LANDMINE_DEL = 226
RUDP_LANDMINE_TAKE_DAMAGE = 228
RUDP_PET_CREATE_BATCH = 232
RUDP_PET_DELETE = 233
RUDP_PET_ACTION = 234
RUDP_USE_ACTIVE_SKILL = 235
RUDP_STOP_ACTIVE_SKILL = 236
RUDP_AI_CREATE_BATCH = 417
RUDP_AI_CULLING_BATCH = 418
RUDP_AI_DEAD = 419
RUDP_EMOTION_ANIMATION = 420
RUDP_TAKE_HEALING = 421
RUDP_PLAYER_INROOM = 427
RUDP_VAR_SYNC_PRI_DATA = 500
RUDP_VAR_SYNC_GRI_DATA = 501
UDP_SYNC_SERVER_TIME = 1000
UDP_PLAYER_STATE_SYNC = 1001
UDP_VEHICLE_STATE_SYNC = 1002
UDP_AIRDROP_STATE_SYNC = 1003
UDP_SYNC_AI_MOVE = 1004
UDP_PASSENGER_STATE_SYNC = 1006
UDP_AI_STATE_SYNC = 1009
UDP_PLAYER_HURT = 1010
UDP_PET_STATE_SYNC = 1011
UDP_PLAYER_STATE_SYNC_V2 = 1012
UDP_PLAYER_HEAL = 1013

REP_INT8 = 0
REP_UINT8 = 1
REP_INT16 = 2
REP_UINT16 = 3
REP_INT32 = 4
REP_UINT32 = 5
REP_BOOL = 6
REP_FLOAT32 = 7
REP_UINT64 = 8
REP_INT64 = 9

TAG_PLAYER = 1
TAG_DOOR = 2
TAG_VEHICLE = 3
TAG_PVESAFEDOOR = 4
TAG_OILDRUM = 5
TAG_REDENVELOPE = 6
TAG_SMOKEDRUM = 7

PRI_CUR_HP = 0
PRI_MAX_HP = 1
PRI_VEST_DURABILITY = 2
PRI_HELMET_DURABILITY = 3
PRI_ITEM_ON_HAND = 4
PRI_IS_RESCUING = 5
PRI_CUR_EP = 6
PRI_MAX_EP = 7
PRI_STATUS = 8
PRI_SIGHTING_ID = 9
PRI_KILL_COUNT = 10
PRI_OB_COUNT = 11
PRI_BUFF = 12
PRI_CAMOUFLAGE_HP = 13
PRI_LIKED_COUNT = 14
PRI_CAMOUFLAGE_EP = 15
PRI_INROOM = 16

VPRI_CUR_HP = 0
VPRI_MAX_HP = 1
VPRI_IS_STABLE = 2
VPRI_SHAPE = 3
VPRI_PARACHUTE_STATE = 4
VPRI_AIRDROP_STATE = 5
VPRI_SKINID = 6

GAMEMODE_BATTLEROYALE = 1
GAMEMODE_SPEEDROYALE = 2
GAMEMODE_FATEROYALE = 3
GAMEMODE_SPEEDROYALE_ZOMBIE = 4
GAMEMODE_ZOMBIEGROUND = 7
GAMEMODE_PVE_HYAKKI = 101
GAMEMODE_SVZOMBIE = 102
SPEED_GAME_MODES = (GAMEMODE_SPEEDROYALE, GAMEMODE_SPEEDROYALE_ZOMBIE)

ROOM_WAITING = 0
ROOM_BATTLE = 1

RUNTIME_CONTAINER_BASE = 30_000
DOOR_REP_BASE = 100_000
SIM_STEP_S = 0.1
PEER_TIMEOUT_S = 60.0
ROOM_IDLE_TIMEOUT_S = 180.0
TRANSPORT_TTL_S = 150.0
WAITING_LINGER_S = 30.0

PHYSX_WALKING = 0
PHYSX_FALLING = 1
PHYSX_PARACHUTING = 2
PHYSX_ONBOARD = 3
PHYSX_SKYDIVING = 4
PHYSX_HITFLY = 5
PHYSX_SWIMMING = 6
PHYSX_ONSTROP = 7
MOVE_CONDITIONS = {PHYSX_SWIMMING: tally.MOVE_SWIM, PHYSX_ONSTROP: tally.MOVE_STROP}

POSE_STANDING = 0
POSE_CROUCHING = 1
POSE_DASHING = 2
POSE_CREEPING = 3
POSE_SKYDIVING = 5
POSE_KNOCKDOWN = 8
POSE_HIGHFALLING = 10
AIRBORNE_STATES = (PHYSX_ONBOARD, PHYSX_SKYDIVING, PHYSX_PARACHUTING)

HIT_NONE = 0
HIT_HEAD = 1
HIT_BODY = 2
HIT_LIMB = 3
HIT_VEHICLE = 4
HIT_UAV = 6

CONTAINER_NORMAL = 0
CONTAINER_DYNAMIC = 1
CONTAINER_DEADBOX = 2
CONTAINER_AIRDROP = 3
CONTAINER_TREASURE = 4
CONTAINER_CAREPACKAGE = 5
CONTAINER_INSTANT = 6
CONTAINER_MUSHROOM = 7

AI_BOT = 1
AI_ZOMBIE_WANDERING = 2
AI_ZOMBIE_ATT_PLAYER = 3
AI_ZOMBIE_ATT_STRONGHOLD = 4
AI_ZOMBIE_THROW = 5
AI_ZOMBIE_EXPLOSIVE = 6
AI_ZOMBIE_EVENT = 7
AI_BOSS_TYRANT = 8

SLOT_WEAPON_P1 = 0
SLOT_WEAPON_P2 = 1
SLOT_WEAPON_S1 = 2
SLOT_EXPLOSIVE = 3
SLOT_WEAPON_M1 = 4
SLOT_HELMET = 5
SLOT_BAG = 6
SLOT_VEST = 7
SLOT_TACTICAL = 10
SLOT_CAMOUFLAGE = 11
SLOT_GLOO = 12
SLOT_LANDMINE = 13

DROP_BY_USER = 0
DROP_BAG_IS_FULL = 1
DROP_BROKEN = 2

FLOAT_PACK_FACTOR = 100.0
FLOAT_PACK_FACTOR_ERR = 0.001
FLOAT_PACK_FACTOR_POS = 1000.0
FLOAT_PACK_FACTOR_POS_ERR = 0.0001

CLOCK_WINDOW_S = 1.0
CLOCK_DRIFT_S = 0.15
CLOCK_SETTLE_S = 1.0

WAITING_ISLAND_SECS = 38
TEA_KEY = bytes(range(1, 17))
TEA_DELTA = 0x9E3779B9
TEA_ROUNDS = 16

CRC7TAB = (
    0x00, 0x09, 0x12, 0x1B, 0x24, 0x2D, 0x36, 0x3F, 0x48, 0x41, 0x5A, 0x53, 0x6C, 0x65, 0x7E, 0x77,
    0x19, 0x10, 0x0B, 0x02, 0x3D, 0x34, 0x2F, 0x26, 0x51, 0x58, 0x43, 0x4A, 0x75, 0x7C, 0x67, 0x6E,
    0x32, 0x3B, 0x20, 0x29, 0x16, 0x1F, 0x04, 0x0D, 0x7A, 0x73, 0x68, 0x61, 0x5E, 0x57, 0x4C, 0x45,
    0x2B, 0x22, 0x39, 0x30, 0x0F, 0x06, 0x1D, 0x14, 0x63, 0x6A, 0x71, 0x78, 0x47, 0x4E, 0x55, 0x5C,
    0x64, 0x6D, 0x76, 0x7F, 0x40, 0x49, 0x52, 0x5B, 0x2C, 0x25, 0x3E, 0x37, 0x08, 0x01, 0x1A, 0x13,
    0x7D, 0x74, 0x6F, 0x66, 0x59, 0x50, 0x4B, 0x42, 0x35, 0x3C, 0x27, 0x2E, 0x11, 0x18, 0x03, 0x0A,
    0x56, 0x5F, 0x44, 0x4D, 0x72, 0x7B, 0x60, 0x69, 0x1E, 0x17, 0x0C, 0x05, 0x3A, 0x33, 0x28, 0x21,
    0x4F, 0x46, 0x5D, 0x54, 0x6B, 0x62, 0x79, 0x70, 0x07, 0x0E, 0x15, 0x1C, 0x23, 0x2A, 0x31, 0x38,
    0x41, 0x48, 0x53, 0x5A, 0x65, 0x6C, 0x77, 0x7E, 0x09, 0x00, 0x1B, 0x12, 0x2D, 0x24, 0x3F, 0x36,
    0x58, 0x51, 0x4A, 0x43, 0x7C, 0x75, 0x6E, 0x67, 0x10, 0x19, 0x02, 0x0B, 0x34, 0x3D, 0x26, 0x2F,
    0x73, 0x7A, 0x61, 0x68, 0x57, 0x5E, 0x45, 0x4C, 0x3B, 0x32, 0x29, 0x20, 0x1F, 0x16, 0x0D, 0x04,
    0x6A, 0x63, 0x78, 0x71, 0x4E, 0x47, 0x5C, 0x55, 0x22, 0x2B, 0x30, 0x39, 0x06, 0x0F, 0x14, 0x1D,
    0x25, 0x2C, 0x37, 0x3E, 0x01, 0x08, 0x13, 0x1A, 0x6D, 0x64, 0x7F, 0x76, 0x49, 0x40, 0x5B, 0x52,
    0x3C, 0x35, 0x2E, 0x27, 0x18, 0x11, 0x0A, 0x03, 0x74, 0x7D, 0x66, 0x6F, 0x50, 0x59, 0x42, 0x4B,
    0x17, 0x1E, 0x05, 0x0C, 0x33, 0x3A, 0x21, 0x28, 0x5F, 0x56, 0x4D, 0x44, 0x7B, 0x72, 0x69, 0x60,
    0x0E, 0x07, 0x1C, 0x15, 0x2A, 0x23, 0x38, 0x31, 0x46, 0x4F, 0x54, 0x5D, 0x62, 0x6B, 0x70, 0x79,
)

WEAPON_META: dict[int, tuple[str, int, int, int]] = {
    1: ("fist", 0, 0, 20),
    2: ("M4A1", 30, 201, 29),
    3: ("USP", 12, 202, 24),
    4: ("AWM", 5, 203, 150),
    5: ("M1014", 6, 204, 88),
    6: ("AK", 30, 201, 38),
    7: ("UMPSG", 30, 205, 25),
    8: ("MP5", 30, 205, 24),
    9: ("EAGLE", 7, 202, 48),
    10: ("G18", 15, 202, 22),
    11: ("M14", 15, 201, 46),
    12: ("SCAR", 30, 201, 28),
    13: ("VSS", 15, 205, 27),
    14: ("GROZA", 30, 201, 38),
    15: ("MP40", 20, 205, 25),
    16: ("changuo", 0, 0, 50),
    17: ("Machete", 0, 0, 55),
    18: ("SKS", 10, 201, 56),
    19: ("M249", 100, 201, 34),
    20: ("M1873", 2, 204, 72),
    21: ("Kar98k", 5, 203, 110),
    22: ("Crossbow", 1, 206, 75),
    23: ("M79", 1, 207, 140),
    24: ("FAMAS", 30, 201, 28),
    25: ("M500", 5, 202, 36),
    26: ("SVD", 10, 201, 68),
    27: ("BaseballPole", 0, 0, 55),
    28: ("XM8", 25, 201, 30),
    29: ("SPAS12", 5, 204, 92),
    30: ("M60", 60, 201, 34),
    31: ("MGL140", 5, 207, 115),
    32: ("P90", 50, 205, 24),
    91: ("M79-sr", 1, 207, 160),
    93: ("TreatmentGun", 20, 208, 20),
    94: ("AWM-special", 5, 203, 150),
}

EQUIPMENT_DURABILITY = {
    301: 190, 302: 225, 303: 260, 307: 150, 309: 290,
    304: 70, 305: 155, 306: 240, 308: 60,
}

DEFAULT_PARADISE_AIRLINES = [
    ([1270.0, 350.0, 1047.0], [393.0, 350.0, -238.0]),
    ([-1260.0, 350.0, 668.0], [1360.0, 350.0, 68.0]),
    ([58.0, 350.0, -780.0], [920.0, 350.0, 1020.0]),
    ([1180.0, 350.0, -260.0], [-140.0, 350.0, 740.0]),
]

DEFAULT_AZORES_AIRLINES = [
    ([-960.0, 350.0, -720.0], [740.0, 350.0, 640.0]),
    ([760.0, 350.0, -780.0], [-880.0, 350.0, 620.0]),
    ([-820.0, 350.0, 420.0], [680.0, 350.0, -680.0]),
]

ITEM_WEIGHT_MAP = {
    101: 1,
    102: 15,
    103: 3,
    201: 1,
    202: 1,
    203: 2,
    204: 2,
    205: 1,
    206: 2,
    207: 10,
    208: 1,
    601: 3,
    602: 1,
    603: 1,
    1201: 3,
    1401: 3,
}

BAG_EXTRA_CAPACITY = {
    401: 50,
    402: 150,
    403: 250,
    404: 30,
}

MUSHROOM_ENERGY = {
    701: 50,
    702: 75,
    703: 100,
    707: 200,
}

HEAL_AMOUNTS = {101: 15, 102: 75, 103: 30, 500000002: 75}
HEAL_PREPARE_MS = {102: 4000}
AMMO_IDS = range(201, 209)
ARMOR_UPGRADE_KIT = 705
VEST_UPGRADES = {307: 301, 301: 302, 302: 303, 303: 309}
ARMOR_REDUCTION = {
    307: 0.10, 301: 0.33, 302: 0.50, 303: 0.66, 309: 0.70,
    308: 0.18, 304: 0.33, 305: 0.45, 306: 0.57,
}
ARMOR_SLOTS = {
    **dict.fromkeys((301, 302, 303, 307, 309), SLOT_VEST),
    **dict.fromkeys((304, 305, 306, 308), SLOT_HELMET),
    **dict.fromkeys((401, 402, 403, 404), SLOT_BAG),
    **dict.fromkeys((1101, 1102), SLOT_CAMOUFLAGE),
}
SIDEARMS = (3, 9, 10, 20, 25)
MELEE_WEAPONS = (16, 17, 27)
BARE_HANDS = (1, *MELEE_WEAPONS)
BUTTON_SLOTS = {
    **dict.fromkeys((601, 602, 603), SLOT_EXPLOSIVE),
    **dict.fromkeys(loadouts.CHARGES, SLOT_TACTICAL),
    1201: SLOT_GLOO,
    1401: SLOT_LANDMINE,
}
WEAPON_SLOTS = (SLOT_WEAPON_P1, SLOT_WEAPON_P2, SLOT_WEAPON_S1, SLOT_WEAPON_M1)
STACKABLE = (601, 602, 603, 1201, 1401)
LAUNCHER_ROUNDS = (22, 23, 31, 91)

GRAVITY = 9.8
GRENADE_SPEED = 13.0
ICEWALL_HP = 700
ICEWALL_LIFETIME_S = 60.0
ICEWALL_BASE_OFFSET = 0.68
ICEWALL_HALF_WIDTH = 1.25

OIL_DRUM_HP = 85
OIL_DRUM_BLAST = (6.0, 500.0, 100.0)

HIGH_FALL_HEIGHT = 3.0
FALL_DAMAGE_PER_METRE = 10.0
STROP_FALL_DAMAGE_MAX = 50

ACTION_START = 0
ACTION_CANCEL = 1
ACTION_END = 2
ACTION_USE_MEDKIT = 1
MAX_CLIP = 250
GLOO_WALL = 1201
LANDMINE = 1401
LANDMINE_ARM_S = 3.0
LANDMINE_TRIGGER_RADIUS = 2.0
LANDMINE_FUSE_S = 0.75
LANDMINE_LIFE_S = 1000.0
LANDMINE_HP = 20
LANDMINE_GONE = 1
SPECTATOR_TEAM_ID = 200
WEAPON_TYPES = {
    **dict.fromkeys((2, 6, 11, 12, 14, 18, 19, 24, 26, 28, 30), 0),
    **dict.fromkeys((4, 21, 94), 1),
    **dict.fromkeys((3, 9, 10, 20, 25), 2),
    **dict.fromkeys((1, 16, 17, 27), 3),
    **dict.fromkeys((5, 29), 4),
    **dict.fromkeys((7, 8, 13, 15, 32), 6),
    **dict.fromkeys((23, 31, 91), 7),
    **dict.fromkeys((22,), 8),
    **dict.fromkeys((92,), 10),
    **dict.fromkeys((93,), 11),
}
FRAG_GRENADES = (601,)
CUSTOM_ROLE_NONE, CUSTOM_ROLE_PLAYER, CUSTOM_ROLE_SPECTATOR, CUSTOM_ROLE_CREATOR = range(4)
SPECTATOR_ITEM_IDS = ((102,), (601, 602, 603), (1002,), (1001,), (1003,), (1201,), (1401,), (1005,), (1004,))
SPECTATOR_ITEM_KIND = {data_id: kind for kind, ids in enumerate(SPECTATOR_ITEM_IDS) for data_id in ids}

KNOCK_PROTECT_S = 1.5
KNOCK_BLEED = 3
KNOCK_HP_SCALE = (1.0, 0.75, 0.5, 0.25)
RESCUE_S = 4.0
REVIVE_HP = 20

MAX_AIRDROPS = 4
AIRDROP_FLIGHT_S = 15.0
AIRDROP_HEIGHT = 120.0
AIRDROP_FALL_SPEED = 10.0
AIRDROP_NORMAL, AIRDROP_PACKAGE = range(2)
AI_SKILL_MELEE = 0
AI_SKILL_PHASE_ATTACK = 3
AI_ATTACK_MS = 1000
ACTIVE_SKILL_EFFECTING = 1
ACTIVE_SKILL_KEEP_S = 15.0
CROSSBOW = 22
POISON_TICKS = 10
POISON_DAMAGE = 5
ATTACHMENT_ROWS_PER_MESSAGE = 10
AIRDROP_CONTAINERS = {AIRDROP_NORMAL: CONTAINER_AIRDROP, AIRDROP_PACKAGE: CONTAINER_CAREPACKAGE}
ZOMBIE_SENSE_RANGE = 90.0
ZOMBIE_REACH = 1.6
ZOMBIE_REACH_CAR = 3.2
ZOMBIE_REACH_SLACK = 0.7
ZOMBIE_ATTACK_EVERY_S = 1.6
ZOMBIE_DROPS = ("weapon", "weapon", "ammo", "armor", "bag", "attachment", "heal", "throwable", "gloo")
PET_SYNC_RANGE = 90.0
MAX_SYNCED_PETS = 24
FIRE_AUDIBLE_RANGE = 260.0

VEHICLE_ONBOARD = 1
SPEED_START_WEAPON = 12
DEATH_RACE_CAR = 115
ROADSTER = 118
CAR_PICKUP_REACH = 15.0
PART_RESPAWN_S = 75.0
PART_RESPAWN_ZOMBIE_S = 90.0


@dataclass(frozen=True)
class VehicleSpec:
    seats: int
    hp: int
    ride_height: float


VEHICLE_SPECS = {
    112: VehicleSpec(2, 400, 0.69),
    113: VehicleSpec(4, 500, 0.63),
    114: VehicleSpec(3, 300, 1.11),
    115: VehicleSpec(2, 300, 0.58),
    116: VehicleSpec(4, 800, 2.03),
    117: VehicleSpec(1, 300, 0.74),
    118: VehicleSpec(2, 400, 0.57),
}

GAMEPLAY_HANDLERS: dict[int, tuple[str, int, bool]] = {
    UDP_PLAYER_STATE_SYNC: ("_on_player_state", 40, False),
    UDP_SYNC_SERVER_TIME: ("_on_time_echo", 4, False),
    UDP_VEHICLE_STATE_SYNC: ("_on_vehicle_state", 30, True),
    UDP_PASSENGER_STATE_SYNC: ("_on_passenger_state", 16, True),
    RUDP_START_FIRE: ("_on_start_fire", 4, False),
    RUDP_STOP_FIRE: ("_on_stop_fire", 9, False),
    RUDP_TAKE_DAMAGE: ("_on_take_damage", 15, True),
    RUDP_UAV_TAKE_DAMAGE: ("_on_take_damage", 15, True),
    RUDP_VEHICLE_TAKE_DAMAGE: ("_on_take_damage", 15, True),
    RUDP_ICEWALL_TAKE_DAMAGE: ("_on_take_damage", 15, True),
    RUDP_LANDMINE_TAKE_DAMAGE: ("_on_take_damage", 15, True),
    RUDP_OILDRUMS_TAKE_DAMAGE: ("_on_drum_damage", 43, True),
    RUDP_PICKUP_INVENTORY: ("_on_pickup", 8, True),
    RUDP_PICKUP_INVENTORY_CHECK_TIME: ("_on_pickup", 8, True),
    RUDP_DROP_INVENTORY: ("_on_drop", 8, True),
    RUDP_EQUIP: ("_on_equip", 5, False),
    RUDP_UNEQUIP: ("_on_unequip", 1, False),
    RUDP_CHANGE_INVENTORY_ON_HAND: ("_on_change_hand", 8, False),
    RUDP_TRYUSE_INVENTORY: ("_on_try_use", 12, True),
    RUDP_CANCELUSE_INVENTORY: ("_on_cancel_use", 4, True),
    RUDP_USE_INVENTORY: ("_on_use", 8, True),
    RUDP_START_RELOAD: ("_on_start_reload", 12, False),
    RUDP_STOP_RELOAD: ("_on_stop_reload", 12, False),
    RUDP_EQUIP_ATTACHMENT: ("_on_equip_attachment", 9, True),
    RUDP_UNEQUIP_ATTACHMENT: ("_on_unequip_attachment", 8, True),
    RUDP_SWITCH_ATTACHMENT: ("_on_switch_attachment", 16, True),
    RUDP_GETON_VEHICLE: ("_on_get_on_vehicle", 3, True),
    RUDP_GETOFF_VEHICLE: ("_on_get_off_vehicle", 14, True),
    RUDP_VEHICLE_CHANGE_SHAPE: ("_on_vehicle_shape", 3, True),
    RUDP_VEHICLE_PICKUP_INVENTORY: ("_on_car_pickup", 10, True),
    RUDP_VEHICLE_TRYUSE_INVENTORY: ("_on_car_try_use", 12, True),
    RUDP_VEHICLE_CANCELUSE_INVENTORY: ("_on_car_cancel_use", 4, True),
    RUDP_VEHICLE_USE_INVENTORY: ("_on_car_use", 12, True),
    RUDP_MISSILE_FIRE: ("_on_missile_fire", 46, True),
    RUDP_VEHICLE_ASK_CHANGE_SEAT: ("_on_ask_seat", 1, True),
    RUDP_VEHICLE_CONFIRM_CHANGE_SEAT: ("_on_confirm_seat", 2, True),
    RUDP_VEHICLE_CHANGE_PARACHUTE_STATE: ("_on_vehicle_parachute", 3, True),
    RUDP_EMOTION_ANIMATION: ("_on_emote", 4, False),
    RUDP_PET_ACTION: ("_on_pet_action", 1, True),
    RUDP_PLAYER_DO_ACTION: ("_on_relay_action", 16, False),
    RUDP_USE_ACTIVE_SKILL: ("_on_start_skill", 8, True),
    RUDP_STOP_ACTIVE_SKILL: ("_on_stop_skill", 8, True),
    RUDP_START_GRENADE: ("_on_grenade_ready", 0, True),
    RUDP_STOP_GRENADE: ("_on_grenade_stowed", 0, True),
    RUDP_PROJECTILE_THROW: ("_on_throw", 32, True),
    RUDP_ADD_ICEWALL: ("_on_add_icewall", 29, True),
    RUDP_OPEN_DOOR: ("_on_open_door", 3, True),
    RUDP_DIGOUTTREASURE_REQ: ("_on_dig_treasure", 8, True),
    RUDP_GETON_STROP: ("_on_get_on_strop", 2, True),
    RUDP_GETOFF_STROP: ("_on_get_off_strop", 2, True),
    RUDP_START_RESCURE: ("_on_start_rescue", 4, True),
    RUDP_STOP_RESCURE: ("_on_stop_rescue", 4, True),
    RUDP_TAKE_HEALING: ("_on_take_healing", 16, True),
    RUDP_MAPMARK_CHANGED: ("_on_map_mark", 9, True),
    RUDP_SWITCH_OBSERVE: ("_on_observe_step", 1, False),
    RUDP_SWITCH_CERTAIN_OBSERVE: ("_on_observe_certain", 4, False),
    RUDP_OBSERVER_LIKE: ("_on_like", 4, False),
    RUDP_PLAYER_QUIT_REQ: ("_on_quit", 0, False),
    RUDP_FORCE_SYNC_PLAYER_STATE: ("_on_force_sync", 0, False),
}

SHOW_SKIN_TO_WEAPON = {
    907000001: 3,
    907000002: 19,
    907000003: 10,
    907000004: 23,
    907000005: 4,
    907000006: 21,
    907000007: 13,
    907000008: 7,
    907000009: 5,
    907000010: 2,
    907000011: 2,
    907000012: 7,
    907000013: 6,
    907000014: 12,
    907000015: 16,
    907000016: 20,
    907000017: 14,
    907000018: 18,
    907000019: 11,
    907000020: 8,
    907000021: 10,
    907000022: 6,
    907000023: 12,
    907000024: 24,
    907000025: 5,
    907000026: 21,
    907000027: 11,
    907000028: 24,
    907000029: 7,
    907000030: 17,
    907000031: 27,
    907000034: 12,
    907000035: 8,
    907000036: 14,
    907000037: 17,
    907000038: 17,
    907000039: 5,
    907000040: 6,
    907000041: 27,
    907000042: 2,
    907000043: 7,
    907000044: 5,
    907000045: 8,
    907000046: 29,
    907000047: 18,
    907000048: 18,
    907000049: 15,
    907000050: 7,
    907000051: 29,
    907000052: 24,
    907000053: 12,
    907000054: 8,
    907000055: 13,
    907000056: 19,
    907000057: 15,
    907000058: 11,
    907000059: 23,
    907000060: 5,
}


def _resolve_lobby_weapon_did(shows: list[int] | None) -> int:
    for sid in shows or []:
        wid = SHOW_SKIN_TO_WEAPON.get(int(sid))
        if wid and wid in WEAPON_META:
            return wid
    return 2


def _item_weight(data_id: int) -> int:
    if data_id in ITEM_WEIGHT_MAP:
        return ITEM_WEIGHT_MAP[data_id]
    if 500 <= data_id < 600:
        return 5
    return 0


def compute_crc7(buf: bytes | bytearray) -> int:
    crc = 0
    for b in buf:
        crc = CRC7TAB[((crc << 1) ^ b) & 0xFF]
    return crc


def _tea_decrypt_ecb(block: bytes, key_words: tuple[int, int, int, int]) -> bytes:
    y, z = struct.unpack("<II", block)
    sum_val = (TEA_DELTA << 4) & 0xFFFFFFFF
    k0, k1, k2, k3 = key_words
    for _ in range(TEA_ROUNDS):
        z = (z - (((y << 4) + k2) ^ (y + sum_val) ^ ((y >> 5) + k3))) & 0xFFFFFFFF
        y = (y - (((z << 4) + k0) ^ (z + sum_val) ^ ((z >> 5) + k1))) & 0xFFFFFFFF
        sum_val = (sum_val - TEA_DELTA) & 0xFFFFFFFF
    return struct.pack("<II", y, z)


def _tea_encrypt_ecb(block: bytes, key_words: tuple[int, int, int, int]) -> bytes:
    y, z = struct.unpack("<II", block)
    sum_val = 0
    k0, k1, k2, k3 = key_words
    for _ in range(TEA_ROUNDS):
        sum_val = (sum_val + TEA_DELTA) & 0xFFFFFFFF
        y = (y + (((z << 4) + k0) ^ (z + sum_val) ^ ((z >> 5) + k1))) & 0xFFFFFFFF
        z = (z + (((y << 4) + k2) ^ (y + sum_val) ^ ((y >> 5) + k3))) & 0xFFFFFFFF
    return struct.pack("<II", y, z)


def tea_decrypt(cipher: bytes, key: bytes = TEA_KEY) -> bytes | None:
    n = len(cipher)
    if n < 16 or (n & 7) != 0:
        return None
    key_words = struct.unpack("<4I", key)
    out = bytearray()
    pre_plain = _tea_decrypt_ecb(cipher[:8], key_words)
    pre_crypt = cipher[:8]
    out.extend(pre_plain)
    for pos in range(8, n, 8):
        chunk = cipher[pos:pos + 8]
        xored = bytes(chunk[i] ^ pre_plain[i] for i in range(8))
        plain = _tea_decrypt_ecb(xored, key_words)
        out.extend(bytes(plain[i] ^ pre_crypt[i] for i in range(8)))
        pre_plain = plain
        pre_crypt = chunk
    pad_len = out[0] & 7
    header_len = 1 + pad_len + 2
    zero_len = 7
    if header_len + zero_len > len(out):
        return None
    if any(b != 0 for b in out[-zero_len:]):
        return None
    return bytes(out[header_len:-zero_len])


class BinReader:

    def __init__(self, data: bytes) -> None:
        self.data = data
        self.pos = 0

    def remaining(self) -> int:
        return len(self.data) - self.pos

    def read_bytes(self, count: int) -> bytes:
        if count > self.remaining():
            raise ValueError("packet too short")
        val = self.data[self.pos:self.pos + count]
        self.pos += count
        return val

    def u8(self) -> int:
        val = self.data[self.pos]
        self.pos += 1
        return val

    def i8(self) -> int:
        val = struct.unpack_from("<b", self.data, self.pos)[0]
        self.pos += 1
        return val

    def bool(self) -> bool:
        return self.u8() != 0

    def u16(self) -> int:
        val = struct.unpack_from("<H", self.data, self.pos)[0]
        self.pos += 2
        return val

    def i16(self) -> int:
        val = struct.unpack_from("<h", self.data, self.pos)[0]
        self.pos += 2
        return val

    def u32(self) -> int:
        val = struct.unpack_from("<I", self.data, self.pos)[0]
        self.pos += 4
        return val

    def i32(self) -> int:
        val = struct.unpack_from("<i", self.data, self.pos)[0]
        self.pos += 4
        return val

    def u64(self) -> int:
        val = struct.unpack_from("<Q", self.data, self.pos)[0]
        self.pos += 8
        return val

    def f32(self) -> float:
        val = struct.unpack_from("<f", self.data, self.pos)[0]
        self.pos += 4
        return val

    def string(self) -> str:
        length = self.i32()
        if length <= 0:
            return ""
        raw = self.data[self.pos:self.pos + length]
        self.pos += length
        return raw.decode("utf-8", "replace")

    def vec3_pos(self) -> tuple[float, float, float]:
        return (self.i32() / FLOAT_PACK_FACTOR_POS, self.i32() / FLOAT_PACK_FACTOR_POS, self.i32() / FLOAT_PACK_FACTOR_POS)

    def vec3(self) -> tuple[float, float, float]:
        return (self.i16() / FLOAT_PACK_FACTOR, self.i16() / FLOAT_PACK_FACTOR, self.i16() / FLOAT_PACK_FACTOR)

    def vec2_pos(self) -> tuple[float, float]:
        return (self.i32() / FLOAT_PACK_FACTOR_POS, self.i32() / FLOAT_PACK_FACTOR_POS)

    def vec2(self) -> tuple[float, float]:
        return (self.i16() / FLOAT_PACK_FACTOR, self.i16() / FLOAT_PACK_FACTOR)

    def quat(self) -> tuple[float, float, float, float]:
        return (self.i16() / FLOAT_PACK_FACTOR, self.i16() / FLOAT_PACK_FACTOR, self.i16() / FLOAT_PACK_FACTOR, self.i16() / FLOAT_PACK_FACTOR)


class BinWriter:

    def __init__(self) -> None:
        self.buf = bytearray()

    def u8(self, v: int) -> None:
        self.buf.append(v & 0xFF)

    def i8(self, v: int) -> None:
        self.buf.extend(struct.pack("<b", v))

    def bool(self, v: bool) -> None:
        self.buf.append(1 if v else 0)

    def u16(self, v: int) -> None:
        self.buf.extend(struct.pack("<H", v & 0xFFFF))

    def i16(self, v: int) -> None:
        v = max(-32768, min(32767, int(v)))
        self.buf.extend(struct.pack("<h", v))

    def u32(self, v: int) -> None:
        self.buf.extend(struct.pack("<I", int(v) & 0xFFFFFFFF))

    def i32(self, v: int) -> None:
        self.buf.extend(struct.pack("<i", int(v)))

    def u64(self, v: int) -> None:
        self.buf.extend(struct.pack("<Q", int(v) & 0xFFFFFFFFFFFFFFFF))

    def i64(self, v: int) -> None:
        self.buf.extend(struct.pack("<q", int(v)))

    def f32(self, v: float) -> None:
        self.buf.extend(struct.pack("<f", float(v)))

    def raw(self, data: bytes | bytearray) -> None:
        self.buf.extend(data)

    def string(self, s: str) -> None:
        encoded = (s or "").encode("utf-8")
        self.i32(len(encoded))
        self.buf.extend(encoded)

    def vec3_pos(self, x: float, y: float, z: float) -> None:
        self.i32(int((x + (FLOAT_PACK_FACTOR_POS_ERR if x >= 0 else -FLOAT_PACK_FACTOR_POS_ERR)) * FLOAT_PACK_FACTOR_POS))
        self.i32(int((y + (FLOAT_PACK_FACTOR_POS_ERR if y >= 0 else -FLOAT_PACK_FACTOR_POS_ERR)) * FLOAT_PACK_FACTOR_POS))
        self.i32(int((z + (FLOAT_PACK_FACTOR_POS_ERR if z >= 0 else -FLOAT_PACK_FACTOR_POS_ERR)) * FLOAT_PACK_FACTOR_POS))

    def vec2_pos(self, x: float, z: float) -> None:
        self.i32(int((x + (FLOAT_PACK_FACTOR_POS_ERR if x >= 0 else -FLOAT_PACK_FACTOR_POS_ERR)) * FLOAT_PACK_FACTOR_POS))
        self.i32(int((z + (FLOAT_PACK_FACTOR_POS_ERR if z >= 0 else -FLOAT_PACK_FACTOR_POS_ERR)) * FLOAT_PACK_FACTOR_POS))

    def vec3(self, x: float, y: float, z: float) -> None:
        self.i16(int((x + (FLOAT_PACK_FACTOR_ERR if x >= 0 else -FLOAT_PACK_FACTOR_ERR)) * FLOAT_PACK_FACTOR))
        self.i16(int((y + (FLOAT_PACK_FACTOR_ERR if y >= 0 else -FLOAT_PACK_FACTOR_ERR)) * FLOAT_PACK_FACTOR))
        self.i16(int((z + (FLOAT_PACK_FACTOR_ERR if z >= 0 else -FLOAT_PACK_FACTOR_ERR)) * FLOAT_PACK_FACTOR))

    def vec2(self, x: float, z: float) -> None:
        self.i16(int((x + (FLOAT_PACK_FACTOR_ERR if x >= 0 else -FLOAT_PACK_FACTOR_ERR)) * FLOAT_PACK_FACTOR))
        self.i16(int((z + (FLOAT_PACK_FACTOR_ERR if z >= 0 else -FLOAT_PACK_FACTOR_ERR)) * FLOAT_PACK_FACTOR))

    def quat(self, qx: float, qy: float, qz: float, qw: float) -> None:
        self.i16(int((qx + (FLOAT_PACK_FACTOR_ERR if qx >= 0 else -FLOAT_PACK_FACTOR_ERR)) * FLOAT_PACK_FACTOR))
        self.i16(int((qy + (FLOAT_PACK_FACTOR_ERR if qy >= 0 else -FLOAT_PACK_FACTOR_ERR)) * FLOAT_PACK_FACTOR))
        self.i16(int((qz + (FLOAT_PACK_FACTOR_ERR if qz >= 0 else -FLOAT_PACK_FACTOR_ERR)) * FLOAT_PACK_FACTOR))
        self.i16(int((qw + (FLOAT_PACK_FACTOR_ERR if qw >= 0 else -FLOAT_PACK_FACTOR_ERR)) * FLOAT_PACK_FACTOR))

    def bytes(self) -> bytes:
        return bytes(self.buf)


def pack_rot_byte(deg: float) -> int:
    return int(round(((deg % 360.0) * 255.0) / 360.0)) & 0xFF


def unpack_rot_byte(b: int) -> float:
    return (b & 0xFF) * 360.0 / 255.0


def yaw_to_quat(yaw_deg: float) -> tuple[float, float, float, float]:
    half = math.radians(yaw_deg) * 0.5
    return (0.0, math.sin(half), 0.0, math.cos(half))


def _encode_varint(value: int) -> bytes:
    value &= 0xFFFFFFFFFFFFFFFF
    out = bytearray()
    while value >= 0x80:
        out.append((value & 0x7F) | 0x80)
        value >>= 7
    out.append(value)
    return bytes(out)


def _pb_varint(tag: int, value: int) -> bytes:
    return _encode_varint((tag << 3) | 0) + _encode_varint(value)


def _pb_bytes(tag: int, value: bytes | str) -> bytes:
    raw = value.encode("utf-8") if isinstance(value, str) else value
    return _encode_varint((tag << 3) | 2) + _encode_varint(len(raw)) + raw


def build_matchmaking_suss_ntf(
    match_id: int,
    server_addr: str,
    secret: str,
    prepare_token: str,
    map_id: int,
    game_mode: int,
    match_mode: int,
    *,
    sleep_ms: int = 0,
    use_cache: bool = False,
    level_visual_style: int = 0,
) -> bytes:
    return b"".join(
        [
            _pb_varint(1, match_id),
            _pb_bytes(2, server_addr),
            _pb_bytes(3, secret),
            _pb_bytes(4, prepare_token),
            _pb_varint(5, sleep_ms),
            _pb_varint(6, map_id),
            _pb_varint(7, game_mode),
            _pb_varint(8, match_mode),
            _pb_varint(9, 1 if use_cache else 0),
            _pb_varint(11, level_visual_style),
        ]
    )


def build_check_ingame_player_res(
    in_match: bool,
    reconnect_ntf: bytes = b"",
    *,
    player_state: int = 2,
) -> bytes:
    parts = [_pb_varint(1, 1 if in_match else 0)]
    if reconnect_ntf:
        parts.append(_pb_bytes(2, reconnect_ntf))
    parts.append(_pb_varint(3, player_state))
    return b"".join(parts)


def build_match_stats_res(
    account_id: int,
    match_id: int,
    *,
    rank: int,
    player_count: int,
    kills: int,
    damage: int,
    survival_time: int,
    headshots: int,
    headshot_kills: int,
    knockdowns: int,
    moving_distance: int,
    map_id: int,
    game_mode: int,
    match_mode: int,
    group_mode: int,
    avatar_id: int,
    banner_id: int,
    head_pic: int,
    clothes: list[int],
    income: bytes,
    elite_pass: tuple[int, int, int, int],
    clan_name: str,
    nickname: str,
    level_before: int,
    level_after: int,
    rank_after: int,
    rp_before: int,
    rp_after: int,
    killer: tuple[int, int, int] | None = None,
    killed_players: list[tuple[int, int, int]] | None = None,
    teammates: list[dict] | None = None,
) -> bytes:
    is_survive = 1 if rank == 1 else 0

    def _enc_match_player(aid: int, rp: int, dead_order: int) -> bytes:
        return _pb_varint(1, aid) + _pb_varint(2, rp) + _pb_varint(3, dead_order)

    stats_parts = [
        _pb_varint(1, account_id),
        _pb_varint(2, account_id),
        _pb_varint(3, max(1, survival_time)),
        _pb_varint(4, max(1, rank)),
        _pb_varint(5, kills),
        _pb_varint(6, damage),
        _pb_varint(7, moving_distance),
        _pb_varint(8, 0),
        _pb_varint(9, 0),
        _pb_varint(10, headshots),
        _pb_varint(11, headshot_kills),
        _pb_varint(12, knockdowns),
        _pb_varint(13, 0),
        _pb_varint(14, 0),
        _pb_varint(15, is_survive),
        _pb_varint(16, max(1, player_count - rank + 1)),
        _pb_varint(17, rp_after),
    ]
    if killer is not None:
        stats_parts.append(_pb_bytes(18, _enc_match_player(*killer)))
    for kp in (killed_players or []):
        stats_parts.append(_pb_bytes(19, _enc_match_player(*kp)))
    stats_parts.extend(
        [
            _pb_varint(22, kills),
            _pb_varint(23, 1),
            _pb_varint(24, avatar_id),
            _pb_varint(26, rp_before),
            _pb_varint(28, kills),
            _pb_varint(29, group_mode),
            _pb_varint(30, match_mode),
            _pb_varint(31, player_count),
            _pb_varint(32, banner_id),
            _pb_varint(33, head_pic),
            _pb_bytes(34, clan_name or ""),
            _pb_varint(35, level_after),
            _pb_varint(36, rank_after),
            _pb_varint(37, game_mode),
            _pb_varint(38, map_id),
            _pb_varint(39, elite_pass[0]),
            _pb_varint(40, elite_pass[1]),
            _pb_varint(41, elite_pass[2]),
            _pb_varint(44, elite_pass[3]),
            _pb_varint(46, max(1, rank)),
            _pb_varint(47, player_count),
            _pb_varint(48, 1),
        ]
    )
    for cid in clothes:
        stats_parts.append(_pb_varint(42, cid))
    for tm in (teammates or []):
        tm_bytes = b"".join(
            [
                _pb_varint(1, tm["account_id"]),
                _pb_bytes(2, tm["nickname"]),
                _pb_varint(3, tm.get("kills", 0)),
                _pb_varint(4, tm.get("avatar_id", 101000001)),
                _pb_varint(5, tm.get("banner_id", 901000001)),
                _pb_varint(6, tm.get("head_pic", 902000001)),
                _pb_bytes(7, tm.get("clan_name", "")),
                _pb_varint(8, tm.get("rank", 1)),
                _pb_varint(9, tm.get("level", 10)),
                _pb_varint(14, 1),
            ]
        )
        stats_parts.append(_pb_bytes(25, tm_bytes))
    stats_bytes = b"".join(stats_parts)

    return b"".join(
        [
            _pb_varint(1, account_id),
            _pb_varint(2, match_id),
            _pb_varint(5, level_before),
            _pb_varint(6, level_after),
            _pb_bytes(7, income),
            _pb_bytes(8, stats_bytes),
        ]
    )


@dataclass
class UDPPacket:
    send_option: int
    cmd: int
    seq: int = 0
    order: int = 0
    flags: int = 0
    data: bytes = b""

    @staticmethod
    def is_reliable(cmd: int, send_option: int) -> bool:
        return cmd != UDP_CMD_ACK and send_option in (
            SEND_OPTION_HELLO,
            SEND_OPTION_RELIABLE,
            SEND_OPTION_VAR_RELIABLE,
        )

    @classmethod
    def decode(cls, raw: bytes) -> UDPPacket | None:
        if len(raw) < 5 or raw[0] != UDP_MSG_KEY:
            return None
        crc_expected = raw[1]
        crc_actual = compute_crc7(raw[2:])
        if crc_expected != crc_actual:
            return None
        send_option = raw[2]
        cmd = struct.unpack_from("<H", raw, 3)[0]
        off = 5
        seq = 0
        order = 0
        if cls.is_reliable(cmd, send_option):
            if len(raw) < 12:
                return None
            seq, order = struct.unpack_from("<HH", raw, 5)
            off = 9
        else:
            if len(raw) < 8:
                return None
        flags = raw[off]
        length = struct.unpack_from("<H", raw, off + 1)[0]
        payload = raw[off + 3:off + 3 + length]
        if len(payload) != length:
            return None
        if flags & UDP_FLAG_ENCRYPTION:
            decrypted = tea_decrypt(payload, TEA_KEY)
            if decrypted is None:
                return None
            payload = decrypted
        return cls(send_option=send_option, cmd=cmd, seq=seq, order=order, flags=flags, data=payload)

    def encode(self) -> bytes:
        hdr = bytearray([UDP_MSG_KEY, 0, self.send_option & 0xFF])
        hdr.extend(struct.pack("<H", self.cmd & 0xFFFF))
        if self.is_reliable(self.cmd, self.send_option):
            hdr.extend(struct.pack("<HH", self.seq & 0xFFFF, self.order & 0xFFFF))
        hdr.append(0)
        hdr.extend(struct.pack("<H", len(self.data)))
        hdr.extend(self.data)
        hdr[1] = compute_crc7(hdr[2:])
        return bytes(hdr)


def _seq_diff(a: int, b: int) -> int:
    d = (a - b) & 0xFFFF
    if d >= 0x8000:
        d -= 0x10000
    return d


@dataclass
class PendingSend:
    packet: UDPPacket
    encoded: bytes
    sent_at: float
    retries: int = 0


class ClientClock:

    def __init__(self) -> None:
        self.settled: float | None = None
        self.lowest = math.inf
        self.window_end = 0.0

    def reset(self) -> None:
        self.settled = None
        self.lowest = math.inf
        self.window_end = 0.0

    def observe(self, now: float, stamp_ms: int) -> bool:
        if self.window_end <= 0.0:
            self.window_end = now + CLOCK_WINDOW_S
        self.lowest = min(self.lowest, now - stamp_ms / 1000.0)
        if now < self.window_end:
            return False
        gap, self.lowest, self.window_end = self.lowest, math.inf, now + CLOCK_WINDOW_S
        if self.settled is not None and abs(gap - self.settled) <= CLOCK_DRIFT_S:
            return False
        first = self.settled is None
        self.settled = gap
        return not first


class PeerTransport:

    def __init__(self, addr: tuple[str, int], sock: socket.socket) -> None:
        self.addr = addr
        self.sock = sock
        self.lock = threading.Lock()
        self.session_key = f"fflocal-{int(time.time() * 1000)}"
        self.local_seq = 1
        self.local_order = 0
        self.remote_max_seq: int | None = None
        self.remote_ack_bits: int = 0
        self.received_seqs: set[int] = set()
        self.account_id = 0
        self.created_at = time.monotonic()
        self.pending_sends: dict[int, PendingSend] = {}
        self.last_recv_at = time.monotonic()
        self.rtt = 0.0
        self.sync_sent: dict[int, float] = {}
        self.clock = ClientClock()

    def send_raw(self, packet: UDPPacket) -> None:
        with self.lock:
            is_rel = UDPPacket.is_reliable(packet.cmd, packet.send_option)
            if is_rel:
                packet.seq = self.local_seq
                self.local_seq = (self.local_seq + 1) & 0xFFFF
                if self.local_seq == 0:
                    self.local_seq = 1
                if packet.send_option in (SEND_OPTION_RELIABLE, SEND_OPTION_VAR_RELIABLE):
                    packet.order = self.local_order
                    self.local_order = (self.local_order + 1) & 0xFFFF
                encoded = packet.encode()
                self.pending_sends[packet.seq] = PendingSend(
                    packet=packet,
                    encoded=encoded,
                    sent_at=time.monotonic(),
                )
            else:
                encoded = packet.encode()
        try:
            self.sock.sendto(encoded, self.addr)
        except OSError:
            pass

    def send_msg(self, cmd: int, data: bytes, *, reliable: bool = True, send_option: int | None = None) -> None:
        if send_option is None:
            if cmd in (RUDP_VAR_SYNC_PRI_DATA, RUDP_VAR_SYNC_GRI_DATA):
                send_option = SEND_OPTION_VAR_RELIABLE
            else:
                send_option = SEND_OPTION_RELIABLE if reliable else SEND_OPTION_NONE
        self.send_raw(UDPPacket(send_option=send_option, cmd=cmd, data=data))

    def send_ack(self, ack_seq: int) -> None:
        with self.lock:
            if self.remote_max_seq is None:
                self.remote_max_seq = ack_seq
                self.remote_ack_bits = 1
            else:
                diff = _seq_diff(ack_seq, self.remote_max_seq)
                if diff > 0:
                    if diff < 32:
                        self.remote_ack_bits = ((self.remote_ack_bits << diff) | 1) & 0xFFFFFFFF
                    else:
                        self.remote_ack_bits = 1
                    self.remote_max_seq = ack_seq
                elif -31 <= diff <= 0:
                    self.remote_ack_bits |= (1 << (-diff)) & 0xFFFFFFFF
            ack_val = self.remote_max_seq
            bits_val = self.remote_ack_bits
        w = BinWriter()
        w.u16(ack_val)
        w.u32(bits_val)
        self.send_raw(UDPPacket(send_option=SEND_OPTION_NONE, cmd=UDP_CMD_ACK, data=w.bytes()))

    def on_ack(self, ack: int, ack_bits: int) -> None:
        with self.lock:
            done = []
            for seq in self.pending_sends:
                diff = _seq_diff(ack, seq)
                if diff == 0 or (0 < diff < 32 and (ack_bits & (1 << diff))):
                    done.append(seq)
            for seq in done:
                self.pending_sends.pop(seq, None)

    def mark_received(self, seq: int) -> bool:
        with self.lock:
            if seq in self.received_seqs:
                return False
            self.received_seqs.add(seq)
            if len(self.received_seqs) > 512:
                drop = sorted(self.received_seqs, key=lambda s: _seq_diff(s, seq))[:256]
                self.received_seqs.difference_update(drop)
            return True

    def pump_retransmits(self, now: float) -> None:
        timeout = max(0.25, min(1.0, self.rtt * 1.6))
        to_resend: list[bytes] = []
        with self.lock:
            for ps in self.pending_sends.values():
                if now - ps.sent_at >= timeout and ps.retries < 20:
                    ps.sent_at = now
                    ps.retries += 1
                    to_resend.append(ps.encoded)
        for raw in to_resend:
            try:
                self.sock.sendto(raw, self.addr)
            except OSError:
                break

    def send_server_time(self, tick: int, *, reliable: bool = False) -> None:
        now = time.monotonic()
        ahead = tick + int(round(self.rtt * 25.0))
        self.sync_sent[ahead] = now
        while len(self.sync_sent) > 24:
            self.sync_sent.pop(next(iter(self.sync_sent)))
        self.send_msg(UDP_SYNC_SERVER_TIME, encode_sync_server_time(ahead), reliable=reliable)

    def on_time_echo(self, tick: int) -> None:
        sent_at = self.sync_sent.pop(tick, None)
        if sent_at is None:
            return
        sample = min(1.0, max(0.0, time.monotonic() - sent_at))
        self.rtt = sample if self.rtt <= 0.0 else self.rtt * 0.7 + sample * 0.3


def _w_vec3_pos_list(w: BinWriter, x: float, y: float, z: float) -> None:
    w.vec3_pos(x, y, z)


def encode_s2c_hello(session_key: str, order_id: int = 1, required_id: int = 1) -> bytes:
    w = BinWriter()
    w.string(session_key)
    w.u16(order_id)
    w.u16(required_id)
    return w.bytes()


def encode_s2c_ping(send_tick_count: int) -> bytes:
    w = BinWriter()
    w.i32(send_tick_count)
    return w.bytes()


def encode_sync_server_time(tick: int) -> bytes:
    w = BinWriter()
    w.u32(tick)
    return w.bytes()


def encode_join_match_res(
    *,
    reason: int,
    room_id: int,
    group_id: int,
    match_time_s: int,
    group_mode: int,
    server_time_s: int,
    match_seed: int,
    airline_start_offset: int,
    airline_start: tuple[float, float, float],
    airline_end: tuple[float, float, float],
    custom_room_role: int = 0,
    custom_room_type: int = 0,
    unused_items: list[int] | None = None,
    unspawned_items: list[int] | None = None,
) -> bytes:
    w = BinWriter()
    w.u32(reason)
    w.u64(room_id)
    w.u64(group_id)
    w.i32(match_time_s)
    w.u8(group_mode)
    w.u32(server_time_s)
    w.u16(match_seed)
    w.u32(custom_room_role)
    w.u32(custom_room_type)
    w.i16(airline_start_offset)
    w.vec3_pos(*airline_start)
    w.vec3_pos(*airline_end)
    u_list = unused_items or []
    w.i32(len(u_list))
    for x in u_list:
        w.i32(x)
    us_list = unspawned_items or []
    w.i32(len(us_list))
    for x in us_list:
        w.u32(x)
    w.i32(0)
    return w.bytes()


def encode_player_join_res(
    *,
    user_id: int,
    player_id: int,
    nickname: str,
    pos: tuple[float, float, float],
    rot: tuple[float, float, float],
    is_bot: bool,
    physx_state: int,
    physx_pose: int,
    equipments: list[tuple[int, int, int]],
    team_index: int,
    item_on_hand: int,
    vehicle_id: int = 0,
    seat_id: int = 0,
    vehicle_data_id: int = 0,
    vehicle_parachute_state: int = 0,
    custom_room_index: int = 0,
    tick_count: int = 0,
    profile: dict | None = None,
) -> bytes:
    w = BinWriter()
    w.u64(user_id)
    w.u32(player_id)
    w.string(nickname)
    w.vec3_pos(*pos)
    w.vec3(*rot)
    w.bool(is_bot)
    w.u8(physx_state)
    w.u8(physx_pose)
    w.i32(len(equipments))
    for slot_id, data_id, uid in equipments:
        w.u8(slot_id)
        w.u32(data_id)
        w.u32(uid)
    w.u8(team_index)
    w.u32(item_on_hand)
    w.u32(vehicle_id)
    w.u8(seat_id)
    w.u16(vehicle_data_id)
    w.u8(vehicle_parachute_state)
    w.u32(custom_room_index)

    w.u32(tick_count)

    prof = profile or {}
    w.u32(int(prof.get("avatar_id", 101000001)))
    w.u32(int(prof.get("skin_color", 0)))
    clothes = [int(c) for c in prof.get("clothes", [])]
    w.i32(len(clothes))
    for c in clothes:
        w.u32(c)
    skills = [int(s) for s in prof.get("skills", [])]
    w.i32(len(skills))
    for s in skills:
        w.u32(s)
    w.u32(int(prof.get("banner_id", 901000001)))
    w.u32(int(prof.get("head_pic", 902000001)))
    w.string(str(prof.get("clan_name", "")))
    w.u32(int(prof.get("season_rank", 1)))
    w.u32(int(prof.get("level", 10)))
    slots = [int(s) for s in prof.get("slots", [])]
    w.i32(len(slots))
    for s in slots:
        w.u32(s)
    w.bool(bool(prof.get("has_elite_pass", True)))
    w.u32(int(prof.get("ep_badge_cnt", 50)))
    w.u32(int(prof.get("ep_badge_id", 0)))
    w.u32(int(prof.get("ep_gold_bonus", 0)))
    w.bool(bool(prof.get("show_rank", True)))
    shows = [int(s) for s in prof.get("shows", [])]
    w.i32(len(shows))
    for s in shows:
        w.u32(s)
    w.string(str(prof.get("group_name", "")))
    w.u32(int(prof.get("group_icon", 0)))
    return w.bytes()


def encode_team_info(team_id: int, teammates: list[dict]) -> bytes:
    w = BinWriter()
    w.u8(team_id)
    w.i32(len(teammates))
    for tm in teammates:
        w.u64(tm["user_id"])
        w.u32(tm["player_id"])
        w.u8(tm["team_index"])
        w.string(tm["nickname"])
        w.bool(bool(tm.get("has_mark", False)))
        w.i16(int(tm.get("mark_x", 0)))
        w.i16(int(tm.get("mark_y", 0)))
        w.bool(bool(tm.get("has_player", True)))
        w.u8(int(tm.get("status", 0)))
    return w.bytes()


def encode_bind_pri_res(bindings: list[tuple[int, int, int]]) -> bytes:
    w = BinWriter()
    w.i32(len(bindings))
    for rep_id, entity_type, entity_game_id in bindings:
        w.u32(rep_id)
        w.u8(entity_type)
        w.u32(entity_game_id)
    return w.bytes()


def _write_rep_var(w: BinWriter, vtype: int, vid: int, val: int | float | bool) -> None:
    w.u8(vtype)
    w.u8(vid)
    if vtype == REP_INT8:
        w.i8(int(val))
    elif vtype == REP_UINT8:
        w.u8(int(val))
    elif vtype == REP_INT16:
        w.i16(int(val))
    elif vtype == REP_UINT16:
        w.u16(int(val))
    elif vtype == REP_INT32:
        w.i32(int(val))
    elif vtype == REP_UINT32:
        w.u32(int(val))
    elif vtype == REP_BOOL:
        w.bool(bool(val))
    elif vtype == REP_FLOAT32:
        w.f32(float(val))
    elif vtype == REP_UINT64:
        w.u64(int(val))
    elif vtype == REP_INT64:
        w.i64(int(val))


def encode_pri_sync(rep_items: list[tuple[int, list[tuple[int, int, int | float | bool]]]]) -> bytes:
    w = BinWriter()
    for rep_id, vars_list in rep_items:
        sub = BinWriter()
        for vtype, vid, val in vars_list:
            _write_rep_var(sub, vtype, vid, val)
        payload = sub.bytes()
        w.u32(rep_id)
        w.u16(len(payload))
        w.raw(payload)
    return w.bytes()


def encode_gri_sync(vars_list: list[tuple[int, int, int | float | bool]]) -> bytes:
    sub = BinWriter()
    for vtype, vid, val in vars_list:
        _write_rep_var(sub, vtype, vid, val)
    payload = sub.bytes()
    w = BinWriter()
    w.u16(len(payload))
    w.raw(payload)
    return w.bytes()


def encode_battle_start_res(key: str, room_id: int, battle_id: int) -> bytes:
    w = BinWriter()
    w.string(key)
    w.u64(room_id)
    w.u64(battle_id)
    return w.bytes()


def encode_optimize_player_states(
    match_time_ms: int,
    states: list[tuple[int, tuple[float, float, float], tuple[float, float, float], float, float, int, int, int]],
    tick: int,
) -> bytes:
    w = BinWriter()
    w.i32(match_time_ms)
    w.i32(len(states))
    for pid, pos, vel, y_rot, aim_xz, physx_state, physx_pose, platform_id in states:
        w.u8(pid & 0xFF)
        w.vec3_pos(*pos)
        w.vec3(*vel)
        w.u8(pack_rot_byte(y_rot))
        w.u8(pack_rot_byte(aim_xz))
        w.u8(physx_state)
        w.u8(physx_pose)
        w.u8(platform_id)
    w.u32(tick)
    return w.bytes()


def encode_safe_zone_changed(
    stage_id: int,
    outer_center: tuple[float, float],
    outer_radius: int,
    inner_center: tuple[float, float],
    inner_radius: int,
    span_type: int,
    start_time_s: int,
    end_time_s: int,
) -> bytes:
    w = BinWriter()
    w.u8(stage_id)
    w.vec2_pos(*outer_center)
    w.u32(int(outer_radius))
    w.vec2_pos(*inner_center)
    w.u32(int(inner_radius))
    w.u8(span_type)
    w.u32(int(start_time_s))
    w.u32(int(end_time_s))
    return w.bytes()


def encode_sync_inventory_res(
    player_id: int,
    inventories: list[tuple[int, int, int, int]],
    attachments: list[tuple[int, int, int, int]],
    equipments: list[tuple[int, int, int]],
    item_on_hand: int,
) -> bytes:
    w = BinWriter()
    w.u32(player_id)
    w.i32(len(inventories))
    for uid, did, cnt, rtv in inventories:
        w.u32(uid)
        w.u32(did)
        w.u32(cnt)
        w.u32(rtv)
    w.i32(len(attachments))
    for uid, did, cnt, rtv in attachments:
        w.u32(uid)
        w.u32(did)
        w.u32(cnt)
        w.u32(rtv)
    w.i32(len(equipments))
    for slot_id, did, uid in equipments:
        w.u8(slot_id)
        w.u32(did)
        w.u32(uid)
    w.u32(item_on_hand)
    return w.bytes()


def encode_add_pickup_list(
    container_type: int,
    in_water: bool,
    pos: tuple[float, float, float],
    items: list[tuple[int, int, int, int, int, int]],
    move_platform_id: int = 0,
) -> bytes:
    w = BinWriter()
    w.u8(container_type)
    w.bool(in_water)
    w.vec3_pos(*pos)
    w.i32(len(items))
    for uid, did, cnt, cid, rtv, owner in items:
        w.u32(uid)
        w.u32(did)
        w.u32(cnt)
        w.u16(cid)
        w.u16(rtv)
        w.u32(owner)
    w.u8(move_platform_id)
    return w.bytes()


def encode_update_pickup_list(
    containers: list[tuple[int, int, bool, tuple[float, float, float], list[tuple[int, int, int, int, int, int]]]],
) -> bytes:
    w = BinWriter()
    w.i32(len(containers))
    for cid, ctype, in_water, pos, items in containers:
        w.u16(cid)
        w.u8(ctype)
        w.bool(in_water)
        w.vec3_pos(*pos)
        w.i32(len(items))
        for uid, did, cnt, obj_id, rtv, owner in items:
            w.u32(uid)
            w.u32(did)
            w.u32(cnt)
            w.u16(obj_id)
            w.u16(rtv)
            w.u32(owner)
        w.u8(0)
    return w.bytes()


def encode_del_pickup(unique_id: int, data_id: int, count: int, container_obj_id: int = 0, container_type: int = 0) -> bytes:
    w = BinWriter()
    w.u32(unique_id)
    w.u32(data_id)
    w.u32(count)
    w.u16(container_obj_id)
    w.u16(0)
    w.u32(0)
    w.u8(container_type)
    return w.bytes()


def encode_init_vehicles(
    vehicles: list[tuple[int, int, tuple[float, float, float], tuple[float, float, float, float], bool, list[tuple[int, int]]]],
) -> bytes:
    w = BinWriter()
    w.i32(len(vehicles))
    for vid, vdata_id, pos, quat, is_dead, seats in vehicles:
        w.u16(vid)
        w.u16(vdata_id)
        w.vec3_pos(*pos)
        w.quat(*quat)
        w.bool(is_dead)
        w.i32(len(seats))
        for spid, sidx in seats:
            w.u32(spid)
            w.u8(sidx)
    return w.bytes()


def encode_ai_create_batch(
    ais: list[tuple[int, tuple[float, float, float], tuple[float, float, float], int, int, int]],
) -> bytes:
    w = BinWriter()
    w.i32(len(ais))
    for pid, pos, rot, ai_type, physx_state, team_index in ais:
        w.u32(pid)
        w.vec3_pos(*pos)
        w.vec3(*rot)
        w.u8(ai_type)
        w.u8(physx_state)
        w.u8(team_index)
    return w.bytes()


def encode_sync_ai_move(
    player_id: int,
    physx_state: int,
    pos: tuple[float, float, float],
    rot: tuple[float, float, float],
    target_dir: tuple[float, float],
    speed: int,
    cur_time_ms: int,
    path_id: int,
    path_nodes: list[tuple[tuple[float, float, float], int, int]],
) -> bytes:
    w = BinWriter()
    w.u32(player_id)
    w.u8(physx_state)
    w.vec3_pos(*pos)
    w.vec3(*rot)
    w.vec2(*target_dir)
    w.u32(speed)
    w.u32(cur_time_ms)
    w.u32(path_id)
    w.i32(len(path_nodes))
    for npos, arrival_ms, key_seq in path_nodes:
        w.vec3_pos(*npos)
        w.u32(arrival_ms)
        w.u8(key_seq)
    return w.bytes()


def encode_ai_states(ais: list[tuple[int, tuple[float, float, float], tuple[float, float, float], int]], tick: int) -> bytes:
    w = BinWriter()
    w.i32(len(ais))
    for pid, pos, rot, physx_state in ais:
        w.u32(pid)
        w.vec3_pos(*pos)
        w.vec3(*rot)
        w.u8(physx_state)
    w.u32(tick)
    return w.bytes()


def encode_vehicle_states(
    states: list[tuple[int, tuple[float, float, float], tuple[float, float, float, float], int, tuple[float, float, float]]],
    tick: int,
) -> bytes:
    w = BinWriter()
    w.i32(len(states))
    for vid, pos, quat, driving_op, vel in states:
        w.u32(vid)
        w.vec3_pos(*pos)
        w.quat(*quat)
        w.u8(driving_op)
        w.vec3(*vel)
    w.u32(tick)
    return w.bytes()


def write_car_kit(w: BinWriter, vehicle_id: int, rows: list[tuple[int, int, int, int, int]]) -> None:
    w.u16(vehicle_id)
    w.i32(len(rows))
    for slot, data_id, uid, count, cooldown_ms in rows:
        w.u8(slot)
        w.u32(data_id)
        w.u32(uid)
        w.u32(count)
        w.u32(cooldown_ms)


def encode_missile_states(
    rows: list[tuple[int, int, int, int, float, tuple[float, float, float], tuple[float, float, float], tuple[float, float, float]]],
    tick: int,
) -> bytes:
    w = BinWriter()
    w.i32(len(rows))
    for missile_id, state, target_id, target_type, life_s, pos, facing, velocity in rows:
        w.u32(missile_id)
        w.u16(carparts.MISSILE_CONFIG_ID)
        w.u8(state)
        w.u32(target_id)
        w.u8(target_type)
        w.f32(life_s)
        w.vec3_pos(*pos)
        w.vec3(*facing)
        w.vec3(*velocity)
    w.u32(tick)
    return w.bytes()


def encode_safe_zone_span(span: ZoneSpan) -> bytes:
    return encode_safe_zone_changed(
        span.stage,
        span.outer_center,
        span.outer_radius,
        span.inner_center,
        span.inner_radius,
        span.kind,
        span.start_ms,
        span.end_ms,
    )


def _quat_mul(a: tuple[float, float, float, float], b: tuple[float, float, float, float]) -> tuple[float, float, float, float]:
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    return (
        aw * bx + ax * bw + ay * bz - az * by,
        aw * by - ax * bz + ay * bw + az * bx,
        aw * bz + ax * by - ay * bx + az * bw,
        aw * bw - ax * bx - ay * by - az * bz,
    )


def _attachment_slot(data_id: int) -> int:
    return max(0, min(4, (data_id - 500) // 10))


@dataclass(frozen=True)
class ProjectileStats:
    fuse: float
    radius: float
    max_damage: float
    min_damage: float
    gravity: float
    bounce: float


@dataclass(frozen=True)
class WeaponStats:
    damage: int
    interval: float
    clip: int
    ammo_id: int
    range: float
    full_distance: float
    min_distance: float
    min_damage: int

    def damage_at(self, dist: float) -> float:
        if dist > self.range:
            return 0.0
        if dist <= self.full_distance or self.min_distance <= self.full_distance:
            return float(self.damage)
        t = min(1.0, (dist - self.full_distance) / (self.min_distance - self.full_distance))
        return self.damage + (self.min_damage - self.damage) * t


def _number(row: dict, key: str, default: float) -> float:
    try:
        return float(row.get(key) or default)
    except ValueError:
        return default


class BattleConfig:

    def __init__(self, json_path: Path) -> None:
        raw = json.loads(json_path.read_text(encoding="utf-8"))
        self.assets_dir = json_path.parent
        self.waiting_island: dict = raw.get("waiting_island", {})
        self.scenes: dict[str, dict] = raw.get("scenes", {})
        self.obstacle_grids: dict[str, tuple[float, float, float, int, int, bytes]] = {}
        for k, og in raw.get("obstacle_grids", {}).items():
            self.obstacle_grids[k] = (
                float(og["x_min"]),
                float(og["z_min"]),
                float(og["step"]),
                int(og["cols"]),
                int(og["rows"]),
                zlib.decompress(base64.b64decode(og["bitset_zlib_b64"])),
            )
        self.valid_pickup_ids: set[int] = {int(x) for x in raw.get("valid_pickup_ids", [])}
        self.ranks: list[dict] = raw.get("ranks", [])
        self.cosmetic_pools: dict[str, list[int]] = raw.get("cosmetic_pools", {})
        self.weapon_stats: dict[int, WeaponStats] = {}
        for row in raw.get("weapons", []):
            damage = int(_number(row, "damage", 20))
            reach = _number(row, "range", 50.0)
            self.weapon_stats[int(row["id"])] = WeaponStats(
                damage=damage,
                interval=max(0.06, _number(row, "fire_interval", 0.2)),
                clip=int(_number(row, "ammo_clip_size", 0)),
                ammo_id=int(_number(row, "ammo_id", 0)),
                range=reach,
                full_distance=_number(row, "full_damage_distance", reach),
                min_distance=_number(row, "min_damage_distance", reach),
                min_damage=int(_number(row, "min_damage", damage)),
            )
        self.projectiles: dict[int, ProjectileStats] = {
            int(row["id"]): ProjectileStats(
                fuse=_number(row, "explosion_time", 4.0),
                radius=_number(row, "range", 1.5),
                max_damage=_number(row, "max_damage", 0.0),
                min_damage=_number(row, "min_damage", 0.0),
                gravity=-_number(row, "gravity", 0.0),
                bounce=_number(row, "bounce", 0.3),
            )
            for row in raw.get("grenades", [])
        }
        self.loot = LootGenerator(self.valid_pickup_ids, WEAPON_META)
        self.paradise_airlines = self._airlines("Paradise_Fate", "Paradise_Speed", "Paradise_ZombieGround") or list(DEFAULT_PARADISE_AIRLINES)
        self.xmas_airlines = self._airlines("Paradise_Fate_Xmas") or list(self.paradise_airlines)

    def _airlines(self, *scene_names: str) -> list[tuple[list[float], list[float]]]:
        return [
            (al["start"], al["end"])
            for name in scene_names
            for al in self.scenes.get(name, {}).get("airlines", [])
        ]

    def terrain(self, map_key: str) -> MapData:
        return load_map(self.assets_dir, map_key)

    def preload_maps(self) -> None:
        for map_key in MAP_FILES:
            self.terrain(map_key)

    def _rush_circle(self, scene_name: str, radius_scale: float, min_radius: float) -> tuple[float, float, int]:
        cylinders = [
            c for c in self.scenes.get(scene_name, {}).get("cylinders", [])
            if c.get("name") not in ("Cylinder_Init", "Cylinder1st") and float(c["scale"][0]) < 1500.0
        ]
        if not cylinders:
            return 0.0, 0.0, int(min_radius)
        c = random.choice(cylinders)
        return float(c["pos"][0]), float(c["pos"][2]), int(max(min_radius, float(c["scale"][0]) * radius_scale))

    @staticmethod
    def _rush_airline(cx: float, cz: float, radius: float) -> tuple[list[float], list[float]]:
        a = random.uniform(0, math.tau)
        dx = math.cos(a) * radius * 0.85
        dz = math.sin(a) * radius * 0.85
        return [cx - dx, 350.0, cz - dz], [cx + dx, 350.0, cz + dz]

    def get_scene_spec(self, map_id: int, game_mode: int, match_mode: int) -> dict:
        is_azores = map_id == 3
        is_xmas = map_id == 5
        is_rush = game_mode == GAMEMODE_FATEROYALE
        is_speed = game_mode in SPEED_GAME_MODES
        has_zombies = game_mode in (GAMEMODE_SPEEDROYALE_ZOMBIE, GAMEMODE_ZOMBIEGROUND, GAMEMODE_PVE_HYAKKI, GAMEMODE_SVZOMBIE)
        map_key = "Azores" if is_azores else "Paradise"
        terrain = self.terrain(map_key)

        if is_rush:
            if is_azores:
                cx, cz, radius = self._rush_circle("Azores_Fate", 1.0, 380)
            else:
                cx, cz, radius = self._rush_circle("Paradise_Fate_Xmas" if is_xmas else "Paradise_Fate", 0.5, 500)
            airline = self._rush_airline(cx, cz, radius)
        elif is_azores:
            cx, cz, radius = -87.0, -167.0, 1150
            airline = random.choice(DEFAULT_AZORES_AIRLINES)
        else:
            cx, cz, radius = 531.0, 54.0, 1450
            airline = random.choice(self.xmas_airlines if is_xmas else self.paradise_airlines)

        player_max_hp = 200
        vehicle_max_hp = 500
        waiting_sec = WAITING_ISLAND_SECS
        if is_rush:
            bot_count = 19
            waiting_sec = 36
            r1 = max(200, int(radius * 0.55))
            r2 = max(110, r1 // 2)
            zones = [(75, 90, radius, r1), (60, 70, r1, r2), (45, 50, r2, 45), (35, 40, 45, 0)]
        elif is_speed:
            bot_count = 39
            player_max_hp = 600
            vehicle_max_hp = 600
            r1 = max(350, radius // 2)
            zones = [(90, 120, radius, r1), (75, 80, r1, 180), (60, 60, 180, 70), (45, 45, 70, 0)]
        elif has_zombies:
            bot_count = 35
            r1 = max(450, radius // 2)
            zones = [(130, 160, radius, r1), (90, 110, r1, 200), (75, 75, 200, 80), (55, 60, 80, 0)]
        else:
            bot_count = 49
            r1 = max(650, radius // 2)
            zones = [(150, 180, radius, r1), (90, 120, r1, 320), (75, 90, 320, 150), (60, 70, 150, 60), (45, 50, 60, 0)]

        play_radius = radius * 0.97 if is_rush else radius
        loot_points = [p for p in terrain.loot_points if math.hypot(p[2] - cx, p[4] - cz) <= play_radius]
        vehicle_points = [p for p in terrain.vehicle_points if math.hypot(p[0] - cx, p[2] - cz) <= play_radius]
        landing_points = [p for p in terrain.yard_points if math.hypot(p[0] - cx, p[2] - cz) <= play_radius]

        return {
            "map_id": map_id,
            "map_key": map_key,
            "terrain": terrain,
            "game_mode": game_mode,
            "match_mode": match_mode,
            "is_azores": is_azores,
            "is_rush": is_rush,
            "visual_style": 2 if (is_xmas or not is_azores) else 0,
            "airline": (tuple(float(v) for v in airline[0]), tuple(float(v) for v in airline[1])),
            "loot_points": loot_points,
            "vehicle_points": vehicle_points,
            "landing_points": landing_points,
            "authored_vehicle_points": [
                (float(v["pos"][0]), float(v["pos"][2]))
                for v in self.scenes.get(f"{map_key}_BR", {}).get("vehicles", [])
                if str(v.get("name", "")).startswith("spawnpoint")
                and math.hypot(float(v["pos"][0]) - cx, float(v["pos"][2]) - cz) <= play_radius
            ],
            "loot_limit": 1600 if is_rush else (4600 if is_azores else 6200),
            "center": (cx, cz),
            "start_radius": radius,
            "bot_count": bot_count,
            "player_max_hp": player_max_hp,
            "vehicle_max_hp": vehicle_max_hp,
            "waiting_sec": waiting_sec,
            "fly_sec": 60.0,
            "is_speed": is_speed,
            "has_zombies": has_zombies,
            "zones": zones,
        }

    def is_blocked(self, map_key: str, x: float, z: float) -> bool:
        og = self.obstacle_grids.get(map_key)
        if og is None:
            return not self.terrain(map_key).is_walkable(x, z)
        x_min, z_min, step, cols, rows, buf = og
        c = int(math.floor((x - x_min) / step))
        r = int(math.floor((z - z_min) / step))
        if c < 0 or c >= cols or r < 0 or r >= rows:
            return False
        idx = r * cols + c
        return bool(buf[idx >> 3] & (1 << (idx & 7)))

    def nearest_clear(self, map_key: str, x: float, z: float, max_rings: int = 12) -> tuple[float, float]:
        og = self.obstacle_grids.get(map_key)
        if og is None:
            return self.terrain(map_key).nearest_walkable(x, z, max_rings * 1.5)
        if not self.is_blocked(map_key, x, z):
            return x, z
        x_min, z_min, step, cols, rows, buf = og
        c0 = int(math.floor((x - x_min) / step))
        r0 = int(math.floor((z - z_min) / step))
        for rad in range(1, max_rings + 1):
            for dr in range(-rad, rad + 1):
                for dc in range(-rad, rad + 1):
                    if abs(dr) != rad and abs(dc) != rad:
                        continue
                    c = c0 + dc
                    r = r0 + dr
                    if 0 <= c < cols and 0 <= r < rows:
                        idx = r * cols + c
                        if not (buf[idx >> 3] & (1 << (idx & 7))):
                            return x_min + (c + 0.5) * step, z_min + (r + 0.5) * step
        return x, z


@dataclass
class Participant:
    user_id: int
    player_id: int
    rep_id: int
    nickname: str
    is_bot: bool
    team_index: int
    profile: dict
    pos: list[float]
    rot: list[float] = field(default_factory=lambda: [0.0, 0.0, 0.0])
    vel: list[float] = field(default_factory=lambda: [0.0, 0.0, 0.0])
    aim_xz: float = 0.0
    physx_state: int = PHYSX_WALKING
    physx_pose: int = POSE_STANDING
    hp: int = 200
    max_hp: int = 200
    ep: int = 0
    max_ep: int = 200
    vest_durability: int = 0
    helmet_durability: int = 0
    alive: bool = True
    knocked: bool = False
    knocked_at: float = 0.0
    knocked_by: int = 0
    rescuer_pid: int = 0
    rescue_start_t: float = 0.0
    likes: int = 0
    tally: tally.Tally = field(default_factory=tally.Tally)
    kills: int = 0
    damage_dealt: int = 0
    headshots: int = 0
    headshot_kills: int = 0
    knockdowns: int = 0
    times_knocked: int = 0
    moving_distance: float = 0.0
    fall_from: float | None = None
    fall_cap: int = 0
    item_on_hand: int = 1
    equipments: list[tuple[int, int, int]] = field(default_factory=list)
    inventory: dict[int, tuple[int, int, int]] = field(default_factory=dict)
    attachments: list[tuple[int, int, int, int]] = field(default_factory=list)
    vehicle_id: int = 0
    seat_id: int = 0
    vehicle_data_id: int = 0
    bounty: bool = False
    skin_buffs: dict[int, weaponbuffs.SkinBuff] = field(default_factory=dict)
    buffed_weapon: int = 0
    active_skill: int = 0
    skill_ends_at: float = 0.0
    poisoned_by: int = 0
    poison_ticks: int = 0
    next_poison_t: float = 0.0
    joined: bool = False
    settled: bool = False
    final_rank: int = 0
    survived_s: int = 0
    target_pos: tuple[float, float, float] = (0.0, 20.0, 0.0)
    eject_t: float = 0.5
    next_ai_action_t: float = 0.0
    next_emote_t: float = 4.0
    firing: bool = False
    nav_path: list[tuple[float, float]] = field(default_factory=list)
    mind: object | None = None

    @property
    def team_id(self) -> int:
        return bot_ai.player_team_id(self.player_id)

    @property
    def fighting_fit(self) -> bool:
        return self.alive and not self.knocked

    def equipped(self, slot: int) -> int:
        return next((d for s, d, _ in self.equipments if s == slot), 0)

    def worn_uid(self, slot: int) -> int:
        return next((u for s, _, u in self.equipments if s == slot), 0)

    def slot_of(self, uid: int) -> int | None:
        return next((s for s, _, u in self.equipments if u == uid), None)

    def count_item(self, data_id: int) -> int:
        return sum(c for d, c, _ in self.inventory.values() if d == data_id)

    def take_item(self, data_id: int, count: int = 1) -> int:
        taken = 0
        for uid, (did, cnt, rtv) in list(self.inventory.items()):
            if did != data_id or taken >= count:
                continue
            use = min(cnt, count - taken)
            taken += use
            if use >= cnt:
                del self.inventory[uid]
                self.equipments = [e for e in self.equipments if e[2] != uid]
            else:
                self.inventory[uid] = (did, cnt - use, rtv)
        return taken


@dataclass
class PickupItem:
    unique_id: int
    data_id: int
    count: int
    pos: tuple[float, float, float]
    container_type: int = CONTAINER_NORMAL
    container_obj_id: int = 0
    runtime_value: int = 0
    bounty_owner: int = 0


@dataclass
class Landmine:
    mine_id: int
    owner: Participant
    pos: tuple[float, float, float]
    armed_at: float
    hp: int = LANDMINE_HP
    stepped_on_at: float | None = None


@dataclass
class VehicleEntity:
    vehicle_id: int
    rep_id: int
    data_id: int
    pos: list[float]
    quat: tuple[float, float, float, float]
    hp: int
    max_hp: int
    is_dead: bool = False
    seats: dict[int, int] = field(default_factory=dict)
    vel: tuple[float, float, float] = (0.0, 0.0, 0.0)
    driving_op: int = 0
    parachute_state: int = 0
    moved: bool = False
    kit: carparts.CarKit = field(default_factory=carparts.CarKit)

    @property
    def capacity(self) -> int:
        return VEHICLE_SPECS.get(self.data_id, VEHICLE_SPECS[112]).seats

    def free_seat(self, want_driver: bool = False) -> int | None:
        taken = set(self.seats.values())
        order = range(self.capacity) if want_driver else [*range(1, self.capacity), 0]
        return next((s for s in order if s not in taken), None)

    def driver(self) -> int:
        return next((pid for pid, seat in self.seats.items() if seat == 0), 0)


@dataclass
class ZombieEntity:
    ai_id: int
    ai_type: int
    pos: list[float]
    rot_y: float = 0.0
    hp: int = 120
    max_hp: int = 120
    alive: bool = True
    next_move_t: float = 0.0
    next_attack_t: float = 0.0
    path: list[tuple[float, float]] = field(default_factory=list)
    path_id: int = 0
    strike_at: float | None = None

    @property
    def facing(self) -> tuple[float, float, float]:
        yaw = math.radians(self.rot_y)
        return math.sin(yaw), 0.0, math.cos(yaw)


@dataclass
class CustomMatch:
    lobby_room_id: int
    room_type: int
    owner_id: int
    max_members: int
    death_spectate: bool
    spectators: list[tuple[int, dict]] = field(default_factory=list)


class MatchRoom:

    def __init__(
        self,
        server: BattleServer,
        room_id: int,
        battle_id: int,
        group_id: int,
        room_type: int,
        map_id: int,
        game_mode: int,
        match_mode: int,
        group_mode: int,
        teams: list[list[tuple[int, dict]]],
        bots: list[Participant] | None = None,
        custom: CustomMatch | None = None,
    ) -> None:
        self.server = server
        self.cfg = server.cfg
        self.room_id = room_id
        self.battle_id = battle_id
        self.group_id = group_id
        self.room_type = room_type
        self.map_id = map_id
        self.game_mode = game_mode
        self.match_mode = match_mode
        self.group_mode = group_mode
        self.teams: list[list[tuple[int, dict]]] = [[(int(a), dict(p)) for a, p in t] for t in teams if t]
        self.humans: list[tuple[int, dict]] = [pair for t in self.teams for pair in t]
        self.custom = custom
        self.spec = self.cfg.get_scene_spec(map_id, game_mode, match_mode)
        if custom is not None:
            self.spec["bot_count"] = custom.max_members - 1
        self.terrain: MapData = self.spec["terrain"]
        self.team_size = bot_ai.team_size_for_group_mode(group_mode)

        self.lock = threading.RLock()
        self.created_at = time.monotonic()
        self.battle_started_at = self.created_at
        self.battle_clock_active = False
        self.ended = False
        self.waiting_countdown_s = int(self.spec.get("waiting_sec", WAITING_ISLAND_SECS))
        self.last_waiting_tick_s = -1
        self.transition_sent = False
        self.match_seed = random.randint(1, 65000)

        self.next_uid = 1000
        self.next_container_id = RUNTIME_CONTAINER_BASE
        self.next_airdrop_id = 1
        self.supply_drops = 0
        self.landed_airdrops: dict[int, dict] = {}
        self.airdrop_callers: dict[int, int] = {}
        self.looted_airdrops: set[tuple[int, int]] = set()
        self.kill_order = 0
        self.blast_cause = 0
        self.next_zombie_id = 10_000
        self.human_player_id = bot_ai.make_player_id(1, 1)

        self.peers: dict[int, PeerTransport] = {}
        self.players: dict[int, Participant] = {}
        self.aid_to_pid: dict[int, int] = {}
        self.spectators: dict[int, int] = {
            int(aid): bot_ai.make_player_id(SPECTATOR_TEAM_ID, index)
            for index, (aid, _) in enumerate(custom.spectators if custom else [], 1)
        }
        self.observing: dict[int, int] = {}
        self.spectator_items: dict[int, list[int]] = {}
        self.next_item_count_t = 0.0

        self.pickups = PickupStore()
        self.containers: dict[int, tuple[int, tuple[float, float, float], list[int]]] = {}
        self.loot_queues: dict[int, list[int]] = {}
        self.vehicles: dict[int, VehicleEntity] = {}
        self.zombies: dict[int, ZombieEntity] = {}
        self.icewalls: dict[int, dict] = {}
        self.projectiles: list[dict] = []
        self.landmines: dict[int, Landmine] = {}
        self.missiles: dict[int, carparts.Missile] = {}
        self.part_spots: set[tuple[float, float]] = set()
        self.part_respawns: list[tuple[float, float, float]] = []
        self.airdrops: dict[int, dict] = {}
        self.bonfires: dict[int, loadouts.Bonfire] = {}
        self.treasures: dict[int, loadouts.Treasure] = {}
        self.next_charge_t = 1.0
        self.drone: drones.Drone | None = None
        self.next_drone_t = drones.FIRST_FLIGHT_S
        self.seat_requests: dict[int, tuple[int, int]] = {}
        self.brain = None
        self.drum_hp: dict[int, int] = {}

        self.elapsed = 0.0
        self.zone = SafeZone(
            self.spec["zones"], self.spec["center"], self.terrain, closed_from_start=self.spec["is_rush"],
        )
        self.danger: DangerZone | None = None
        self.next_time_sync_t = 0.0
        self.pets: dict[int, companions.Companion] = {}
        self.next_pet_sync_t = 0.0
        self.fire_stops: dict[int, float] = {}
        self.next_loot_sort_t = 0.0
        self.next_airdrop_t = 60.0 if self.spec["is_rush"] else 100.0
        self.next_bomb_t = random.uniform(95.0, 140.0)
        self.next_ep_t = 1.0
        self.next_zombie_wave_t = 25.0

        self._init_participants(bots)
        if self.room_type == ROOM_BATTLE:
            self._spawn_pets()
            self._init_world_entities()

    def accounts(self) -> list[int]:
        return [aid for aid, _ in self.humans] + list(self.spectators)

    def _alloc_uid(self) -> int:
        self.next_uid += 1
        return self.next_uid

    def _make_bot_roster(self, count: int) -> list[Participant]:
        return bot_ai.build_bot_roster(
            count=count,
            room_type=self.room_type,
            group_mode=self.group_mode,
            cosmetic_pools=self.cfg.cosmetic_pools,
            ranks=self.cfg.ranks,
            waiting_island=self.cfg.waiting_island,
            spec=self.spec,
            participant_cls=Participant,
            alloc_uid=self._alloc_uid,
            human_team_sizes=[len(t) for t in self.teams],
        )

    def _init_participants(self, reuse_bots: list[Participant] | None) -> None:
        wi = self.cfg.waiting_island
        wi_spawns = wi.get("spawns", [])
        wi_center = wi.get("center", [-31.26, 21.47, -60.78])
        max_hp = self.spec["player_max_hp"]
        in_waiting = self.room_type == ROOM_WAITING
        al_start, al_end = self.spec["airline"]
        if in_waiting:
            anchor = wi_spawns[0] if wi_spawns else wi_center
            hx, hz = self.cfg.nearest_clear("WaitingIsland", float(anchor[0]), float(anchor[2]), 6)
            h_pos = [hx, float(anchor[1]), hz]
        else:
            h_pos = [float(v) for v in al_start]

        rep_seq = 0
        for tid, team_members in enumerate(self.teams, 1):
            for idx, (h_aid, h_prof) in enumerate(team_members, 1):
                rep_seq += 1
                human = Participant(
                    user_id=h_aid,
                    player_id=bot_ai.make_player_id(tid, rep_seq),
                    rep_id=rep_seq,
                    nickname=str(h_prof.get("nickname", "LocalPlayer")),
                    is_bot=False,
                    team_index=idx,
                    profile=dict(h_prof),
                    pos=[h_pos[0] + (rep_seq - 1) * 1.2, h_pos[1], h_pos[2]] if in_waiting else list(h_pos),
                    physx_state=PHYSX_WALKING if in_waiting else PHYSX_ONBOARD,
                    hp=max_hp,
                    max_hp=max_hp,
                    skin_buffs=weaponbuffs.equipped(h_prof.get("slots", [])),
                )
                fist_uid = self._alloc_uid()
                human.equipments = [(SLOT_WEAPON_M1, 1, fist_uid)]
                human.inventory = {fist_uid: (1, 1, 0)}
                human.item_on_hand = fist_uid
                if in_waiting:
                    self._arm(human, _resolve_lobby_weapon_did(h_prof.get("shows", [])), 90)
                elif self.spec["is_speed"]:
                    self._arm(human, SPEED_START_WEAPON, 600)
                else:
                    self._equip_loadouts(human)
                self.players[human.player_id] = human
                self.aid_to_pid[h_aid] = human.player_id

        if not reuse_bots:
            for bot in self._make_bot_roster(self.spec["bot_count"]):
                self.players[bot.player_id] = bot
                self.aid_to_pid[bot.user_id] = bot.player_id
            return

        drops = bot_ai.plan_team_drops(reuse_bots, self.spec, len(self.teams))
        for src in reuse_bots:
            eject_t, land_target = drops[src.player_id]
            fist_uid = self._alloc_uid()
            clone = Participant(
                user_id=src.user_id,
                player_id=src.player_id,
                rep_id=src.rep_id,
                nickname=src.nickname,
                is_bot=True,
                team_index=src.team_index,
                profile=dict(src.profile),
                pos=[float(v) for v in al_start],
                rot=list(src.rot),
                physx_state=PHYSX_ONBOARD,
                hp=max_hp,
                max_hp=max_hp,
                item_on_hand=fist_uid,
                equipments=[(SLOT_WEAPON_M1, 1, fist_uid)],
                inventory={fist_uid: (1, 1, 0)},
                target_pos=land_target,
                eject_t=eject_t,
            )
            clone.inventory[self._alloc_uid()] = (102, 1, 0)
            if self.spec["is_speed"]:
                self._arm(clone, SPEED_START_WEAPON, 600)
            self.players[clone.player_id] = clone
            self.aid_to_pid[clone.user_id] = clone.player_id

    def _equip_loadouts(self, human: Participant) -> None:
        for did, count in loadouts.starting_items(human.profile.get("loadouts", []), self.cfg.loot):
            uid = self._alloc_uid()
            value = self._runtime_value(did)
            human.inventory[uid] = (did, count, value)
            slot = self.auto_equip_slot(human, did)
            if slot is None:
                continue
            human.equipments.append((slot, did, uid))
            if slot == SLOT_VEST:
                human.vest_durability = value
            elif slot == SLOT_HELMET:
                human.helmet_durability = value

    def _arm(self, p: Participant, weapon_did: int, ammo: int) -> None:
        _name, clip, ammo_did, _dmg = WEAPON_META.get(weapon_did, ("gun", 30, 201, 25))
        uid = self._alloc_uid()
        p.equipments.append((SLOT_WEAPON_P1, weapon_did, uid))
        p.inventory[uid] = (weapon_did, 1, clip)
        p.item_on_hand = uid
        if ammo_did > 0:
            p.inventory[self._alloc_uid()] = (ammo_did, ammo, 0)

    def _init_world_entities(self) -> None:
        self._spawn_vehicles()
        self._spawn_loot()
        if self.spec["has_zombies"]:
            self._spawn_zombie_wave(16)

    def vehicle_pose(self, data_id: int, x: float, z: float, yaw: float) -> tuple[list[float], tuple[float, float, float, float]]:
        ground = self.terrain.ground
        height = ground(x, z)
        slope_x = min(ground(x + 1.0, z) - height, height - ground(x - 1.0, z), key=abs)
        slope_z = min(ground(x, z + 1.0) - height, height - ground(x, z - 1.0), key=abs)
        ride = VEHICLE_SPECS[data_id].ride_height
        length = math.sqrt(slope_x * slope_x + slope_z * slope_z + 1.0)
        nx, ny, nz = -slope_x / length, 1.0 / length, -slope_z / length
        half = math.sqrt(max(1e-6, (1.0 + ny) * 0.5))
        tilt = (nz / (2.0 * half), 0.0, -nx / (2.0 * half), half)
        pos = [x + nx * ride, height + ny * ride, z + nz * ride]
        return pos, _quat_mul(tilt, yaw_to_quat(yaw))

    def _vehicle_spots(self, limit: int) -> list[tuple[float, float]]:
        authored = [(x, z) for x, z in self.spec["authored_vehicle_points"]]
        extra = [(p[0], p[2]) for p in self.spec["vehicle_points"]]
        random.shuffle(authored)
        random.shuffle(extra)
        spots: list[tuple[float, float]] = []
        for x, z in authored + extra:
            if len(spots) >= limit:
                break
            if not self.terrain.has_room(x, z, 2.0):
                continue
            heights = [self.terrain.ground(x + ox, z + oz) for ox, oz in ((0, 0), (1.6, 0), (-1.6, 0), (0, 1.6), (0, -1.6))]
            if max(heights) - min(heights) > 0.9:
                continue
            if all((x - sx) ** 2 + (z - sz) ** 2 >= 1600.0 for sx, sz in spots):
                spots.append((x, z))
        return spots

    def _spawn_vehicles(self) -> None:
        if self.spec["is_speed"]:
            for idx, p in enumerate(sorted(self.players.values(), key=lambda q: q.is_bot), start=1):
                v = self._add_vehicle(idx, DEATH_RACE_CAR, list(p.pos), yaw_to_quat(0.0))
                v.seats[p.player_id] = 0
                v.parachute_state = VEHICLE_ONBOARD
                p.vehicle_id = v.vehicle_id
                p.vehicle_data_id = v.data_id
            return
        limit = 35 if self.spec["is_rush"] else (80 if self.spec["is_azores"] else 90)
        has_roadster = self.game_mode in (GAMEMODE_BATTLEROYALE, GAMEMODE_ZOMBIEGROUND)
        data_ids = [did for did in VEHICLE_SPECS if has_roadster or did != ROADSTER]
        for idx, (x, z) in enumerate(self._vehicle_spots(limit), start=1):
            data_id = data_ids[idx % len(data_ids)]
            pos, quat = self.vehicle_pose(data_id, x, z, random.uniform(0.0, 360.0))
            self._add_vehicle(idx, data_id, pos, quat)

    def _add_vehicle(self, vid: int, data_id: int, pos: list[float], quat: tuple[float, float, float, float]) -> VehicleEntity:
        hp = self.spec["vehicle_max_hp"] if self.spec["is_speed"] else VEHICLE_SPECS[data_id].hp
        v = VehicleEntity(vehicle_id=vid, rep_id=200 + vid, data_id=data_id, pos=pos, quat=quat, hp=hp, max_hp=hp)
        self.vehicles[vid] = v
        return v

    def _runtime_value(self, data_id: int) -> int:
        if data_id in WEAPON_META:
            return WEAPON_META[data_id][1]
        return EQUIPMENT_DURABILITY.get(data_id, 0)

    def _add_container(
        self,
        cid: int,
        container_type: int,
        pos: tuple[float, float, float],
        items: list[tuple[int, int]],
    ) -> list[PickupItem]:
        created = []
        for did, count in items:
            uid = self._alloc_uid()
            it = PickupItem(uid, did, count, pos, container_type, cid, self._runtime_value(did))
            self.pickups[uid] = it
            created.append(it)
        self.containers[cid] = (container_type, pos, [it.unique_id for it in created])
        return created

    def _alloc_container(self) -> int:
        self.next_container_id = RUNTIME_CONTAINER_BASE + (self.next_container_id + 1 - RUNTIME_CONTAINER_BASE) % 30_000
        return self.next_container_id

    def _drop_container(self, container_type: int, pos: tuple[float, float, float], items: list[tuple[int, int]]) -> int:
        cid = self._alloc_container()
        self._announce_container(self._add_container(cid, container_type, pos, items))
        return cid

    def _announce_container(self, items: list[PickupItem]) -> None:
        if not items:
            return
        lead = items[0]
        rows = [(it.unique_id, it.data_id, it.count, it.container_obj_id, it.runtime_value, it.bounty_owner) for it in items]
        self._broadcast_rudp(RUDP_ADD_PICKUPLIST, encode_add_pickup_list(lead.container_type, False, lead.pos, rows))

    def _spawn_loot(self) -> None:
        if self.spec["is_speed"]:
            for x, _y, z in random.sample(self.spec["vehicle_points"], min(220, len(self.spec["vehicle_points"]))):
                pos = (x, self.terrain.ground(x, z), z)
                self._add_container(len(self.containers) + 1, CONTAINER_INSTANT, pos, [carparts.random_part()])
                self.part_spots.add((x, z))
            return
        for spot in self.cfg.loot.spread(self.spec["loot_points"], self.spec["loot_limit"]):
            self._add_container(len(self.containers) + 1, CONTAINER_NORMAL, spot.pos, spot.items)
        self._spawn_mushrooms(24 if self.spec["is_rush"] else (45 if self.spec["is_azores"] else 60))

    def _spawn_mushrooms(self, limit: int) -> None:
        pool = self.cfg.loot.usable((701, 701, 701, 702, 702, 703, 707))
        points = list(self.spec["landing_points"])
        random.shuffle(points)
        placed: list[tuple[float, float]] = []
        for x, _y, z in points:
            if len(placed) >= limit or not pool:
                return
            if self.terrain.is_covered(x, z) or any((x - mx) ** 2 + (z - mz) ** 2 < 900.0 for mx, mz in placed):
                continue
            spot = next(
                (
                    (px, pz)
                    for px, pz in ((x + math.cos(a) * 3.5, z + math.sin(a) * 3.5) for a in (0.0, 1.6, 3.1, 4.7))
                    if self.terrain.has_room(px, pz, 0.6) and next(self.pickups.near(px, pz, 2.0), None) is None
                ),
                None,
            )
            if spot is None:
                continue
            placed.append((x, z))
            pos = (spot[0], self.terrain.ground(*spot), spot[1])
            self._add_container(len(self.containers) + 1, CONTAINER_MUSHROOM, pos, [(random.choice(pool), 1)])

    def _spawn_zombie_wave(self, count: int) -> list[ZombieEntity]:
        kinds = [AI_ZOMBIE_WANDERING, AI_ZOMBIE_ATT_PLAYER, AI_ZOMBIE_THROW, AI_ZOMBIE_EXPLOSIVE]
        targets = [p for p in self.players.values() if p.fighting_fit and p.physx_state == PHYSX_WALKING]
        humans = [p for p in targets if not p.is_bot]
        spawned: list[ZombieEntity] = []
        for i in range(count):
            spot = None
            prey = random.choice(humans if humans and i % 2 == 0 else targets) if targets else None
            if prey is not None:
                a = random.uniform(0.0, math.tau)
                d = random.uniform(28.0, 60.0)
                spot = self.terrain.random_land(prey.pos[0] + math.cos(a) * d, prey.pos[2] + math.sin(a) * d, 10.0)
            if spot is None:
                spot = self.terrain.random_land(self.zone.outer_center[0], self.zone.outer_center[1], max(30.0, self.zone.outer_radius * 0.9))
            if spot is None:
                continue
            self.next_zombie_id += 1
            boss = i == 0 and self.next_zombie_id > 10_020
            hp = 800 if boss else 120
            z = ZombieEntity(
                ai_id=self.next_zombie_id,
                ai_type=AI_BOSS_TYRANT if boss else random.choice(kinds),
                pos=[spot[0], self.terrain.ground(*spot), spot[1]],
                rot_y=random.uniform(0.0, 360.0),
                hp=hp,
                max_hp=hp,
            )
            self.zombies[z.ai_id] = z
            spawned.append(z)
        return spawned

    def elapsed_s(self) -> int:
        return max(0, int(time.monotonic() - self.created_at))

    def _start_battle_clock(self) -> None:
        if not self.battle_clock_active:
            self.battle_started_at = time.monotonic()
            self.battle_clock_active = True

    def _clock_s(self) -> float:
        if self.room_type != ROOM_BATTLE:
            return max(0.0, time.monotonic() - self.created_at)
        return max(0.0, time.monotonic() - self.battle_started_at) if self.battle_clock_active else 0.0

    def tick_ms(self) -> int:
        return int(self._clock_s() * 1000)

    def tick_50hz(self) -> int:
        return int(round(self._clock_s() * 50.0))

    def alive_count(self) -> int:
        return sum(1 for p in self.players.values() if p.alive)

    def alive_teams(self) -> set[int]:
        return {p.team_id for p in self.players.values() if p.alive}

    def teammates(self, p: Participant) -> list[Participant]:
        team = p.team_id
        return [q for q in self.players.values() if q is not p and q.team_id == team]

    def _sync_vars(self, rep_id: int, *variables: tuple[int, int, int | float | bool]) -> None:
        self._broadcast_rudp(RUDP_VAR_SYNC_PRI_DATA, encode_pri_sync([(rep_id, list(variables))]))

    def sync_hp(self, p: Participant) -> None:
        self._sync_vars(p.rep_id, (REP_UINT16, PRI_CUR_HP, p.hp))

    def _send_inventory(self, p: Participant) -> None:
        peer = self.peers.get(p.user_id)
        if peer is None:
            return
        peer.send_msg(
            RUDP_SYNC_INVENTORY_INFO,
            encode_sync_inventory_res(
                p.player_id,
                [(uid, did, cnt, rtv) for uid, (did, cnt, rtv) in p.inventory.items()],
                p.attachments,
                p.equipments,
                p.item_on_hand,
            ),
        )

    def _broadcast_rudp(self, cmd: int, payload: bytes, *, reliable: bool = True, exclude_aid: int | None = None) -> None:
        for aid, peer in list(self.peers.items()):
            if exclude_aid is not None and aid == exclude_aid:
                continue
            peer.send_msg(cmd, payload, reliable=reliable)

    def _broadcast_rudp_near(
        self,
        cmd: int,
        payload: bytes,
        x: float,
        z: float,
        max_dist: float = 140.0,
        *,
        reliable: bool = True,
    ) -> None:
        r2 = max_dist * max_dist
        for aid, peer in list(self.peers.items()):
            pid = self.aid_to_pid.get(aid)
            hp = self.players.get(pid) if pid is not None else None
            if hp is None or ((hp.pos[0] - x) ** 2 + (hp.pos[2] - z) ** 2) <= r2:
                peer.send_msg(cmd, payload, reliable=reliable)

    def _custom_role(self, account_id: int) -> int:
        if self.custom is None:
            return CUSTOM_ROLE_NONE
        if account_id in self.spectators:
            return CUSTOM_ROLE_SPECTATOR
        return CUSTOM_ROLE_CREATOR if account_id == self.custom.owner_id else CUSTOM_ROLE_PLAYER

    def send_initial_snapshot(self, peer: PeerTransport, account_id: int) -> None:
        with self.lock:
            human = self.players.get(self.aid_to_pid.get(account_id, 0))
            if human is None and account_id not in self.spectators:
                return
            in_battle = self.room_type == ROOM_BATTLE
            if in_battle:
                self._start_battle_clock()
            if human is not None:
                human.joined = True
                human.buffed_weapon = 0
            tick = self.tick_50hz()
            al_start, al_end = self.spec["airline"]
            remaining_ms = max(1, self.waiting_countdown_s - self.elapsed_s()) * 1000
            jm = encode_join_match_res(
                reason=0,
                room_id=self.battle_id if in_battle else self.room_id,
                group_id=self.group_id,
                match_time_s=self.tick_ms() if in_battle else remaining_ms,
                group_mode=self.group_mode,
                server_time_s=tick,
                match_seed=self.match_seed,
                airline_start_offset=0 if (not in_battle or self.spec["is_rush"]) else 500,
                airline_start=al_start,
                airline_end=al_end,
                custom_room_role=self._custom_role(account_id),
                custom_room_type=self.custom.room_type if self.custom else 0,
            )
            peer.send_msg(RUDP_JOIN_MATCH, jm)
            self._send_region_activities(peer)

            others = [p for p in self.players.values() if p is not human and (p.alive or not in_battle)]
            ordered = others if human is None else [human, *others]
            if human is None:
                self._send_spectator_join(peer, account_id, tick)
            self._send_players(peer, ordered, tick)
            self._send_visibility(peer, ordered)
            self._send_attachments(peer, others)
            self._send_active_skills(peer, others)
            if human is not None:
                self._send_team_info(peer, human)
            self._send_replication(peer, ordered)

            gri: list[tuple[int, int, int | float | bool]] = [(REP_UINT8, 0, self.alive_count())]
            if not in_battle:
                rem = min(255, remaining_ms // 1000)
                gri += [(REP_UINT8, 1, rem), (REP_UINT8, 2, rem)]
            peer.send_msg(RUDP_VAR_SYNC_GRI_DATA, encode_gri_sync(gri))
            if human is not None:
                self._send_inventory(human)
            if in_battle:
                self._send_battle_world(peer, account_id, ordered)
            if in_battle and human is None:
                self._send_spectator_state(peer)
            peer.send_msg(RUDP_JOIN_MATCH_FINISHED, b"")
            logging.info(
                "BATTLE %s sent initial snapshot room=%d players=%d vehicles=%d pickups=%d zombies=%d",
                "MATCH" if in_battle else "WAITING",
                self.room_id,
                len(ordered),
                len(self.vehicles),
                len(self.pickups),
                len(self.zombies),
            )

    def _send_spectator_join(self, peer: PeerTransport, account_id: int, tick: int) -> None:
        w = BinWriter()
        w.u64(account_id)
        w.u32(self.spectators[account_id])
        w.u32(tick)
        peer.send_msg(RUDP_SPECTATOR_JOIN, w.bytes())

    def _send_spectator_state(self, peer: PeerTransport) -> None:
        dead = [p for p in self.players.values() if not p.alive]
        if dead:
            w = BinWriter()
            w.i32(len(dead))
            for p in dead:
                w.u32(p.player_id)
                w.string(p.nickname)
                w.string("")
                w.u32(0)
                w.u32(p.kills)
                w.u32(p.team_id)
            peer.send_msg(RUDP_SPECTATOR_REJOIN_DEADPLAYERINFO, w.bytes())
        alive = [p for p in self.players.values() if p.alive]
        w = BinWriter()
        w.i32(len(alive))
        for p in alive:
            counts = self._spectator_counts(p)
            w.u32(p.player_id)
            w.i32(len(counts))
            for count in counts:
                w.i32(count)
        peer.send_msg(RUDP_SPECTATOR_JOIN_ITEM_COUNT_SYNC, w.bytes())

    def _spectator_counts(self, p: Participant) -> list[int]:
        totals = [0] * len(SPECTATOR_ITEM_IDS)
        for data_id, count, _ in p.inventory.values():
            kind = SPECTATOR_ITEM_KIND.get(data_id)
            if kind is not None:
                totals[kind] += count
        return totals

    def _step_spectator_items(self) -> None:
        if not self.spectators or self.elapsed < self.next_item_count_t:
            return
        self.next_item_count_t = self.elapsed + 1.0
        watchers = [peer for aid, peer in self.peers.items() if aid in self.spectators]
        for p in self.players.values():
            counts = self._spectator_counts(p)
            known = self.spectator_items.get(p.player_id, [0] * len(counts))
            self.spectator_items[p.player_id] = counts
            for kind, (before, after) in enumerate(zip(known, counts)):
                if before == after:
                    continue
                w = BinWriter()
                w.u32(p.player_id)
                w.i32(after)
                w.u32(kind)
                for peer in watchers:
                    peer.send_msg(RUDP_SPECTATOR_ITEM_COUNT_SYNC, w.bytes())

    def _viewpoint(self, account_id: int) -> list[float]:
        pid = self.aid_to_pid.get(account_id) or self.observing.get(account_id, 0)
        viewed = self.players.get(pid) or next((p for p in self.players.values() if p.alive), None)
        return viewed.pos if viewed else [self.zone.outer_center[0], 0.0, self.zone.outer_center[1]]

    def _send_players(self, peer: PeerTransport, ordered: list[Participant], tick: int) -> None:
        for p in ordered:
            v = self.vehicles.get(p.vehicle_id)
            pj = encode_player_join_res(
                user_id=p.user_id,
                player_id=p.player_id,
                nickname=p.nickname,
                pos=tuple(p.pos),
                rot=tuple(p.rot),
                is_bot=p.is_bot,
                physx_state=p.physx_state,
                physx_pose=p.physx_pose,
                equipments=p.equipments,
                team_index=p.team_index,
                item_on_hand=p.item_on_hand,
                vehicle_id=p.vehicle_id,
                seat_id=p.seat_id,
                vehicle_data_id=p.vehicle_data_id,
                vehicle_parachute_state=v.parachute_state if v else 0,
                tick_count=tick,
                custom_room_index=p.team_id if self.custom else 0,
                profile=p.profile,
            )
            peer.send_msg(RUDP_PLAYER_JOIN, pj)

    def _send_region_activities(self, peer: PeerTransport) -> None:
        activities = regions.standing_activities(self.spec["map_id"], int(self.room_type == ROOM_BATTLE), time.time())
        if activities:
            peer.send_msg(RUDP_SYNC_REGION_ACTIVITIES, struct.pack(f"<i{len(activities)}i", len(activities), *activities))

    def _send_attachments(self, peer: PeerTransport, others: list[Participant]) -> None:
        carriers = [p for p in others if p.attachments]
        for start in range(0, len(carriers), ATTACHMENT_ROWS_PER_MESSAGE):
            batch = carriers[start:start + ATTACHMENT_ROWS_PER_MESSAGE]
            w = BinWriter()
            w.i32(len(batch))
            for p in batch:
                w.u32(p.player_id)
                w.i32(len(p.attachments))
                for row in p.attachments:
                    for value in row:
                        w.u32(value)
            peer.send_msg(RUDP_SYNC_OTHER_ATTACHMENT_INFO, w.bytes())

    def _send_active_skills(self, peer: PeerTransport, others: list[Participant]) -> None:
        for p in others:
            if p.active_skill and self.elapsed < p.skill_ends_at:
                w = BinWriter()
                w.u32(p.player_id)
                w.u32(p.active_skill)
                w.u32(ACTIVE_SKILL_EFFECTING)
                w.f32(0.0)
                w.f32(0.0)
                peer.send_msg(RUDP_SYNC_ACTIVE_SKILL_STATE, w.bytes())

    def _send_visibility(self, peer: PeerTransport, visible: list[Participant]) -> None:
        mask = 0
        for p in visible:
            mask |= 1 << (p.player_id & 63)
        w = BinWriter()
        w.u64(mask)
        peer.send_msg(RUDP_SYNC_PLAYERS_VISIBILITY, w.bytes())

    def _send_team_info(self, peer: PeerTransport, human: Participant) -> None:
        rows = [
            {
                "user_id": p.user_id,
                "player_id": p.player_id,
                "team_index": p.team_index,
                "nickname": p.nickname,
                "has_player": True,
                "status": 1 if p.alive else 0,
            }
            for p in [human, *self.teammates(human)]
        ]
        peer.send_msg(RUDP_TEAM_INFO, encode_team_info(human.team_id, rows))

    def _send_replication(self, peer: PeerTransport, ordered: list[Participant]) -> None:
        bindings: list[tuple[int, int, int]] = []
        pri_list: list[tuple[int, list[tuple[int, int, int | float | bool]]]] = []
        for p in ordered:
            bindings.append((p.rep_id, TAG_PLAYER, p.player_id))
            pri_list.append(
                (
                    p.rep_id,
                    [
                        (REP_UINT16, PRI_CUR_HP, p.hp),
                        (REP_UINT16, PRI_MAX_HP, p.max_hp),
                        (REP_UINT8, PRI_CUR_EP, min(255, p.ep)),
                        (REP_UINT8, PRI_MAX_EP, min(255, p.max_ep)),
                        (REP_UINT64, PRI_ITEM_ON_HAND, p.inventory.get(p.item_on_hand, (1, 1, 0))[0]),
                        (REP_UINT8, PRI_KILL_COUNT, min(255, p.kills)),
                    ],
                )
            )
        for v in self.vehicles.values():
            bindings.append((v.rep_id, TAG_VEHICLE, v.vehicle_id))
            variables: list[tuple[int, int, int | float | bool]] = [
                (REP_UINT16, VPRI_CUR_HP, v.hp),
                (REP_UINT16, VPRI_MAX_HP, v.max_hp),
                (REP_BOOL, VPRI_IS_STABLE, True),
            ]
            if v.parachute_state:
                variables.append((REP_UINT8, VPRI_PARACHUTE_STATE, v.parachute_state))
            pri_list.append((v.rep_id, variables))
        for i in range(0, len(bindings), 25):
            peer.send_msg(RUDP_BIND_PRI, encode_bind_pri_res(bindings[i:i + 25]))
        for i in range(0, len(pri_list), 20):
            peer.send_msg(RUDP_VAR_SYNC_PRI_DATA, encode_pri_sync(pri_list[i:i + 20]))

    def _send_battle_world(self, peer: PeerTransport, account_id: int, ordered: list[Participant]) -> None:
        rows = [
            (v.vehicle_id, v.data_id, tuple(v.pos), v.quat, v.is_dead, list(v.seats.items()))
            for v in self.vehicles.values()
        ]
        for i in range(0, len(rows), 20):
            peer.send_msg(RUDP_INIT_VEHICLE_STATE, encode_init_vehicles(rows[i:i + 20]))
        self._send_car_kits(peer)
        peer.send_server_time(self.tick_50hz(), reliable=True)
        peer.send_msg(RUDP_SAFE_ZONE_CHANGE, encode_safe_zone_span(self.zone.span()))
        if self.danger is not None:
            peer.send_msg(RUDP_BOMB, self._encode_danger(self.danger))
        for wall in self.icewalls.values():
            peer.send_msg(RUDP_ADD_ICEWALL, self._encode_icewall(wall))
        for mine in self.landmines.values():
            peer.send_msg(RUDP_LANDMINE_ADD, self._encode_landmine(mine))
        self._send_landed_airdrops(peer)
        self._send_loadout_world(peer)

        self.loot_queues[account_id] = list(self.containers)
        self._sort_loot_queue(account_id)
        self._stream_loot(account_id, peer, 20)

        if self.pets:
            pw = BinWriter()
            pw.i32(len(self.pets))
            for pet in self.pets.values():
                pw.u32(pet.pet_id)
                pw.u32(pet.data_id)
                pw.u32(pet.owner_id)
                pw.u8(pet.level)
                pw.string(pet.name)
            peer.send_msg(RUDP_PET_CREATE_BATCH, pw.bytes())

        z_rows = [
            (z.ai_id, tuple(z.pos), z.facing, z.ai_type, PHYSX_WALKING, 99)
            for z in self.zombies.values() if z.alive
        ]
        if z_rows:
            peer.send_msg(RUDP_AI_CREATE_BATCH, encode_ai_create_batch(z_rows))
            aw = BinWriter()
            aw.u8(len(self.players))
            aw.u8(len(z_rows))
            peer.send_msg(RUDP_NOTIFY_AI_INFO, aw.bytes())

    def _sort_loot_queue(self, account_id: int) -> None:
        x, _, z = self._viewpoint(account_id)
        self.loot_queues[account_id].sort(
            key=lambda cid: -((self.containers[cid][1][0] - x) ** 2 + (self.containers[cid][1][2] - z) ** 2)
        )

    def _stream_loot(self, account_id: int, peer: PeerTransport, packets: int) -> None:
        queue = self.loot_queues.get(account_id)
        while queue and packets > 0:
            batch = []
            size = 4
            while queue and size < 760:
                cid = queue.pop()
                container_type, pos, uids = self.containers[cid]
                items = [self.pickups[u] for u in uids if u in self.pickups]
                if not items:
                    continue
                rows = [(it.unique_id, it.data_id, it.count, cid, it.runtime_value, it.bounty_owner) for it in items]
                batch.append((cid, container_type, False, pos, rows))
                size += 24 + 20 * len(rows)
            if batch:
                peer.send_msg(RUDP_UPDATE_PICKUPLIST, encode_update_pickup_list(batch))
                packets -= 1


    def handle_packet(self, peer: PeerTransport, pkt: UDPPacket) -> None:
        with self.lock:
            if self.ended:
                return
            if pkt.cmd == UDP_CMD_LONGTIMENOSEE:
                peer.clock.reset()
                peer.send_server_time(self.tick_50hz())
                return
            if pkt.cmd == RUDP_JOIN_MATCH:
                self._on_c2s_join_match(peer, pkt.data)
                return
            human = self.players.get(self.aid_to_pid.get(peer.account_id, 0))
            if self.peers.get(peer.account_id) is not peer:
                return
            if peer.account_id in self.spectators:
                self._dispatch_spectator_cmd(peer, pkt.cmd, pkt.data)
            elif human is not None and not human.is_bot:
                self._dispatch_gameplay_cmd(peer, human, pkt.cmd, pkt.data)

    def _dispatch_spectator_cmd(self, peer: PeerTransport, cmd: int, data: bytes) -> None:
        r = BinReader(data)
        if cmd == RUDP_SWITCH_OBSERVE and data:
            self._observe_step(peer, None, r.bool())
        elif cmd == RUDP_SWITCH_CERTAIN_OBSERVE and len(data) >= 4:
            self._observe(peer, None, r.u32())
        elif cmd == RUDP_PLAYER_QUIT_REQ:
            self._reply_quit(peer, r)
            self._quit_spectator(peer.account_id)
        elif cmd == UDP_SYNC_SERVER_TIME and len(data) >= 4:
            peer.on_time_echo(r.u32())
        elif cmd == RUDP_OBSERVER_LIKE and len(data) >= 4:
            self._like(r.u32())

    def _quit_spectator(self, account_id: int) -> None:
        self.peers.pop(account_id, None)
        self.loot_queues.pop(account_id, None)
        self.observing.pop(account_id, None)
        self.server.forget_account(self, account_id)
        if not self.ended and not self.peers:
            self.close()

    def drop_peer(self, peer: PeerTransport) -> None:
        with self.lock:
            if self.peers.get(peer.account_id) is peer:
                del self.peers[peer.account_id]

    def _on_c2s_join_match(self, peer: PeerTransport, data: bytes) -> None:
        r = BinReader(data)
        user_id = r.u64()
        if user_id not in self.aid_to_pid and user_id not in self.spectators:
            if len(self.humans) != 1 or self.custom is not None:
                logging.warning("UDP JoinMatch_Req from unknown account=%d room=%d", user_id, self.room_id)
                return
            self.aid_to_pid[user_id] = self.human_player_id
            self.players[self.human_player_id].user_id = user_id
        peer.account_id = user_id
        self.peers[user_id] = peer
        logging.info(
            "UDP JoinMatch_Req account=%d room=%d map=%d mode=%d",
            user_id, self.room_id, self.map_id, self.game_mode,
        )
        self.send_initial_snapshot(peer, user_id)

    def _dispatch_gameplay_cmd(self, peer: PeerTransport, human: Participant, cmd: int, data: bytes) -> None:
        handler = GAMEPLAY_HANDLERS.get(cmd)
        if handler is None:
            return
        name, min_len, needs_battle = handler
        if len(data) < min_len or (needs_battle and (self.room_type != ROOM_BATTLE or not human.alive)):
            return
        getattr(self, name)(peer, human, BinReader(data))

    def _on_player_state(self, peer: PeerTransport, human: Participant, r: BinReader) -> None:
        r.u32()
        pos = r.vec3_pos()
        rot = r.vec3()
        r.vec2()
        vel = r.vec3()
        state = r.u8()
        pose = r.u8()
        aim = r.vec3()
        if r.remaining() >= 5:
            r.u8()
            if peer.clock.observe(time.monotonic(), r.u32()):
                peer.send_server_time(self.tick_50hz())
        if not human.alive:
            return
        travelled = math.hypot(pos[0] - human.pos[0], pos[2] - human.pos[2])
        fallen, cap = self._track_fall(human, pos[1], state)
        human.pos = list(pos)
        human.rot = list(rot)
        human.vel = list(vel)
        human.physx_state = state
        human.physx_pose = pose
        human.aim_xz = aim[1]
        if travelled < 80.0 and self.room_type == ROOM_BATTLE and state != PHYSX_ONBOARD:
            human.moving_distance += travelled
            human.tally.add(tally.MOVE, travelled)
            if human.vehicle_id:
                human.tally.add(tally.MOVE_CAR, travelled)
            elif state in MOVE_CONDITIONS:
                human.tally.add(MOVE_CONDITIONS[state], travelled)
        damage = min(cap, int((fallen - HIGH_FALL_HEIGHT) * FALL_DAMAGE_PER_METRE))
        if damage > 0 and self.room_type == ROOM_BATTLE and not self.ended:
            self._apply_damage(None, human, damage, 0, HIT_NONE)

    def _track_fall(self, human: Participant, y: float, state: int) -> tuple[float, int]:
        if state == PHYSX_FALLING:
            if human.fall_from is None and human.physx_state in (PHYSX_WALKING, PHYSX_ONSTROP):
                human.fall_from = human.pos[1]
                human.fall_cap = STROP_FALL_DAMAGE_MAX if human.physx_state == PHYSX_ONSTROP else human.max_hp
            if human.fall_from is not None:
                human.fall_from = max(human.fall_from, y)
            return 0.0, 0
        start, human.fall_from = human.fall_from, None
        if start is None or state != PHYSX_WALKING:
            return 0.0, 0
        return start - y, human.fall_cap

    def _on_time_echo(self, peer: PeerTransport, human: Participant, r: BinReader) -> None:
        peer.on_time_echo(r.u32())

    def _on_start_fire(self, peer: PeerTransport, human: Participant, r: BinReader) -> None:
        human.firing = True
        self._broadcast_rudp(RUDP_START_FIRE, self._write_fire(human.player_id, 1), exclude_aid=human.user_id)
        if self.room_type == ROOM_BATTLE:
            bot_ai.hear_shot(self, human)

    def _on_stop_fire(self, peer: PeerTransport, human: Participant, r: BinReader) -> None:
        r.u32()
        uid = r.u32()
        ammo = r.u8()
        human.firing = False
        if uid in human.inventory:
            did, cnt, _ = human.inventory[uid]
            human.inventory[uid] = (did, cnt, ammo)
        self._broadcast_rudp(RUDP_STOP_FIRE, self._write_stop_fire(human.player_id, ammo), exclude_aid=human.user_id)

    def _on_take_damage(self, peer: PeerTransport, human: Participant, r: BinReader) -> None:
        target_id = r.u32()
        dmg = r.u16()
        r.u32()
        weapon_did = r.i32()
        hit_part = r.u8()
        if human.buffed_weapon and human.inventory.get(human.buffed_weapon, (0,))[0] == weapon_did:
            dmg = int(dmg * (1.0 + human.skin_buffs[weapon_did].damage_bonus))
        target = self.players.get(target_id)
        if target is not None:
            if target is not human:
                self._apply_damage(human, target, dmg, weapon_did, hit_part, client_hit=True)
        elif target_id in self.zombies:
            self._damage_zombie(self.zombies[target_id], dmg, human, weapon_did, hit_part)
        elif target_id in self.icewalls:
            self.damage_icewall(target_id, dmg)
        elif target_id in self.landmines:
            self._damage_landmine(self.landmines[target_id], dmg)
        elif target_id in self.vehicles:
            self._show_damage(peer, human.player_id, target_id, dmg, HIT_VEHICLE, weapon_did)
            self.damage_vehicle(self.vehicles[target_id], dmg, human, weapon_did)
        elif self.drone is not None and target_id == self.drone.drone_id:
            self._show_damage(peer, human.player_id, target_id, dmg, HIT_UAV, weapon_did)
            self._damage_drone(self.drone, dmg, human)

    def _on_drum_damage(self, peer: PeerTransport, human: Participant, r: BinReader) -> None:
        drum_id = r.u32()
        dmg = r.u16()
        r.u32()
        weapon_did = r.i32()
        r.u8()
        r.u32()
        r.vec3_pos()
        pos = r.vec3_pos()
        left = self.drum_hp.get(drum_id, OIL_DRUM_HP)
        if left <= 0:
            return
        self.drum_hp[drum_id] = left - dmg
        if left > dmg:
            return
        w = BinWriter()
        w.u32(drum_id)
        self._broadcast_rudp(RUDP_OILDRUMS_BROKEN, w.bytes())
        if self._within_reach(human, pos, 400.0):
            self.blast_cause = tally.KILL_OILDRUM
            self.blast(pos, *OIL_DRUM_BLAST, human, weapon_did)
            self.blast_cause = 0

    def _within_reach(self, human: Participant, pos, reach: float) -> bool:
        if human.vehicle_id:
            reach += 12.0
        return math.hypot(human.pos[0] - pos[0], human.pos[2] - pos[2]) <= reach and abs(human.pos[1] - pos[1]) <= 6.0

    def _on_pickup(self, peer: PeerTransport, human: Participant, r: BinReader) -> None:
        r.u32()
        it = self.pickups.get(r.u32())
        if it is None or not human.fighting_fit or not self._within_reach(human, it.pos, 8.0):
            return
        if it.data_id in MUSHROOM_ENERGY:
            if self.pick_up(human, it):
                self._eat_mushroom(human, it.data_id)
            return
        slot = self._choose_pickup_slot(human, it.data_id)
        if slot is None and not self._has_bag_room(human, it.data_id, it.count):
            return
        if not self.pick_up(human, it):
            return
        if slot is None:
            self._send_item(human, self._stack_item(human, it))
            return
        replaced = human.worn_uid(slot)
        human.inventory[it.unique_id] = (it.data_id, it.count, it.runtime_value)
        self._send_item(human, it.unique_id)
        self._equip_item(human, slot, it.unique_id, it.data_id, it.runtime_value)
        if human.inventory.get(replaced, (1,))[0] != 1:
            self._put_down(peer, human, replaced)

    def _send_item(self, human: Participant, uid: int) -> None:
        peer = self.peers.get(human.user_id)
        if peer is None:
            return
        did, count, rtv = human.inventory[uid]
        pw = BinWriter()
        pw.u32(human.player_id)
        pw.u32(uid)
        pw.u32(did)
        pw.u32(count)
        pw.u32(rtv)
        peer.send_msg(RUDP_PICKUP_INVENTORY, pw.bytes())

    def _choose_pickup_slot(self, human: Participant, data_id: int) -> int | None:
        slot = ARMOR_SLOTS.get(data_id) or self.auto_equip_slot(human, data_id)
        if slot is not None or data_id not in WEAPON_META or data_id == 1:
            return slot
        if data_id in SIDEARMS:
            return SLOT_WEAPON_S1
        if data_id in MELEE_WEAPONS:
            return SLOT_WEAPON_M1
        held = next((s for s, _, u in human.equipments if u == human.item_on_hand), SLOT_WEAPON_P1)
        return held if held in (SLOT_WEAPON_P1, SLOT_WEAPON_P2) else SLOT_WEAPON_P1

    def _has_bag_room(self, human: Participant, data_id: int, count: int) -> bool:
        weight = _item_weight(data_id)
        if weight <= 0 or self.spec["is_speed"]:
            return True
        capacity = 150 + BAG_EXTRA_CAPACITY.get(human.equipped(SLOT_BAG), 0)
        carried = sum(_item_weight(d) * c for d, c, _ in human.inventory.values())
        return carried + weight * count <= capacity

    def _put_down(self, peer: PeerTransport, human: Participant, uid: int) -> None:
        self._detach_all(peer, human, uid)
        did, count, value = human.inventory.pop(uid)
        self._confirm_left(peer, uid, 0)
        self._place_drop(PickupItem(uid, did, count, tuple(human.pos), runtime_value=max(0, value)))

    def _confirm_left(self, peer: PeerTransport, uid: int, left: int, reason: int = DROP_BY_USER) -> None:
        dw = BinWriter()
        dw.u32(uid)
        dw.u32(left)
        dw.u8(reason)
        peer.send_msg(RUDP_DROP_INVENTORY, dw.bytes())

    def _detach_all(self, peer: PeerTransport, human: Participant, weapon_uid: int) -> None:
        for entry in [a for a in human.attachments if a[3] == weapon_uid]:
            uid, did, count, _owner_uid = entry
            human.attachments.remove(entry)
            self._broadcast_attachment(human, weapon_uid, (did, uid), (0, 0), False, False)
            if self._has_bag_room(human, did, count):
                human.inventory[uid] = (did, count, 0)
            else:
                self._confirm_left(peer, uid, 0, DROP_BAG_IS_FULL)
                self._place_drop(PickupItem(uid, did, count, tuple(human.pos)))

    def _on_drop(self, peer: PeerTransport, human: Participant, r: BinReader) -> None:
        uid = r.u32()
        count = r.u32()
        if uid not in human.inventory:
            return
        did, held, rtv = human.inventory[uid]
        count = min(count, held)
        if did == 1 or did in loadouts.UNDROPPABLE or count <= 0:
            return
        if count >= held:
            slot = human.slot_of(uid)
            if slot is not None:
                self._clear_slot(human, slot)
            self._put_down(peer, human, uid)
            if slot is not None:
                self._refill_button(human, slot)
            return
        human.inventory[uid] = (did, held - count, rtv)
        self._confirm_left(peer, uid, held - count)
        self._place_drop(PickupItem(self._alloc_uid(), did, count, tuple(human.pos), runtime_value=rtv))

    def _on_equip(self, peer: PeerTransport, human: Participant, r: BinReader) -> None:
        slot = r.u8()
        uid = r.u32()
        did, _count, value = human.inventory.get(uid, (0, 0, 0))
        source = human.slot_of(uid)
        if slot not in self._slots_for(did) or source == slot:
            return
        displaced = human.worn_uid(slot)
        if source is not None:
            human.equipments = [e for e in human.equipments if e[2] != uid]
        self._equip_item(human, slot, uid, did, value)
        if source is None:
            return
        if displaced:
            moved, _count, value = human.inventory[displaced]
            self._equip_item(human, source, displaced, moved, value)
        else:
            self._announce_equipment(human, source, uid, 0, did, 0)

    def _slots_for(self, data_id: int) -> tuple[int, ...]:
        slot = ARMOR_SLOTS.get(data_id, BUTTON_SLOTS.get(data_id))
        if slot is not None:
            return (slot,)
        if data_id not in WEAPON_META:
            return ()
        if data_id in SIDEARMS:
            return (SLOT_WEAPON_S1,)
        if data_id in BARE_HANDS:
            return (SLOT_WEAPON_M1,)
        return (SLOT_WEAPON_P1, SLOT_WEAPON_P2)

    def _on_unequip(self, peer: PeerTransport, human: Participant, r: BinReader) -> None:
        self._clear_slot(human, r.u8())

    def _clear_slot(self, p: Participant, slot: int) -> None:
        uid, did = p.worn_uid(slot), p.equipped(slot)
        if did <= 1:
            return
        if slot == SLOT_WEAPON_M1:
            fists = next((u for u, (d, _, _) in p.inventory.items() if d == 1), 0)
            if fists:
                self._equip_item(p, slot, fists, 1, 0)
                return
        self._keep_durability(p, slot)
        p.equipments = [e for e in p.equipments if e[0] != slot]
        self._announce_equipment(p, slot, uid, 0, did, 0)
        if slot == SLOT_VEST:
            p.vest_durability = 0
        elif slot == SLOT_HELMET:
            p.helmet_durability = 0
        if p.item_on_hand == uid:
            self.hold_item(p, next((p.worn_uid(s) for s in WEAPON_SLOTS if p.worn_uid(s)), uid))

    def _keep_durability(self, p: Participant, slot: int) -> None:
        left = {SLOT_VEST: p.vest_durability, SLOT_HELMET: p.helmet_durability}.get(slot)
        uid = p.worn_uid(slot)
        if left is not None and uid in p.inventory:
            did, count, _value = p.inventory[uid]
            p.inventory[uid] = (did, count, left)

    def _announce_equipment(self, p: Participant, slot: int, old_uid: int, uid: int, data_id: int, value: int) -> None:
        ew = BinWriter()
        ew.u32(p.player_id)
        ew.u8(slot)
        ew.u32(old_uid)
        ew.u32(uid)
        ew.u32(data_id)
        ew.u32(value)
        self._broadcast_rudp(RUDP_EQUIPMENT_CHANGED, ew.bytes())

    def _on_change_hand(self, peer: PeerTransport, human: Participant, r: BinReader) -> None:
        r.u32()
        self.hold_item(human, r.u32())

    def _spend(self, peer: PeerTransport, human: Participant, uid: int, count: int = 1, *, counted_by_client: bool = False) -> None:
        did, held, value = human.inventory[uid]
        left = max(0, held - count)
        if left:
            human.inventory[uid] = (did, left, value)
            if not counted_by_client:
                self._confirm_left(peer, uid, left)
            return
        slot = human.slot_of(uid)
        if slot is not None:
            self._clear_slot(human, slot)
        del human.inventory[uid]
        self._confirm_left(peer, uid, 0)
        if slot is not None:
            self._refill_button(human, slot)

    def _refill_button(self, human: Participant, slot: int) -> None:
        spare = next(((u, d, value) for u, (d, _, value) in human.inventory.items() if BUTTON_SLOTS.get(d) == slot), None)
        if spare is not None:
            uid, did, value = spare
            self._equip_item(human, slot, uid, did, value)

    def _on_try_use(self, peer: PeerTransport, human: Participant, r: BinReader) -> None:
        uid = r.u32()
        r.u32()
        did = human.inventory.get(uid, (0, 0, 0))[0]
        self._broadcast_try_use(human, did, r.u32())
        if did in HEAL_AMOUNTS:
            self._broadcast_action(human, ACTION_START, ACTION_USE_MEDKIT, HEAL_PREPARE_MS.get(did, 0), exclude_self=True)

    def _broadcast_action(self, p: Participant, state: int, kind: int, duration_ms: int, *, exclude_self: bool = False) -> None:
        w = BinWriter()
        w.u32(p.player_id)
        w.u32(state)
        w.u32(kind)
        w.u32(duration_ms)
        self._broadcast_rudp(RUDP_PLAYER_DO_ACTION, w.bytes(), exclude_aid=p.user_id if exclude_self else None)

    def _broadcast_try_use(self, p: Participant, data_id: int, tick: int) -> None:
        uw = BinWriter()
        uw.u32(p.player_id)
        uw.u32(data_id)
        uw.u32(tick)
        self._broadcast_rudp(RUDP_TRYUSE_INVENTORY, uw.bytes())

    def _broadcast_cancel_use(self, p: Participant, data_id: int) -> None:
        cw = BinWriter()
        cw.u32(p.player_id)
        cw.u32(data_id)
        self._broadcast_rudp(RUDP_CANCELUSE_INVENTORY, cw.bytes())

    def _on_cancel_use(self, peer: PeerTransport, human: Participant, r: BinReader) -> None:
        did = human.inventory.get(r.u32(), (0, 0, 0))[0]
        self._broadcast_cancel_use(human, did)
        if did in HEAL_AMOUNTS:
            self._broadcast_action(human, ACTION_CANCEL, ACTION_USE_MEDKIT, 0, exclude_self=True)

    def _on_use(self, peer: PeerTransport, human: Participant, r: BinReader) -> None:
        uid = r.u32()
        count = max(1, r.u32())
        if uid not in human.inventory:
            return
        did = human.inventory[uid][0]
        if did in loadouts.SURVIVAL_ITEMS:
            self._use_loadout(peer, human, uid)
            return
        if did in HEAL_AMOUNTS:
            self.heal(human, HEAL_AMOUNTS[did])
        elif did == ARMOR_UPGRADE_KIT:
            if not self._upgrade_vest(human):
                return
        elif did == LANDMINE:
            if not human.fighting_fit or human.vehicle_id:
                return
            self._add_landmine(human, tuple(human.pos))
            self._spend(peer, human, uid)
            return
        if did in HEAL_AMOUNTS:
            human.tally.add(tally.HP_PACK)
        elif did == ARMOR_UPGRADE_KIT:
            human.tally.add(tally.ITEM_COLLECT, 1, did)
        self._spend(peer, human, uid, count, counted_by_client=True)
        if did in HEAL_AMOUNTS:
            self._broadcast_action(human, ACTION_END, ACTION_USE_MEDKIT, 0)
        if did not in AMMO_IDS:
            self._broadcast_cancel_use(human, did)

    def _use_loadout(self, peer: PeerTransport, human: Participant, uid: int) -> None:
        did = human.inventory[uid][0]
        effect = {
            loadouts.BONFIRE: self._light_bonfire,
            loadouts.RESUPPLY_MAP: self._mark_treasure,
            loadouts.BOUNTY_TOKEN: self._claim_bounty,
        }.get(did)
        if effect is not None and self._is_charged(human, uid) and effect(human):
            self._spend_loadout(peer, human, uid)

    def _spend_loadout(self, peer: PeerTransport, human: Participant, uid: int) -> None:
        human.tally.add(tally.LOADOUT, 1, loadouts.SURVIVAL_ITEMS[human.inventory[uid][0]])
        self._spend(peer, human, uid)

    def _is_charged(self, human: Participant, uid: int) -> bool:
        did, _count, value = human.inventory[uid]
        charge = loadouts.CHARGES.get(did)
        return charge is None or value >= charge.full

    def _add_charge(self, human: Participant, *, seconds: int = 0, damage: int = 0, kills: int = 0) -> None:
        peer = self.peers.get(human.user_id)
        for uid, (did, count, value) in list(human.inventory.items()):
            charge = loadouts.CHARGES.get(did)
            if charge is None or value >= charge.full:
                continue
            charged = min(charge.full, value + charge.gain(seconds, damage, kills))
            if charged == value:
                continue
            human.inventory[uid] = (did, count, charged)
            if peer is not None:
                w = BinWriter()
                w.u32(human.player_id)
                w.u32(uid)
                w.u32(did)
                w.u32(charged)
                peer.send_msg(RUDP_LOADOUT_SYNCRUNTIMEVALUE, w.bytes())

    def _step_loadouts(self) -> None:
        if self.elapsed >= self.next_charge_t:
            self.next_charge_t += 1.0
            for human in self.players.values():
                if human.alive and not human.is_bot:
                    self._add_charge(human, seconds=1)
        for fire in list(self.bonfires.values()):
            if self.elapsed >= fire.next_heal_t:
                fire.next_heal_t += 1.0
                self._warm_team(fire)
            if self.elapsed >= fire.ends_at:
                del self.bonfires[fire.fire_id]
                self._broadcast_rudp(RUDP_LOADOUT_CAMPFIRE_SYNCSTATE, self._encode_bonfire(fire, True))

    def _step_weapon_buffs(self) -> None:
        for human in self.players.values():
            if not human.skin_buffs or not human.alive:
                continue
            weapon_did = human.inventory.get(human.item_on_hand, (0,))[0]
            buff = human.skin_buffs.get(weapon_did)
            main_weapons = sum(slot in (SLOT_WEAPON_P1, SLOT_WEAPON_P2) for slot, _, _ in human.equipments)
            holds = buff is not None and buff.holds(human.physx_pose == POSE_CROUCHING, main_weapons)
            wanted = human.item_on_hand if holds else 0
            if wanted == human.buffed_weapon:
                continue
            for weapon_uid, active in ((human.buffed_weapon, False), (wanted, True)):
                if weapon_uid:
                    self._send_weapon_buff(human, weapon_uid, active)
            human.buffed_weapon = wanted

    def _send_weapon_buff(self, human: Participant, weapon_uid: int, active: bool) -> None:
        peer = self.peers.get(human.user_id)
        buff = human.skin_buffs.get(human.inventory.get(weapon_uid, (0,))[0])
        if peer is not None and buff is not None:
            w = BinWriter()
            w.u32(human.player_id)
            w.u32(weapon_uid)
            w.u32(buff.behavior)
            w.bool(active)
            peer.send_msg(RUDP_UPDATE_BUFFBEHAVIOR, w.bytes())

    def _step_poison(self) -> None:
        for target in list(self.players.values()):
            if not target.poison_ticks or self.elapsed < target.next_poison_t:
                continue
            target.poison_ticks -= 1
            target.next_poison_t += 1.0
            self._apply_damage(self.players.get(target.poisoned_by), target, POISON_DAMAGE, CROSSBOW, HIT_NONE)
            if self.ended:
                return

    def _step_drone(self, dt: float) -> None:
        if self.spec["game_mode"] != GAMEMODE_BATTLEROYALE:
            return
        if self.drone is None:
            if self.elapsed >= self.next_drone_t:
                self._launch_drone()
            return
        drone = self.drone
        if self.elapsed >= drone.leaves_at:
            self._remove_drone(drone, drones.LEFT)
            return
        if drone.fly(self.terrain.ground(drone.pos[0], drone.pos[2]), dt):
            drone.goal = self._drone_goal() or drone.goal
        if self.elapsed >= drone.next_sync_t:
            drone.next_sync_t = self.elapsed + drones.SYNC_INTERVAL_S
            self._broadcast_rudp(UDP_UAV_STATE_SYNC, self._encode_drone(drone), reliable=False)
        if self.elapsed >= drone.next_reveal_t:
            drone.next_reveal_t = self.elapsed + drones.REVEAL_INTERVAL_S
            self._reveal_players(drone)

    def _drone_goal(self) -> tuple[float, float] | None:
        reach = min(drones.ROUTE_RADIUS, self.zone.outer_radius)
        return self.terrain.random_land(self.zone.outer_center[0], self.zone.outer_center[1], reach)

    def _launch_drone(self) -> None:
        start, goal = self._drone_goal(), self._drone_goal()
        self.next_drone_t = self.elapsed + drones.FLIGHT_S + drones.PAUSE_S
        if start is None or goal is None:
            return
        self.drone = drones.Drone(
            drone_id=self._alloc_uid(),
            pos=[start[0], self.terrain.ground(*start) + drones.ALTITUDE, start[1]],
            goal=goal,
            leaves_at=self.elapsed + drones.FLIGHT_S,
            next_reveal_t=self.elapsed + drones.REVEAL_INTERVAL_S,
        )

    def _encode_drone(self, drone: drones.Drone) -> bytes:
        w = BinWriter()
        w.u32(drone.drone_id)
        w.u8(0)
        w.vec3_pos(*drone.pos)
        w.u32(self.tick_50hz())
        return w.bytes()

    def _reveal_players(self, drone: drones.Drone) -> None:
        seen = [p for p in self.players.values() if p.alive and p.physx_state not in AIRBORNE_STATES and drone.sees(p.pos)]
        if not seen:
            return
        w = BinWriter()
        w.i32(len(seen))
        for p in seen:
            w.u32(p.player_id)
            w.vec3_pos(*p.pos)
        self._broadcast_rudp_near(RUDP_UAV_REVEAL_PLAYERS, w.bytes(), drone.pos[0], drone.pos[2], drones.RADAR_RANGE)

    def _damage_drone(self, drone: drones.Drone, dmg: int, attacker: Participant) -> None:
        drone.hp -= dmg
        if drone.hp <= 0:
            attacker.tally.add(tally.KILL_UAV)
            self._remove_drone(drone, drones.SHOT_DOWN)

    def _remove_drone(self, drone: drones.Drone, reason: int) -> None:
        self.drone = None
        self._broadcast_rudp(RUDP_UAV_DEAD, struct.pack("<IB", drone.drone_id, reason))

    def _light_bonfire(self, human: Participant) -> bool:
        if not human.fighting_fit or human.vehicle_id or human.physx_state in AIRBORNE_STATES or human.physx_state == PHYSX_SWIMMING:
            return False
        fire = loadouts.Bonfire(
            self._alloc_uid(), human.player_id, human.team_id, tuple(human.pos),
            self.elapsed + loadouts.Bonfire.DURATION_S, self.elapsed + 1.0,
        )
        self.bonfires[fire.fire_id] = fire
        self._broadcast_rudp(RUDP_LOADOUT_CAMPFIRE_SYNCSTATE, self._encode_bonfire(fire, False))
        return True

    def _warm_team(self, fire: loadouts.Bonfire) -> None:
        for p in self.players.values():
            if not p.alive or p.team_id != fire.team_id or math.dist(p.pos, fire.pos) > fire.RADIUS:
                continue
            p.hp = min(p.max_hp, p.hp + fire.HEALTH)
            if not p.knocked:
                p.ep = min(p.max_ep, p.ep + (fire.OWNER_ENERGY if p.player_id == fire.owner_id else fire.TEAM_ENERGY))
            self._sync_vars(p.rep_id, (REP_UINT16, PRI_CUR_HP, p.hp), (REP_UINT8, PRI_CUR_EP, min(255, p.ep)))

    def _encode_bonfire(self, fire: loadouts.Bonfire, burnt_out: bool) -> bytes:
        w = BinWriter()
        w.string(fire.name)
        w.f32(fire.RADIUS)
        w.vec3_pos(*fire.pos)
        w.u32(fire.owner_id)
        w.bool(burnt_out)
        w.u8(0)
        return w.bytes()

    def _mark_treasure(self, human: Participant) -> bool:
        spot = self._airdrop_spot() if human.physx_state == PHYSX_ONBOARD else None
        if spot is None:
            return False
        pos = (spot[0], self.terrain.ground(*spot), spot[1])
        treasure = loadouts.Treasure(self._alloc_uid(), human.player_id, pos)
        self.treasures[treasure.treasure_id] = treasure
        self._broadcast_rudp(RUDP_LOADOUT_TREASURE_SYNCSTATE, self._encode_treasure(treasure))
        return True

    def _on_dig_treasure(self, peer: PeerTransport, human: Participant, r: BinReader) -> None:
        treasure = self.treasures.get(r.u32())
        if treasure is None or treasure.dug or treasure.owner_id != human.player_id:
            return
        if not human.fighting_fit or not self._within_reach(human, treasure.pos, 8.0):
            return
        treasure.dug = True
        human.tally.add(tally.TREASURE)
        self._broadcast_rudp(RUDP_LOADOUT_TREASURE_SYNCSTATE, self._encode_treasure(treasure))
        self._drop_container(CONTAINER_TREASURE, treasure.pos, self.cfg.loot.resupply())

    def _encode_treasure(self, treasure: loadouts.Treasure) -> bytes:
        w = BinWriter()
        w.u32(treasure.treasure_id)
        w.u32(treasure.owner_id)
        w.vec3_pos(*treasure.pos)
        w.bool(treasure.dug)
        return w.bytes()

    def _claim_bounty(self, human: Participant) -> bool:
        if human.physx_state != PHYSX_ONBOARD or human.bounty:
            return False
        human.bounty = True
        return True

    def _send_loadout_world(self, peer: PeerTransport) -> None:
        for cmd, rows in (
            (RUDP_LOADOUT_CAMPFIRE_REENTERSYNC, [self._encode_bonfire(fire, False) for fire in self.bonfires.values()]),
            (RUDP_LOADOUT_TREASURE_REENTERSYNC, [self._encode_treasure(treasure) for treasure in self.treasures.values()]),
        ):
            if rows:
                w = BinWriter()
                w.i32(len(rows))
                peer.send_msg(cmd, w.bytes() + b"".join(rows))

    def _upgrade_vest(self, p: Participant) -> bool:
        worn = next(((d, u) for s, d, u in p.equipments if s == SLOT_VEST), None)
        better = VEST_UPGRADES.get(worn[0]) if worn else None
        if better is None:
            return False
        durability = EQUIPMENT_DURABILITY[better]
        uid = self._alloc_uid()
        p.inventory.pop(worn[1], None)
        p.inventory[uid] = (better, 1, durability)
        self._send_item(p, uid)
        self._equip_item(p, SLOT_VEST, uid, better, durability)
        peer = self.peers.get(p.user_id)
        if peer is not None:
            self._confirm_left(peer, worn[1], 0)
        return True

    def _on_start_reload(self, peer: PeerTransport, human: Participant, r: BinReader) -> None:
        r.u32()
        rw = BinWriter()
        rw.u32(human.player_id)
        rw.f32(r.f32())
        self._broadcast_rudp(RUDP_START_RELOAD, rw.bytes(), exclude_aid=human.user_id)

    def _on_stop_reload(self, peer: PeerTransport, human: Participant, r: BinReader) -> None:
        r.u32()
        reported = r.i32()
        uid = r.u32()
        if uid not in human.inventory:
            return
        did, cnt, _clip = human.inventory[uid]
        base_clip = WEAPON_META.get(did, ("gun", 30, 0, 25))[1]
        clip = min(MAX_CLIP, reported) if reported > 0 else base_clip
        human.inventory[uid] = (did, cnt, clip)
        sr = BinWriter()
        sr.u32(human.player_id)
        sr.i32(clip)
        self._broadcast_rudp(RUDP_STOP_RELOAD, sr.bytes(), exclude_aid=human.user_id)

    def _broadcast_attachment(
        self, human: Participant, weapon_uid: int, old: tuple[int, int], new: tuple[int, int], thermal: bool, switched: bool
    ) -> None:
        aw = BinWriter()
        aw.u32(human.player_id)
        aw.u8(_attachment_slot(new[0] or old[0]))
        aw.u32(weapon_uid)
        for did, uid in (old, new):
            aw.u32(did)
            aw.u32(uid)
        aw.bool(thermal)
        aw.bool(switched)
        self._broadcast_rudp(RUDP_ATTACHMENT_CHANGED, aw.bytes())

    def _attached(self, human: Participant, weapon_uid: int, slot: int) -> tuple[int, int, int, int] | None:
        return next((a for a in human.attachments if a[3] == weapon_uid and _attachment_slot(a[1]) == slot), None)

    def _on_equip_attachment(self, peer: PeerTransport, human: Participant, r: BinReader) -> None:
        weapon_uid = r.u32()
        uid = r.u32()
        thermal = r.bool()
        if uid not in human.inventory or weapon_uid not in human.inventory:
            return
        did = human.inventory.pop(uid)[0]
        old = self._attached(human, weapon_uid, _attachment_slot(did))
        if old is not None:
            human.attachments.remove(old)
            human.inventory[old[0]] = (old[1], 1, 0)
        human.attachments.append((uid, did, 1, weapon_uid))
        self._broadcast_attachment(human, weapon_uid, (old[1], old[0]) if old else (0, 0), (did, uid), thermal, False)

    def _on_unequip_attachment(self, peer: PeerTransport, human: Participant, r: BinReader) -> None:
        weapon_uid = r.u32()
        uid = r.u32()
        entry = next((a for a in human.attachments if a[0] == uid and a[3] == weapon_uid), None)
        if entry is not None:
            human.attachments.remove(entry)
            human.inventory[uid] = (entry[1], 1, 0)
            self._broadcast_attachment(human, weapon_uid, (entry[1], uid), (0, 0), False, False)

    def _on_switch_attachment(self, peer: PeerTransport, human: Participant, r: BinReader) -> None:
        first, uid_a, second, uid_b = r.u32(), r.u32(), r.u32(), r.u32()
        moves = ((uid_a, first, second), (uid_b, second, first))
        entries = {a[0]: a for a in human.attachments}
        swapped = [(entries[uid], src, dst) for uid, src, dst in moves if uid in entries and dst in human.inventory]
        for entry, _src, dst in swapped:
            human.attachments.remove(entry)
            human.attachments.append((entry[0], entry[1], entry[2], dst))
        for weapon in (first, second):
            gone = next((e for e, src, _ in swapped if src == weapon), None)
            came = next((e for e, _, dst in swapped if dst == weapon), None)
            if gone or came:
                self._broadcast_attachment(
                    human, weapon, (gone[1], gone[0]) if gone else (0, 0), (came[1], came[0]) if came else (0, 0), False, True
                )

    def _on_get_on_vehicle(self, peer: PeerTransport, human: Participant, r: BinReader) -> None:
        v = self.vehicles.get(r.u16())
        if v is None or v.is_dead or not human.fighting_fit or not self._within_reach(human, v.pos, 9.0):
            return
        seat = v.free_seat(r.bool())
        if seat is not None:
            self._seat_player(v, human, seat)

    def _on_get_off_vehicle(self, peer: PeerTransport, human: Participant, r: BinReader) -> None:
        r.u16()
        pos = r.vec3_pos()
        self._leave_vehicle(human)
        human.pos = list(pos)

    def _on_vehicle_state(self, peer: PeerTransport, human: Participant, r: BinReader) -> None:
        v = self.vehicles.get(r.u32())
        if v is None or v.is_dead or human.vehicle_id != v.vehicle_id or v.driver() not in (0, human.player_id):
            return
        v.pos = list(r.vec3_pos())
        v.quat = r.quat()
        v.driving_op = r.u8()
        v.vel = r.vec3()
        v.moved = True
        for pid in v.seats:
            self.players[pid].pos = list(v.pos)

    def _on_passenger_state(self, peer: PeerTransport, human: Participant, r: BinReader) -> None:
        r.u32()
        rot = r.vec3()
        aim = r.vec3()
        human.rot = list(rot)
        human.aim_xz = aim[1]
        w = BinWriter()
        w.i32(self.tick_ms())
        w.i32(1)
        w.u32(human.player_id)
        w.vec3(*rot)
        w.vec3(*aim)
        w.u32(self.tick_50hz())
        self._broadcast_rudp(UDP_PASSENGER_STATE_SYNC, w.bytes(), reliable=False, exclude_aid=human.user_id)

    def _on_vehicle_parachute(self, peer: PeerTransport, human: Participant, r: BinReader) -> None:
        v = self.vehicles.get(r.u16())
        if v is not None and v.driver() == human.player_id:
            self.set_parachute_state(v, r.u8())

    def _on_ask_seat(self, peer: PeerTransport, human: Participant, r: BinReader) -> None:
        v = self.vehicles.get(human.vehicle_id)
        seat = r.u8()
        if v is None or seat >= v.capacity or seat == human.seat_id:
            return
        holder = self.players.get(next((pid for pid, s in v.seats.items() if s == seat), 0))
        if holder is None or holder.is_bot:
            self._change_seat(v, human, seat, holder)
            return
        self.seat_requests[holder.player_id] = (human.player_id, seat)
        holder_peer = self.peers.get(holder.user_id)
        if holder_peer is not None:
            w = BinWriter()
            w.u32(human.player_id)
            w.u8(human.seat_id)
            w.u8(1)
            holder_peer.send_msg(RUDP_VEHICLE_ASK_CHANGE_SEAT, w.bytes())

    def _on_confirm_seat(self, peer: PeerTransport, human: Participant, r: BinReader) -> None:
        asker_pid, seat = self.seat_requests.pop(human.player_id, (0, 0))
        asker = self.players.get(asker_pid)
        v = self.vehicles.get(human.vehicle_id)
        if r.bool() and asker is not None and v is not None and asker.vehicle_id == v.vehicle_id and human.seat_id == seat:
            self._change_seat(v, asker, seat, human)

    def _change_seat(self, v: VehicleEntity, mover: Participant, seat: int, holder: Participant | None) -> None:
        old_seat = mover.seat_id
        v.seats[mover.player_id] = seat
        mover.seat_id = seat
        if holder is not None:
            v.seats[holder.player_id] = old_seat
            holder.seat_id = old_seat
        w = BinWriter()
        w.u8(0)
        w.u16(v.vehicle_id)
        w.u32(mover.player_id)
        w.u8(seat)
        w.u32(holder.player_id if holder else 0)
        w.u8(old_seat if holder else 0)
        w.u8(0)
        w.u32(self.tick_50hz())
        self._broadcast_rudp(RUDP_VEHICLE_CHANGE_SEAT, w.bytes())

    def _on_emote(self, peer: PeerTransport, human: Participant, r: BinReader) -> None:
        self._broadcast_rudp(RUDP_EMOTION_ANIMATION, self._write_emotion(human.player_id, r.u32()))

    def _on_relay_action(self, peer: PeerTransport, human: Participant, r: BinReader) -> None:
        r.u32()
        w = BinWriter()
        w.u32(human.player_id)
        w.raw(r.read_bytes(12))
        self._broadcast_rudp(RUDP_PLAYER_DO_ACTION, w.bytes(), exclude_aid=human.user_id)

    def _on_start_skill(self, peer: PeerTransport, human: Participant, r: BinReader) -> None:
        request = r.read_bytes(r.remaining())
        human.active_skill = struct.unpack_from("<I", request, 4)[0]
        human.skill_ends_at = self.elapsed + ACTIVE_SKILL_KEEP_S
        self._broadcast_rudp(RUDP_USE_ACTIVE_SKILL, request)

    def _on_stop_skill(self, peer: PeerTransport, human: Participant, r: BinReader) -> None:
        human.active_skill = 0
        self._broadcast_rudp(RUDP_STOP_ACTIVE_SKILL, r.read_bytes(r.remaining()))

    def _on_grenade_ready(self, peer: PeerTransport, human: Participant, r: BinReader) -> None:
        self._relay_player_id(RUDP_START_GRENADE, human)

    def _on_grenade_stowed(self, peer: PeerTransport, human: Participant, r: BinReader) -> None:
        self._relay_player_id(RUDP_STOP_GRENADE, human)

    def _relay_player_id(self, cmd: int, human: Participant) -> None:
        w = BinWriter()
        w.u32(human.player_id)
        self._broadcast_rudp(cmd, w.bytes(), exclude_aid=human.user_id)

    def _on_throw(self, peer: PeerTransport, human: Participant, r: BinReader) -> None:
        did = r.u32()
        uid = r.u32()
        origin = r.vec3_pos()
        velocity = r.vec3()
        if not human.fighting_fit or did not in self.cfg.projectiles:
            return
        if did not in LAUNCHER_ROUNDS:
            if uid not in human.inventory:
                uid = next((u for u, (d, _, _) in human.inventory.items() if d == did), 0)
            if not uid:
                return
            if did in loadouts.SURVIVAL_ITEMS:
                if not self._is_charged(human, uid) or self._care_packages() >= loadouts.MAX_CARE_PACKAGES:
                    return
                self._spend_loadout(peer, human, uid)
            else:
                self._spend(peer, human, uid)
        self._launch_projectile(human, did, origin, velocity)

    def _on_add_icewall(self, peer: PeerTransport, human: Participant, r: BinReader) -> None:
        r.u32()
        wall_type = r.i32()
        pos = r.vec3_pos()
        quat = r.quat()
        platform = r.u8()
        if not human.fighting_fit or not self._within_reach(human, pos, 12.0):
            return
        held = human.item_on_hand
        if human.inventory.get(held, (0, 0, 0))[0] != GLOO_WALL:
            held = next((u for u, (d, _, _) in human.inventory.items() if d == GLOO_WALL), 0)
        if not held:
            return
        self._add_icewall(human, wall_type, pos, quat, platform)
        human.tally.add(tally.ICE_WALL)
        self._spend(peer, human, held)

    def _on_open_door(self, peer: PeerTransport, human: Participant, r: BinReader) -> None:
        door_id = r.u16()
        opened = r.bool()
        rep_id = DOOR_REP_BASE + door_id
        self._broadcast_rudp(RUDP_BIND_PRI, encode_bind_pri_res([(rep_id, TAG_DOOR, door_id)]))
        self._sync_vars(rep_id, (REP_BOOL, 0, opened))

    def _on_get_on_strop(self, peer: PeerTransport, human: Participant, r: BinReader) -> None:
        self._broadcast_strop(RUDP_GETON_STROP, r.u16(), human, self.tick_ms() + int(peer.rtt * 500.0))

    def _on_get_off_strop(self, peer: PeerTransport, human: Participant, r: BinReader) -> None:
        self._broadcast_strop(RUDP_GETOFF_STROP, r.u16(), human, self.tick_ms())

    def _broadcast_strop(self, cmd: int, strop_id: int, human: Participant, at_ms: int) -> None:
        sw = BinWriter()
        sw.u16(strop_id)
        sw.u32(human.player_id)
        sw.u32(at_ms)
        sw.bool(True)
        self._broadcast_rudp(cmd, sw.bytes())

    def _on_start_rescue(self, peer: PeerTransport, human: Participant, r: BinReader) -> None:
        target = self.players.get(r.u32())
        if target is not None:
            self.start_rescue(human, target, r.u64() if r.remaining() >= 8 else None)

    def _on_stop_rescue(self, peer: PeerTransport, human: Participant, r: BinReader) -> None:
        target = self.players.get(r.u32())
        if target is not None and target.rescuer_pid == human.player_id:
            self.stop_rescue(target)

    def _on_take_healing(self, peer: PeerTransport, human: Participant, r: BinReader) -> None:
        target = self.players.get(r.u32())
        amount = min(60, r.u32())
        r.u32()
        weapon_did = r.i32()
        if target is None or not target.fighting_fit or target.team_id != human.team_id:
            return
        self.heal(target, amount)
        w = BinWriter()
        w.u32(human.player_id)
        w.u32(target.player_id)
        w.u32(amount)
        w.i32(weapon_did)
        self._broadcast_rudp(RUDP_TAKE_HEALING, w.bytes())

    def _on_map_mark(self, peer: PeerTransport, human: Participant, r: BinReader) -> None:
        r.u32()
        w = BinWriter()
        w.u32(human.player_id)
        w.raw(r.read_bytes(5))
        for mate in [human, *self.teammates(human)]:
            mate_peer = self.peers.get(mate.user_id)
            if mate_peer is not None:
                mate_peer.send_msg(RUDP_MAPMARK_CHANGED, w.bytes())

    def _on_observe_step(self, peer: PeerTransport, human: Participant, r: BinReader) -> None:
        self._observe_step(peer, human, r.bool())

    def _on_observe_certain(self, peer: PeerTransport, human: Participant, r: BinReader) -> None:
        self._observe(peer, human, r.u32())

    def _observable(self, viewer: Participant | None) -> list[Participant]:
        alive = [p for p in self.players.values() if p.alive and p is not viewer]
        if viewer is None:
            return alive
        mates = [p for p in alive if p.team_id == viewer.team_id]
        if mates or (self.custom is not None and not self.custom.death_spectate):
            return mates
        return alive

    def _observe_step(self, peer: PeerTransport, viewer: Participant | None, forward: bool) -> None:
        pool = sorted(p.player_id for p in self._observable(viewer))
        current = self.observing.get(peer.account_id, 0)
        if forward:
            wanted = next((pid for pid in pool if pid > current), pool[0] if pool else 0)
        else:
            wanted = next((pid for pid in reversed(pool) if pid < current), pool[-1] if pool else 0)
        self._observe(peer, viewer, wanted)

    def _observe(self, peer: PeerTransport, viewer: Participant | None, wanted: int) -> None:
        if viewer is not None and viewer.alive:
            return
        found = any(p.player_id == wanted for p in self._observable(viewer))
        if found:
            self.observing[peer.account_id] = wanted
        w = BinWriter()
        w.bool(found)
        w.u32(wanted if found else 0)
        peer.send_msg(RUDP_SWITCH_OBSERVE, w.bytes())

    def _on_like(self, peer: PeerTransport, human: Participant, r: BinReader) -> None:
        self._like(r.u32())

    def _like(self, player_id: int) -> None:
        target = self.players.get(player_id)
        if target is not None:
            target.likes += 1
            self._sync_vars(target.rep_id, (REP_UINT8, PRI_LIKED_COUNT, min(255, target.likes)))

    def _reply_quit(self, peer: PeerTransport, r: BinReader) -> None:
        qw = BinWriter()
        qw.u8(r.u8() if r.remaining() else 0)
        peer.send_msg(RUDP_PLAYER_QUIT_RES, qw.bytes())

    def _on_quit(self, peer: PeerTransport, human: Participant, r: BinReader) -> None:
        self._reply_quit(peer, r)
        if self.room_type == ROOM_BATTLE:
            self._quit_player(human)

    def _on_force_sync(self, peer: PeerTransport, human: Participant, r: BinReader) -> None:
        self._broadcast_player_states()

    def _enc_add_pickup(self, it: PickupItem) -> bytes:
        w = BinWriter()
        w.u32(it.unique_id)
        w.u32(it.data_id)
        w.u32(it.count)
        w.u16(it.container_obj_id)
        w.u16(it.runtime_value)
        w.u32(it.bounty_owner)
        w.vec3_pos(*it.pos)
        w.u8(it.container_type)
        w.bool(False)
        w.u8(0)
        return w.bytes()

    def auto_equip_slot(self, p: Participant, data_id: int) -> int | None:
        slot = ARMOR_SLOTS.get(data_id)
        if slot is not None:
            return slot if self._is_upgrade(p, slot, data_id) else None
        slot = BUTTON_SLOTS.get(data_id)
        if slot is not None:
            return None if p.equipped(slot) else slot
        if data_id not in WEAPON_META or data_id == 1:
            return None
        occupied = {s: d for s, d, _ in p.equipments}
        if data_id in SIDEARMS:
            return None if SLOT_WEAPON_S1 in occupied else SLOT_WEAPON_S1
        if data_id in MELEE_WEAPONS:
            return SLOT_WEAPON_M1 if occupied.get(SLOT_WEAPON_M1, 1) == 1 else None
        return next((s for s in (SLOT_WEAPON_P1, SLOT_WEAPON_P2) if s not in occupied), None)

    def _is_upgrade(self, p: Participant, slot: int, data_id: int) -> bool:
        worn = p.equipped(slot)
        if not worn:
            return True
        if slot == SLOT_BAG:
            return BAG_EXTRA_CAPACITY.get(data_id, 0) > BAG_EXTRA_CAPACITY.get(worn, 0)
        if slot in (SLOT_VEST, SLOT_HELMET):
            left = p.vest_durability if slot == SLOT_VEST else p.helmet_durability
            return left <= 0 or ARMOR_REDUCTION.get(data_id, 0.0) > ARMOR_REDUCTION.get(worn, 0.0)
        return False

    def _equip_item(self, p: Participant, slot_id: int, uid: int, did: int, runtime_val: int) -> None:
        old_uid = p.worn_uid(slot_id)
        self._keep_durability(p, slot_id)
        p.equipments = [e for e in p.equipments if e[0] != slot_id] + [(slot_id, did, uid)]
        self._announce_equipment(p, slot_id, old_uid, uid, did, runtime_val)
        if slot_id == SLOT_VEST:
            p.vest_durability = runtime_val or EQUIPMENT_DURABILITY.get(did, 0)
            self._sync_vars(p.rep_id, (REP_UINT64, PRI_VEST_DURABILITY, p.vest_durability))
        elif slot_id == SLOT_HELMET:
            p.helmet_durability = runtime_val or EQUIPMENT_DURABILITY.get(did, 0)
            self._sync_vars(p.rep_id, (REP_UINT64, PRI_HELMET_DURABILITY, p.helmet_durability))
        elif old_uid and p.item_on_hand == old_uid:
            self.hold_item(p, uid)
        elif slot_id in WEAPON_SLOTS and (p.is_bot or p.item_on_hand not in p.inventory or self._has_only_melee(p, slot_id)):
            self.hold_item(p, uid)

    def _has_only_melee(self, p: Participant, but_slot: int) -> bool:
        guns = (SLOT_WEAPON_P1, SLOT_WEAPON_P2, SLOT_WEAPON_S1)
        return p.slot_of(p.item_on_hand) == SLOT_WEAPON_M1 and not any(p.equipped(s) for s in guns if s != but_slot)

    def hold_item(self, p: Participant, uid: int) -> None:
        if p.item_on_hand == uid or uid not in p.inventory:
            return
        p.item_on_hand = uid
        cw = BinWriter()
        cw.u32(p.player_id)
        cw.u32(uid)
        self._broadcast_rudp(RUDP_CHANGE_INVENTORY_ON_HAND, cw.bytes(), exclude_aid=p.user_id)
        self._sync_vars(p.rep_id, (REP_UINT64, PRI_ITEM_ON_HAND, p.inventory[uid][0]))

    def _absorb_with_armor(self, target: Participant, dmg: int, hit_part: int, already_reduced: bool) -> int:
        if hit_part == HIT_HEAD:
            did, left, var = target.equipped(SLOT_HELMET), target.helmet_durability, PRI_HELMET_DURABILITY
        elif hit_part == HIT_BODY:
            did, left, var = target.equipped(SLOT_VEST), target.vest_durability, PRI_VEST_DURABILITY
        else:
            return dmg
        ratio = ARMOR_REDUCTION.get(did, 0.0)
        if left <= 0 or ratio <= 0.0:
            return dmg
        absorbed = int(dmg * ratio / (1.0 - ratio)) if already_reduced else int(dmg * ratio)
        absorbed = min(left, max(1, absorbed))
        left -= absorbed
        if hit_part == HIT_HEAD:
            target.helmet_durability = left
        else:
            target.vest_durability = left
        self._sync_vars(target.rep_id, (REP_UINT64, var, left))
        if left <= 0 and not self.spec["is_speed"]:
            self._break_armor(target, SLOT_HELMET if hit_part == HIT_HEAD else SLOT_VEST)
        return dmg if already_reduced else max(1, dmg - absorbed)

    def _break_armor(self, p: Participant, slot: int) -> None:
        uid = p.worn_uid(slot)
        self._clear_slot(p, slot)
        p.inventory.pop(uid, None)
        peer = self.peers.get(p.user_id)
        if peer is not None:
            self._confirm_left(peer, uid, 0, DROP_BROKEN)

    def _apply_damage(
        self,
        attacker: Participant | None,
        target: Participant,
        dmg_val: int,
        weapon_did: int,
        hit_part: int,
        *,
        client_hit: bool = False,
    ) -> None:
        if not target.alive or self.ended:
            return
        if attacker is not None and attacker is not target and attacker.team_id == target.team_id:
            return
        dmg_val = self._absorb_with_armor(target, int(dmg_val), hit_part, client_hit)
        dealt = min(target.hp, dmg_val)
        target.hp -= dealt
        if attacker is not None and attacker is not target:
            attacker.damage_dealt += dealt
            attacker.headshots += hit_part == HIT_HEAD
            self._add_charge(attacker, damage=dealt)
            attacker.tally.add(tally.DAMAGE, dealt)
            attacker.tally.add(tally.DAMAGE_WEAPON, dealt, WEAPON_TYPES.get(weapon_did, weapon_did))

        attacker_pid = attacker.player_id if attacker else 0
        td = BinWriter()
        td.u32(attacker_pid)
        td.u32(target.player_id)
        td.u16(min(65535, dmg_val))
        td.i32(weapon_did)
        td.i32(0)
        victim_peer = self.peers.get(target.user_id)
        if victim_peer is not None:
            victim_peer.send_msg(RUDP_TAKE_DAMAGE, td.bytes())
        attacker_peer = self.peers.get(attacker.user_id) if attacker is not None and attacker is not target else None
        if attacker_peer is not None and not client_hit:
            self._show_damage(attacker_peer, attacker_pid, target.player_id, dmg_val, hit_part, weapon_did)
        self.sync_hp(target)
        if dealt > 0:
            self._broadcast_rudp(UDP_PLAYER_HURT, struct.pack("<I", target.player_id), reliable=False)
        if weapon_did == CROSSBOW and hit_part != HIT_NONE and attacker is not None:
            target.poisoned_by, target.poison_ticks, target.next_poison_t = attacker.player_id, POISON_TICKS, self.elapsed + 1.0
        bot_ai.notice_damage(self, target, attacker, dealt)
        if target.hp > 0:
            return
        if not target.knocked and self._can_be_knocked(target):
            self._knock_down(target, attacker, weapon_did)
        else:
            self._eliminate(target, attacker, weapon_did, hit_part)

    def _show_damage(self, peer: PeerTransport, attacker_pid: int, target_id: int, dmg: int, hit_part: int, weapon_did: int) -> None:
        sd = BinWriter()
        sd.u32(attacker_pid)
        sd.u32(target_id)
        sd.u16(min(65535, dmg))
        sd.u32(hit_part)
        sd.i32(weapon_did)
        peer.send_msg(RUDP_SHOW_DAMAGE, sd.bytes())

    def _can_be_knocked(self, target: Participant) -> bool:
        if self.team_size < 2 or self.spec["is_speed"]:
            return False
        return any(p.fighting_fit for p in self.teammates(target))

    def _knock_down(self, target: Participant, attacker: Participant | None, weapon_did: int) -> None:
        self._leave_vehicle(target)
        self._cancel_rescues_by(target)
        self._stop_firing(target)
        target.knocked = True
        target.knocked_at = time.monotonic() + KNOCK_PROTECT_S
        target.knocked_by = attacker.player_id if attacker else 0
        target.hp = max(1, int(target.max_hp * KNOCK_HP_SCALE[min(target.times_knocked, len(KNOCK_HP_SCALE) - 1)]))
        target.times_knocked += 1
        target.physx_pose = POSE_KNOCKDOWN
        if attacker is not None and attacker is not target:
            attacker.knockdowns += 1
        kw = BinWriter()
        kw.u32(target.player_id)
        kw.u32(target.knocked_by)
        kw.i32(weapon_did)
        kw.u8(min(255, target.times_knocked))
        kw.u64(target.hp)
        kw.u32(0)
        self._broadcast_rudp(RUDP_KNOCK_DOWN, kw.bytes())
        self.sync_hp(target)

    def _eliminate(self, target: Participant, attacker: Participant | None, weapon_did: int, hit_part: int) -> None:
        if not target.alive:
            return
        self._leave_vehicle(target)
        self._cancel_rescues_by(target)
        self._stop_firing(target)
        killer = self.players.get(target.knocked_by) if target.knocked and target.knocked_by else attacker
        target.alive = False
        target.knocked = False
        target.rescuer_pid = 0
        target.hp = 0
        target.vel = [0.0, 0.0, 0.0]
        target.survived_s = int(self._clock_s())
        if killer is not None and killer is not target and killer.team_id != target.team_id:
            killer.kills += 1
            self._add_charge(killer, kills=1)
            killer.headshot_kills += hit_part == HIT_HEAD
            self._tally_kill(killer, target, weapon_did, hit_part)
            self._sync_vars(killer.rep_id, (REP_UINT8, PRI_KILL_COUNT, min(255, killer.kills)))

        ground_y = self.terrain.ground(target.pos[0], target.pos[2])
        box_y = target.pos[1] if ground_y < target.pos[1] <= ground_y + 0.6 or self._on_upper_floor(target, ground_y) else ground_y
        box_pos = (target.pos[0], box_y, target.pos[2])
        cid = 0 if self.spec["is_speed"] else self._alloc_container()
        bounty = killer is not None and killer.bounty and killer.team_id != target.team_id
        observe = self._pick_observed(target, killer)
        self.observing[target.user_id] = observe.player_id if observe else 0
        dw = BinWriter()
        dw.u32(target.player_id)
        dw.u32(killer.player_id if killer else 0)
        dw.i32(weapon_did)
        dw.u8(hit_part)
        dw.vec3_pos(*box_pos)
        dw.u32(observe.player_id if observe else 0)
        dw.u16(cid)
        dw.bool(bounty)
        dw.u32(0)
        self._broadcast_rudp(RUDP_DEAD, dw.bytes())
        if cid:
            self._drop_dead_box(target, cid, box_pos, killer.player_id if bounty else 0)
        self._broadcast_rudp(RUDP_VAR_SYNC_GRI_DATA, encode_gri_sync([(REP_UINT8, 0, self.alive_count())]))
        self._after_elimination(target)

    def _tally_kill(self, killer: Participant, target: Participant, weapon_did: int, hit_part: int) -> None:
        kind = WEAPON_TYPES.get(weapon_did, weapon_did)
        count = killer.tally.add
        self.kill_order += 1
        count(tally.KILL)
        count(tally.KILL_ORDER, 1, self.kill_order)
        count(tally.KILL_POSE, 1, killer.physx_pose)
        if self.blast_cause:
            count(self.blast_cause)
        else:
            count(tally.KILL_WEAPON, 1, kind)
        if weapon_did in FRAG_GRENADES:
            count(tally.GRENADE)
        if hit_part == HIT_HEAD:
            count(tally.KILL_HEADSHOT)
            count(tally.KILL_WEAPON_HEAD, 1, kind)
        if killer.vehicle_id:
            count(tally.KILL_CAR)
            count(tally.KILL_VEHICLE, 1, killer.vehicle_data_id)
        if target.physx_state == PHYSX_SWIMMING:
            count(tally.KILL_SWIMMING)
        camouflage = killer.equipped(SLOT_CAMOUFLAGE)
        if camouflage:
            count(tally.KILL_CAMOUFLAGE, 1, camouflage)

    def _on_upper_floor(self, p: Participant, ground_y: float) -> bool:
        return not p.is_bot and p.physx_state == PHYSX_WALKING and p.pos[1] > ground_y + 1.5

    def _drop_dead_box(self, target: Participant, cid: int, pos: tuple[float, float, float], bounty_owner: int) -> None:
        items: list[PickupItem] = []
        for did, cnt, rtv in list(target.inventory.values())[:24]:
            if did <= 1 or cnt <= 0 or did in loadouts.UNDROPPABLE or did not in self.cfg.valid_pickup_ids:
                continue
            uid = self._alloc_uid()
            if did == target.equipped(SLOT_VEST):
                rtv = target.vest_durability
            elif did == target.equipped(SLOT_HELMET):
                rtv = target.helmet_durability
            elif not rtv and did not in WEAPON_META:
                rtv = self._runtime_value(did)
            items.append(PickupItem(uid, did, cnt, pos, CONTAINER_DEADBOX, cid, max(0, min(65535, rtv))))
        for uid, did, _cnt, rtv in target.attachments:
            if did in self.cfg.valid_pickup_ids:
                items.append(PickupItem(self._alloc_uid(), did, 1, pos, CONTAINER_DEADBOX, cid, 0))
        if not items:
            items.append(PickupItem(self._alloc_uid(), 102, 1, pos, CONTAINER_DEADBOX, cid, 0))
        if bounty_owner:
            items += [
                PickupItem(self._alloc_uid(), did, cnt, pos, CONTAINER_DEADBOX, cid, self._runtime_value(did), bounty_owner)
                for did, cnt in self.cfg.loot.resupply()
            ]
        for it in items:
            self.pickups[it.unique_id] = it
        self.containers[cid] = (CONTAINER_DEADBOX, pos, [it.unique_id for it in items])
        self._announce_container(items)

    def _pick_observed(self, viewer: Participant, killer: Participant | None) -> Participant | None:
        pool = self._observable(viewer)
        if killer in pool:
            return killer
        return min(pool, key=lambda p: p.is_bot, default=None)

    def _after_elimination(self, target: Participant) -> None:
        mates = [p for p in self.teammates(target) if p.alive]
        if mates and not any(p.fighting_fit for p in mates):
            for mate in mates:
                self._eliminate(mate, self.players.get(mate.knocked_by), 0, HIT_NONE)
            return
        alive_teams = self.alive_teams()
        if target.team_id not in alive_teams:
            for p in [target, *self.teammates(target)]:
                p.final_rank = p.final_rank or len(alive_teams) + 1
        if len(alive_teams) <= 1:
            self._finish_match()
        elif target.team_id not in alive_teams:
            for p in [target, *self.teammates(target)]:
                if not p.is_bot and p.joined:
                    self._settle(p)

    def _stop_firing(self, p: Participant) -> None:
        if p.firing:
            p.firing = False
            self._broadcast_rudp(RUDP_STOP_FIRE, self._write_stop_fire(p.player_id, 0))

    def _cancel_rescues_by(self, p: Participant) -> None:
        for q in self.players.values():
            if q.rescuer_pid == p.player_id:
                self.stop_rescue(q)


    def step(self, dt: float, now: float) -> None:
        with self.lock:
            if self.ended:
                return
            if not self._watch_presence(now):
                return
            if self.room_type == ROOM_WAITING:
                self._step_waiting_island(dt)
            elif self.battle_clock_active:
                self._step_battle(dt)

    def _watch_presence(self, now: float) -> bool:
        if self.room_type == ROOM_WAITING and self.elapsed_s() > self.waiting_countdown_s + WAITING_LINGER_S:
            self.close()
            return False
        if self.peers and all(now - peer.last_recv_at > PEER_TIMEOUT_S for peer in self.peers.values()):
            self.close()
            return False
        if not self.peers:
            if now - self.created_at > ROOM_IDLE_TIMEOUT_S:
                self.close()
            return False
        if self.room_type == ROOM_BATTLE and self.battle_clock_active:
            for aid, _ in self.humans:
                p = self.players.get(self.aid_to_pid.get(aid, 0))
                peer = self.peers.get(aid)
                if p is None or (p.settled and peer is None):
                    continue
                silent = now - (peer.last_recv_at if peer else self.battle_started_at)
                if silent > PEER_TIMEOUT_S:
                    self._quit_player(p)
            for aid in self.spectators:
                peer = self.peers.get(aid)
                if peer is not None and now - peer.last_recv_at > PEER_TIMEOUT_S:
                    self._quit_spectator(aid)
        return not self.ended

    def close(self) -> None:
        for aid, _ in self.humans:
            p = self.players.get(self.aid_to_pid.get(aid, 0))
            if p is not None and self.room_type == ROOM_BATTLE and p.joined:
                self._settle(p)
        self.ended = True
        self.server.release_room(self)

    def _quit_player(self, p: Participant) -> None:
        if p.alive:
            p.final_rank = p.final_rank or len(self.alive_teams())
            self._eliminate(p, None, 0, HIT_NONE)
        self._settle(p)
        self.peers.pop(p.user_id, None)
        self.loot_queues.pop(p.user_id, None)
        qw = BinWriter()
        qw.u32(p.player_id)
        self._broadcast_rudp(RUDP_PLAYER_QUIT, qw.bytes())
        if not self.ended and not self.peers:
            self.close()

    def _settle(self, p: Participant) -> None:
        if p.settled:
            return
        p.settled = True
        rank = p.final_rank or max(1, len(self.alive_teams()))
        survived = int(self._clock_s()) if p.alive else p.survived_s
        self.server.finalize_match(self, p, rank=rank, survival_time=max(1, survived))

    def _write_emotion(self, player_id: int, emo_id: int) -> bytes:
        w = BinWriter()
        w.u32(player_id)
        w.u32(emo_id)
        return w.bytes()

    def _write_fire(self, player_id: int, state: int) -> bytes:
        w = BinWriter()
        w.u32(player_id)
        w.u8(0 if state else 1)
        return w.bytes()

    def _write_stop_fire(self, player_id: int, rem_ammo: int) -> bytes:
        w = BinWriter()
        w.u32(player_id)
        w.u32(rem_ammo)
        return w.bytes()

    def _step_waiting_island(self, dt: float) -> None:
        wi_bounds = self.cfg.waiting_island.get("deck_bounds", {"x": [-54.0, -13.0], "z": [-88.0, -48.0], "y": 21.47})
        elapsed = self.elapsed_s()
        if elapsed != self.last_waiting_tick_s:
            self.last_waiting_tick_s = elapsed
            rem = max(0, min(255, self.waiting_countdown_s - elapsed))
            gri = encode_gri_sync([(REP_UINT8, 0, self.alive_count()), (REP_UINT8, 1, rem), (REP_UINT8, 2, rem)])
            self._broadcast_rudp(RUDP_VAR_SYNC_GRI_DATA, gri)

        bot_ai.step_waiting_bots(self, dt, wi_bounds)
        self._broadcast_player_states()
        self._sync_server_time(self._clock_s())
        if not self.transition_sent and elapsed >= self.waiting_countdown_s:
            self.transition_sent = True
            self.server.transition_waiting_to_battle(self)

    def _sync_server_time(self, elapsed: float) -> None:
        if elapsed < self.next_time_sync_t:
            return
        self.next_time_sync_t = CLOCK_SETTLE_S if elapsed < CLOCK_SETTLE_S else math.inf
        tick = self.tick_50hz()
        for peer in self.peers.values():
            peer.send_server_time(tick)

    def plane_position(self, elapsed: float) -> tuple[float, float, float]:
        al_start, al_end = self.spec["airline"]
        u = min(1.0, elapsed / max(1.0, float(self.spec["fly_sec"])))
        return tuple(a + (b - a) * u for a, b in zip(al_start, al_end))

    def _step_battle(self, dt: float) -> None:
        now = time.monotonic()
        self.elapsed = self._clock_s()
        self._sync_server_time(self.elapsed)
        steps = [
            lambda: self._step_onboard_humans(),
            lambda: self._step_knockdowns(now),
            lambda: self._step_projectiles(now),
            lambda: self._step_landmines(now),
            lambda: self._step_missiles(dt),
            lambda: self._step_icewalls(now),
            lambda: self._step_energy(),
            lambda: self._step_loadouts(),
            lambda: self._step_weapon_buffs(),
            lambda: self._step_poison(),
            lambda: self._step_drone(dt),
            lambda: bot_ai.step_battle_bots(self, dt),
            lambda: self._step_fire_stops(),
            lambda: self._step_safe_zone(dt),
            lambda: self._step_events(dt),
            lambda: self._step_zombies(dt),
            lambda: self._step_pets(dt),
        ]
        for step in steps:
            step()
            if self.ended:
                return
        self._step_loot_streams()
        self._step_spectator_items()
        self._broadcast_player_states()
        self._broadcast_vehicle_states()

    def _step_onboard_humans(self) -> None:
        plane = self.plane_position(self.elapsed)
        for aid, _ in self.humans:
            p = self.players.get(self.aid_to_pid.get(aid, 0))
            if p is not None and p.alive and p.physx_state == PHYSX_ONBOARD:
                p.pos = list(plane)

    def _step_loot_streams(self) -> None:
        resort = self.elapsed >= self.next_loot_sort_t
        if resort:
            self.next_loot_sort_t = self.elapsed + 1.0
        for aid, queue in self.loot_queues.items():
            peer = self.peers.get(aid)
            if not queue or peer is None:
                continue
            if resort:
                self._sort_loot_queue(aid)
            self._stream_loot(aid, peer, 5)

    def _step_energy(self) -> None:
        if self.elapsed < self.next_ep_t:
            return
        self.next_ep_t = self.elapsed + 1.0
        for p in self.players.values():
            if p.fighting_fit and p.ep > 0 and p.hp < p.max_hp:
                p.ep -= 1
                p.hp += 1
                self._sync_vars(p.rep_id, (REP_UINT16, PRI_CUR_HP, p.hp), (REP_UINT8, PRI_CUR_EP, min(255, p.ep)))

    def _step_safe_zone(self, dt: float) -> None:
        if self.zone.step(self.elapsed):
            self._broadcast_rudp(RUDP_SAFE_ZONE_CHANGE, encode_safe_zone_span(self.zone.span()))
        if not self.zone.harmful:
            return
        dmg = self.zone.damage_due(dt, self.spec["player_max_hp"])
        if not dmg:
            return
        for p in list(self.players.values()):
            if not p.alive or p.physx_state in AIRBORNE_STATES:
                continue
            if self.zone.is_outside(p.pos[0], p.pos[2]):
                self._apply_damage(None, p, dmg, 0, HIT_NONE)
                if self.ended:
                    return

    def _step_knockdowns(self, now: float) -> None:
        for p in list(self.players.values()):
            if not p.alive or not p.knocked:
                continue
            rescuer = self.players.get(p.rescuer_pid)
            if rescuer is not None:
                gap = math.dist(rescuer.pos, p.pos)
                if not rescuer.fighting_fit or gap > 4.5:
                    self.stop_rescue(p)
                elif now - p.rescue_start_t >= RESCUE_S:
                    self._revive(p, rescuer)
                else:
                    p.knocked_at = max(p.knocked_at, now)
                continue
            if now - p.knocked_at >= 0.5:
                p.knocked_at = now
                self._apply_damage(None, p, KNOCK_BLEED, 0, HIT_NONE)
                if self.ended:
                    return

    def _revive(self, p: Participant, rescuer: Participant) -> None:
        p.knocked = False
        p.knocked_by = 0
        p.rescuer_pid = 0
        p.hp = REVIVE_HP
        p.physx_pose = POSE_STANDING
        rescuer.tally.add(tally.REVIVAL)
        rw = BinWriter()
        rw.u32(p.player_id)
        rw.u32(rescuer.player_id)
        self._broadcast_rudp(RUDP_KNOCK_REVIVE, rw.bytes())
        self._sync_vars(rescuer.rep_id, (REP_BOOL, PRI_IS_RESCUING, False))
        self.sync_hp(p)

    def start_rescue(self, rescuer: Participant, target: Participant, start_ms: int | None = None) -> bool:
        if not target.alive or not target.knocked or target.rescuer_pid or not rescuer.fighting_fit:
            return False
        if rescuer.team_id != target.team_id or math.dist(rescuer.pos, target.pos) > 4.5:
            return False
        target.rescuer_pid = rescuer.player_id
        target.rescue_start_t = time.monotonic()
        begin = self.tick_ms() if start_ms is None else start_ms
        sw = BinWriter()
        sw.bool(True)
        sw.u32(rescuer.player_id)
        sw.u32(target.player_id)
        sw.u64(begin)
        sw.u64(begin + int(RESCUE_S * 1000))
        self._broadcast_rudp(RUDP_START_RESCURE, sw.bytes())
        self._sync_vars(rescuer.rep_id, (REP_BOOL, PRI_IS_RESCUING, True))
        return True

    def stop_rescue(self, target: Participant) -> None:
        rescuer = self.players.get(target.rescuer_pid)
        if rescuer is None:
            return
        target.rescuer_pid = 0
        target.rescue_start_t = 0.0
        sw = BinWriter()
        sw.u32(rescuer.player_id)
        sw.u32(target.player_id)
        self._broadcast_rudp(RUDP_STOP_RESCURE, sw.bytes())
        self._sync_vars(rescuer.rep_id, (REP_BOOL, PRI_IS_RESCUING, False))

    def place_bot_icewall(self, bot: Participant, toward: tuple[float, float]) -> bool:
        dx = float(toward[0]) - bot.pos[0]
        dz = float(toward[1]) - bot.pos[2]
        dist = math.hypot(dx, dz)
        if dist < 0.1:
            return False
        ux, uz = dx / dist, dz / dist
        x = bot.pos[0] + ux * 1.7
        z = bot.pos[2] + uz * 1.7
        if not self.terrain.is_walkable(x, z) or abs(self.terrain.ground(x, z) - bot.pos[1]) > 1.2:
            return False
        if not bot.take_item(1201):
            return False
        half_yaw = math.atan2(ux, uz) * 0.5
        pos = (x, self.terrain.ground(x, z) + ICEWALL_BASE_OFFSET, z)
        self._add_icewall(bot, 2, pos, (0.0, math.sin(half_yaw), 0.0, math.cos(half_yaw)), 0)
        return True

    def _add_icewall(
        self,
        owner: Participant,
        wall_type: int,
        pos: tuple[float, float, float],
        quat: tuple[float, float, float, float],
        platform: int,
    ) -> None:
        yaw = 2.0 * math.atan2(quat[1], quat[3])
        wall = {
            "id": self._alloc_uid(),
            "type": wall_type,
            "hp": ICEWALL_HP,
            "pos": pos,
            "quat": quat,
            "platform": platform,
            "normal": (math.sin(yaw), math.cos(yaw)),
            "owner": owner.player_id,
            "created_at": time.monotonic(),
        }
        self.icewalls[wall["id"]] = wall
        self._broadcast_rudp(RUDP_ADD_ICEWALL, self._encode_icewall(wall))

    def _encode_icewall(self, wall: dict) -> bytes:
        w = BinWriter()
        w.u32(wall["id"])
        w.i32(wall["type"])
        w.i32(wall["hp"])
        w.vec3_pos(*wall["pos"])
        w.quat(*wall["quat"])
        w.u8(wall["platform"])
        w.u8(0)
        return w.bytes()

    def _remove_icewall(self, wall_id: int) -> None:
        if self.icewalls.pop(wall_id, None) is not None:
            rw = BinWriter()
            rw.u32(wall_id)
            self._broadcast_rudp(RUDP_REMOVE_ICEWALL, rw.bytes())

    def damage_icewall(self, wall_id: int, dmg: int) -> None:
        wall = self.icewalls.get(wall_id)
        if wall is None:
            return
        wall["hp"] -= max(1, dmg)
        if wall["hp"] <= 0:
            self._remove_icewall(wall_id)

    def icewall_between(self, x1: float, z1: float, x2: float, z2: float) -> int:
        dx, dz = x2 - x1, z2 - z1
        for wall_id, wall in self.icewalls.items():
            nx, nz = wall["normal"]
            wx, wz = wall["pos"][0], wall["pos"][2]
            denom = dx * nx + dz * nz
            if abs(denom) < 1e-6:
                continue
            t = ((wx - x1) * nx + (wz - z1) * nz) / denom
            if not 0.0 < t < 1.0:
                continue
            across = (x1 + dx * t - wx) * nz - (z1 + dz * t - wz) * nx
            if abs(across) <= ICEWALL_HALF_WIDTH:
                return wall_id
        return 0

    def throw_bot_projectile(self, bot: Participant, data_id: int, target: tuple[float, float, float]) -> bool:
        dx = target[0] - bot.pos[0]
        dz = target[2] - bot.pos[2]
        dist = math.hypot(dx, dz)
        if dist < 1.0 or not bot.take_item(data_id):
            return False
        origin = (bot.pos[0], bot.pos[1] + 1.5, bot.pos[2])
        drop = target[1] - origin[1]
        speed2 = GRENADE_SPEED * GRENADE_SPEED
        disc = speed2 * speed2 - GRAVITY * (GRAVITY * dist * dist + 2.0 * drop * speed2)
        angle = math.atan2(speed2 - math.sqrt(disc), GRAVITY * dist) if disc > 0.0 else math.radians(45.0)
        flat = GRENADE_SPEED * math.cos(angle)
        velocity = (dx / dist * flat, GRENADE_SPEED * math.sin(angle), dz / dist * flat)
        self._launch_projectile(bot, data_id, origin, velocity)
        return True

    def _launch_projectile(
        self,
        owner: Participant,
        data_id: int,
        origin: tuple[float, float, float],
        velocity: tuple[float, float, float],
    ) -> None:
        proj_id = self._alloc_uid()
        w = BinWriter()
        w.u32(proj_id)
        w.u32(data_id)
        w.vec3_pos(*origin)
        w.vec3(*velocity)
        w.u32(owner.player_id)
        self._broadcast_rudp(RUDP_PROJECTILE_THROW, w.bytes())
        self.projectiles.append({
            "id": proj_id,
            "data_id": data_id,
            "owner": owner,
            "pos": list(origin),
            "vel": list(velocity),
            "step_at": time.monotonic(),
            "explode_at": time.monotonic() + self.cfg.projectiles[data_id].fuse,
        })

    def _move_projectile(self, proj: dict, dt: float) -> bool:
        pos, vel = proj["pos"], proj["vel"]
        stats = self.cfg.projectiles[proj["data_id"]]
        vel[1] -= stats.gravity * dt
        nx, ny, nz = (pos[i] + vel[i] * dt for i in range(3))
        if not self.terrain.has_sight(pos[0], pos[1], pos[2], nx, max(ny, pos[1] - 1.0), nz) or self.icewall_between(pos[0], pos[2], nx, nz):
            vel[0] *= -0.3
            vel[2] *= -0.3
            nx, nz = pos[0], pos[2]
            hit = True
        else:
            hit = False
        floor = self.terrain.ground(nx, nz) + 0.08
        if ny <= floor:
            ny = floor
            vel[0] *= 0.45
            vel[1] = abs(vel[1]) * stats.bounce if abs(vel[1]) > 1.5 else 0.0
            vel[2] *= 0.45
            hit = True
        proj["pos"] = [nx, ny, nz]
        return hit

    def _step_projectiles(self, now: float) -> None:
        active, self.projectiles = self.projectiles, []
        for proj in active:
            remaining = min(0.3, now - proj["step_at"])
            proj["step_at"] = now
            impact = False
            while remaining > 1e-4:
                dt = min(0.05, remaining)
                remaining -= dt
                impact = self._move_projectile(proj, dt) or impact
            if now >= proj["explode_at"] or (impact and proj["data_id"] in LAUNCHER_ROUNDS):
                self._explode_projectile(proj)
            else:
                self.projectiles.append(proj)
            if self.ended:
                return

    def _explode_projectile(self, proj: dict) -> None:
        x, y, z = proj["pos"]
        w = BinWriter()
        w.u32(proj["id"])
        w.u32(proj["data_id"])
        w.vec3_pos(x, y, z)
        self._broadcast_rudp(RUDP_PROJECTILE_EXPLODE, w.bytes())
        if proj["data_id"] == loadouts.AIRDROP_FLARE:
            self._launch_airdrop((x, self.terrain.ground(x, z), z), AIRDROP_PACKAGE, 0.0, proj["owner"].player_id)
        stats = self.cfg.projectiles[proj["data_id"]]
        if stats.max_damage > 0.0:
            self.blast((x, y, z), stats.radius, stats.max_damage, stats.min_damage, proj["owner"], proj["data_id"])

    def blast(
        self,
        center: tuple[float, float, float],
        radius: float,
        max_dmg: float,
        min_dmg: float,
        owner: Participant | None,
        weapon_did: int,
        *,
        core: float = 0.0,
    ) -> None:
        x, y, z = center

        def falloff(gap: float) -> int:
            return int(max_dmg + (min_dmg - max_dmg) * max(0.0, gap - core) / (radius - core))

        for wall_id, wall in list(self.icewalls.items()):
            if math.dist(wall["pos"], center) <= radius:
                self.damage_icewall(wall_id, int(max_dmg * 0.5))
        for v in list(self.vehicles.values()):
            gap = math.dist(v.pos, center)
            if not v.is_dead and gap <= radius + 1.5:
                dmg = falloff(min(gap, radius)) if core else int(max_dmg * (1.0 - 0.6 * min(1.0, gap / (radius + 1.5))))
                self.damage_vehicle(v, dmg, owner, weapon_did)
        for zombie in list(self.zombies.values()):
            gap = math.dist(zombie.pos, center)
            if zombie.alive and gap <= radius:
                self._damage_zombie(zombie, int(max_dmg * (1.0 - gap / (radius + 1.0))), owner, weapon_did, HIT_BODY)
        for p in list(self.players.values()):
            if not p.alive or p.vehicle_id or p.physx_state in AIRBORNE_STATES:
                continue
            gap = math.dist(p.pos, center)
            if gap > radius or (gap > 1.5 and self._blast_blocked(p, x, y, z)):
                continue
            self._apply_damage(owner, p, falloff(gap), weapon_did, HIT_NONE)
            if self.ended:
                return

    def _blast_blocked(self, p: Participant, x: float, y: float, z: float) -> bool:
        if self.icewall_between(x, z, p.pos[0], p.pos[2]):
            return True
        return not self.terrain.has_sight(x, y + 0.9, z, p.pos[0], p.pos[1] + 1.1, p.pos[2])

    def _step_landmines(self, now: float) -> None:
        for mine in list(self.landmines.values()):
            if mine.mine_id not in self.landmines or now < mine.armed_at:
                continue
            if now >= mine.armed_at + LANDMINE_LIFE_S:
                self._remove_landmine(mine)
            elif self._runs_over(mine):
                self._explode_landmine(mine)
            elif not self._stands_on(mine):
                mine.stepped_on_at = None
            elif mine.stepped_on_at is None:
                mine.stepped_on_at = now
            elif now - mine.stepped_on_at >= LANDMINE_FUSE_S:
                self._explode_landmine(mine)
            if self.ended:
                return

    def _stands_on(self, mine: Landmine) -> bool:
        return any(
            p.alive
            and not p.vehicle_id
            and (p is mine.owner or p.team_id != mine.owner.team_id)
            and p.physx_state not in AIRBORNE_STATES
            and math.dist(p.pos, mine.pos) <= LANDMINE_TRIGGER_RADIUS
            for p in self.players.values()
        )

    def _runs_over(self, mine: Landmine) -> bool:
        return any(
            not v.is_dead
            and math.dist(v.pos, mine.pos) <= LANDMINE_TRIGGER_RADIUS
            and any(bot_ai.player_team_id(pid) != mine.owner.team_id for pid in v.seats if pid)
            for v in self.vehicles.values()
        )

    def _damage_landmine(self, mine: Landmine, dmg: int) -> None:
        mine.hp -= dmg
        if mine.hp <= 0:
            self._explode_landmine(mine)

    def _explode_landmine(self, mine: Landmine) -> None:
        self._remove_landmine(mine)
        stats = self.cfg.projectiles[LANDMINE]
        self.blast(mine.pos, stats.radius, stats.max_damage, stats.min_damage, mine.owner, LANDMINE)

    def _encode_landmine(self, mine: Landmine) -> bytes:
        w = BinWriter()
        w.u32(mine.owner.player_id)
        w.u32(mine.mine_id)
        w.u32(LANDMINE)
        w.u8(0)
        w.f32(max(0.0, mine.armed_at - time.monotonic()))
        w.vec3_pos(*mine.pos)
        return w.bytes()

    def _add_landmine(self, owner: Participant, pos: tuple[float, float, float]) -> None:
        mine = Landmine(self._alloc_uid(), owner, pos, time.monotonic() + LANDMINE_ARM_S)
        self.landmines[mine.mine_id] = mine
        self._broadcast_rudp(RUDP_LANDMINE_ADD, self._encode_landmine(mine))

    def _remove_landmine(self, mine: Landmine) -> None:
        if self.landmines.pop(mine.mine_id, None) is not None:
            w = BinWriter()
            w.u32(mine.mine_id)
            w.u8(LANDMINE_GONE)
            self._broadcast_rudp(RUDP_LANDMINE_DEL, w.bytes())

    def damage_vehicle(self, v: VehicleEntity, dmg: int, attacker: Participant | None, weapon_did: int) -> None:
        if v.is_dead or dmg <= 0:
            return
        if attacker is not None and any(bot_ai.player_team_id(pid) == attacker.team_id for pid in v.seats):
            return
        dealt = min(v.hp, v.kit.shielded(dmg))
        v.hp -= dealt
        if attacker is not None and v.seats:
            attacker.damage_dealt += dealt
        self._sync_vars(v.rep_id, (REP_UINT16, VPRI_CUR_HP, v.hp))
        riders = [self.players[pid] for pid in v.seats if pid in self.players]
        for rider in riders:
            bot_ai.notice_damage(self, rider, attacker, dealt)
        if v.hp > 0:
            return
        v.is_dead = True
        vw = BinWriter()
        vw.u16(v.vehicle_id)
        vw.u32(attacker.player_id if attacker else 0)
        vw.i32(weapon_did)
        vw.u32(0)
        self._broadcast_rudp(RUDP_VEHICLE_DEAD, vw.bytes())
        for missile_id in v.kit.rack.values():
            self._announce_missile_blast(missile_id, v.pos)
        v.kit = carparts.CarKit()
        self.blast_cause = tally.KILL_VEHICLE_EXPLODE
        for rider in riders:
            self._leave_vehicle(rider)
            if self.spec["is_speed"]:
                self._eliminate(rider, attacker, weapon_did, HIT_NONE)
            else:
                self._apply_damage(attacker, rider, 150, weapon_did, HIT_NONE)
            if self.ended:
                break
        self.blast_cause = 0

    def _send_car_kits(self, peer: PeerTransport) -> None:
        kits = [(v, v.kit.rows(self.elapsed)) for v in self.vehicles.values() if v.kit.items and not v.is_dead]
        if not kits:
            return
        w = BinWriter()
        w.i32(len(kits))
        for v, rows in kits:
            write_car_kit(w, v.vehicle_id, rows)
        peer.send_msg(RUDP_VEHICLE_INIT_INVENTORY, w.bytes())
        mounted = [self._mounted_row(v, rail, missile_id) for v, _rows in kits for rail, missile_id in v.kit.rack.items()]
        if mounted:
            peer.send_msg(RUDP_MISSILE_STATE_SYNC, encode_missile_states(mounted, self.tick_50hz()))

    def _driven_car(self, human: Participant) -> VehicleEntity | None:
        v = self.vehicles.get(human.vehicle_id)
        return v if v is not None and not v.is_dead and v.driver() == human.player_id else None

    def _on_vehicle_shape(self, peer: PeerTransport, human: Participant, r: BinReader) -> None:
        vehicle_id, shape = r.u16(), r.u8()
        if self._driven_car(human) is None or vehicle_id != human.vehicle_id:
            return
        w = BinWriter()
        w.u16(vehicle_id)
        w.u8(shape)
        self._broadcast_rudp(RUDP_VEHICLE_CHANGE_SHAPE, w.bytes(), exclude_aid=human.user_id)

    def _on_car_pickup(self, peer: PeerTransport, human: Participant, r: BinReader) -> None:
        v = self._driven_car(human)
        if r.u16() != human.vehicle_id or v is None:
            return
        r.u32()
        it = self.pickups.get(r.u32())
        if it is not None and self._within_reach(human, it.pos, CAR_PICKUP_REACH):
            self.collect_part(v, human, it)

    def wants_part(self, v: VehicleEntity, data_id: int) -> bool:
        if data_id == carparts.REPAIR:
            return v.hp < v.max_hp
        slot = carparts.PART_SLOTS.get(data_id)
        return data_id in carparts.PARTS and (slot is None or not v.kit.has(slot))

    def collect_part(self, v: VehicleEntity, p: Participant, it: PickupItem) -> None:
        if it.container_type != CONTAINER_INSTANT or not self.wants_part(v, it.data_id) or not self.pick_up(p, it):
            return
        if (it.pos[0], it.pos[2]) in self.part_spots:
            delay = PART_RESPAWN_ZOMBIE_S if self.spec["has_zombies"] else PART_RESPAWN_S
            self.part_respawns.append((self.elapsed + delay, it.pos[0], it.pos[2]))
        kit, uid = v.kit, it.unique_id
        if it.data_id == carparts.REPAIR:
            self._announce_car_item(v, uid, it.data_id, 1)
            self._announce_car_item_left(v, uid, 0)
            self._repair_car(v, carparts.REPAIR_HP)
        elif it.data_id in carparts.PART_SLOTS:
            kit.fit(uid, it.data_id)
            self._announce_car_item(v, uid, it.data_id, 1)
            w = BinWriter()
            w.u16(v.vehicle_id)
            w.u8(carparts.PART_SLOTS[it.data_id])
            w.u32(0)
            w.u32(uid)
            w.u32(it.data_id)
            w.u32(0)
            self._broadcast_rudp(RUDP_VEHICLE_EQUIPMENT_CHANGED, w.bytes())
        else:
            uid = kit.stack(uid, it.data_id, it.count)
            self._announce_car_item(v, uid, it.data_id, kit.items[uid][1])
        w = BinWriter()
        w.vec3_pos(*it.pos)
        w.u32(it.data_id)
        w.u32(v.vehicle_id)
        self._broadcast_rudp_near(RUDP_VEHICLE_PICKUP_SOUND, w.bytes(), it.pos[0], it.pos[2])

    def _announce_car_item(self, v: VehicleEntity, uid: int, data_id: int, count: int) -> None:
        w = BinWriter()
        w.u16(v.vehicle_id)
        w.u32(uid)
        w.u32(data_id)
        w.u32(count)
        w.u32(0)
        self._broadcast_rudp(RUDP_VEHICLE_PICKUP_INVENTORY, w.bytes())

    def _announce_car_item_left(self, v: VehicleEntity, uid: int, left: int) -> None:
        w = BinWriter()
        w.u16(v.vehicle_id)
        w.u32(uid)
        w.u32(left)
        self._broadcast_rudp(RUDP_VEHICLE_DROP_INVENTORY, w.bytes())

    def _repair_car(self, v: VehicleEntity, amount: int) -> None:
        v.hp = min(v.max_hp, v.hp + amount)
        self._sync_vars(v.rep_id, (REP_UINT16, VPRI_CUR_HP, v.hp))

    def _on_car_try_use(self, peer: PeerTransport, human: Participant, r: BinReader) -> None:
        v = self._driven_car(human)
        uid = r.u32()
        if v is not None and v.kit.items.get(uid, (0, 0))[0] == carparts.REPAIR_KIT:
            self.start_car_repair(v, human)

    def start_car_repair(self, v: VehicleEntity, p: Participant) -> None:
        v.kit.repair_started_at = self.elapsed
        w = BinWriter()
        w.u32(p.player_id)
        w.u32(carparts.REPAIR_KIT)
        w.u32(self.tick_ms())
        self._broadcast_rudp(RUDP_VEHICLE_TRYUSE_INVENTORY, w.bytes(), exclude_aid=p.user_id)

    def _on_car_cancel_use(self, peer: PeerTransport, human: Participant, r: BinReader) -> None:
        v = self._driven_car(human)
        if v is None or v.kit.repair_started_at is None:
            return
        v.kit.repair_started_at = None
        w = BinWriter()
        w.u32(human.player_id)
        w.u32(carparts.REPAIR_KIT)
        self._broadcast_rudp(RUDP_VEHICLE_CANCELUSE_INVENTORY, w.bytes(), exclude_aid=human.user_id)

    def _on_car_use(self, peer: PeerTransport, human: Participant, r: BinReader) -> None:
        v = self._driven_car(human)
        if v is None:
            return
        data_id = v.kit.items.get(r.u32(), (0, 0))[0]
        if data_id == carparts.REPAIR_KIT:
            self.finish_car_repair(v)
        elif data_id in carparts.COOLDOWN_S and v.kit.start(data_id, self.elapsed):
            if data_id == carparts.JUMP and v.hp >= carparts.JUMP_MIN_HP:
                self._repair_car(v, -carparts.JUMP_HP_COST)

    def finish_car_repair(self, v: VehicleEntity) -> None:
        started, uid = v.kit.repair_started_at, v.kit.uid_of(carparts.REPAIR_KIT)
        if started is None or not uid or self.elapsed - started < carparts.REPAIR_KIT_S - 0.5:
            return
        v.kit.repair_started_at = None
        self._announce_car_item_left(v, uid, v.kit.spend(uid))
        self._repair_car(v, carparts.REPAIR_KIT_HP)

    def _on_missile_fire(self, peer: PeerTransport, human: Participant, r: BinReader) -> None:
        v = self._driven_car(human)
        target_id, target_type, launcher, rail = r.u32(), r.u8(), r.u32(), r.u8()
        pos, heading, velocity, aim = r.vec3_pos(), r.vec3(), r.vec3(), r.vec3_pos()
        if v is None or launcher != v.kit.slots.get(carparts.SLOT_LAUNCHER) or math.dist(pos, v.pos) > CAR_PICKUP_REACH:
            return
        self.launch_missile(v, human, rail, pos, heading, math.hypot(*velocity), target_id, target_type, aim)

    def launch_missile(
        self,
        v: VehicleEntity,
        owner: Participant,
        rail: int,
        pos: tuple[float, float, float],
        heading: tuple[float, float, float],
        launch_speed: float,
        target_id: int,
        target_type: int,
        aim: tuple[float, float, float],
    ) -> None:
        missile_id = v.kit.rack.pop(rail, None)
        if missile_id is None:
            return
        uid = v.kit.uid_of(carparts.MISSILE)
        self._announce_car_item_left(v, uid, v.kit.spend(uid))
        v.kit.next_load_t = self.elapsed + carparts.RELOAD_S
        self.missiles[missile_id] = carparts.Missile(
            missile_id, owner.player_id, v.vehicle_id, list(pos), carparts.direction((0.0, 0.0, 0.0), heading),
            min(carparts.TOP_SPEED, launch_speed), target_id, target_type, aim,
        )

    @staticmethod
    def _mounted_row(v: VehicleEntity, rail: int, missile_id: int) -> tuple:
        still = (0.0, 0.0, 0.0)
        state = carparts.STATE_MOUNTED | rail
        return missile_id, state, v.vehicle_id, carparts.TARGET_VEHICLE, carparts.FLIGHT_S, tuple(v.pos), (0.0, 0.0, 1.0), still

    def _load_racks(self) -> None:
        loaded = []
        for v in self.vehicles.values():
            rail = v.kit.free_rail()
            if rail is None or v.is_dead or self.elapsed < v.kit.next_load_t:
                continue
            v.kit.rack[rail] = self._alloc_uid()
            loaded.append(self._mounted_row(v, rail, v.kit.rack[rail]))
        if loaded:
            self._broadcast_rudp(RUDP_MISSILE_STATE_SYNC, encode_missile_states(loaded, self.tick_50hz()))

    def _missile_goal(self, missile: carparts.Missile) -> tuple[float, float, float] | None:
        for prey in (self.vehicles, self.zombies, self.players):
            target = prey.get(missile.target_id)
            if target is not None:
                return target.pos[0], target.pos[1] + 0.8, target.pos[2]
        if missile.target_id or math.dist(missile.pos, missile.aim) > carparts.LOCK_RANGE:
            return None
        return missile.aim

    def _missile_hits(self, missile: carparts.Missile, before: tuple[float, float, float]) -> bool:
        x, y, z = missile.pos
        if missile.age >= carparts.FLIGHT_S or y <= self.terrain.ground(x, z) + 0.2:
            return True
        if any(
            math.dist(v.pos, missile.pos) <= carparts.MISSILE_LENGTH + 1.0
            for v in self.vehicles.values() if not v.is_dead and v.vehicle_id != missile.car_id
        ):
            return True
        if any(math.dist(zombie.pos, missile.pos) <= carparts.MISSILE_LENGTH for zombie in self.zombies.values()):
            return True
        return not self.terrain.has_sight(*before, x, y, z)

    def _announce_missile_blast(self, missile_id: int, pos) -> None:
        w = BinWriter()
        w.u32(missile_id)
        w.u16(carparts.MISSILE_CONFIG_ID)
        w.vec3_pos(*pos)
        self._broadcast_rudp(RUDP_MISSILE_EXPLODE, w.bytes())

    def _step_missiles(self, dt: float) -> None:
        if not self.spec["is_speed"]:
            return
        self._load_racks()
        flying = []
        for missile in list(self.missiles.values()):
            before = tuple(missile.pos)
            missile.fly(self._missile_goal(missile), dt)
            if self._missile_hits(missile, before):
                del self.missiles[missile.missile_id]
                self._announce_missile_blast(missile.missile_id, missile.pos)
                self.blast(
                    tuple(missile.pos), carparts.BLAST_RADIUS, carparts.CORE_DAMAGE, carparts.EDGE_DAMAGE,
                    self.players.get(missile.owner_id), 0, core=carparts.CORE_RADIUS,
                )
                if self.ended:
                    return
                continue
            flying.append((
                missile.missile_id, 0, missile.target_id, missile.target_type, carparts.FLIGHT_S - missile.age,
                tuple(missile.pos), missile.heading, missile.velocity,
            ))
        if flying:
            self._broadcast_rudp(RUDP_MISSILE_STATE_SYNC, encode_missile_states(flying, self.tick_50hz()), reliable=False)

    def pick_up(self, p: Participant, it: PickupItem) -> bool:
        if it.bounty_owner not in (0, p.player_id) or self.pickups.pop(it.unique_id) is None:
            return False
        self._broadcast_rudp(
            RUDP_DEL_PICKUP,
            encode_del_pickup(it.unique_id, it.data_id, it.count, it.container_obj_id, it.container_type),
        )
        if it.container_type in AIRDROP_CONTAINERS.values() and (p.player_id, it.container_obj_id) not in self.looted_airdrops:
            self.looted_airdrops.add((p.player_id, it.container_obj_id))
            p.tally.add(tally.AIRDROP)
            if self.airdrop_callers.get(it.container_obj_id) == p.player_id:
                p.tally.add(tally.CAREPACKAGE)
        return True

    def bot_collect(self, bot: Participant, it: PickupItem, slot: int | None) -> None:
        if not self.pick_up(bot, it):
            return
        if it.data_id in MUSHROOM_ENERGY:
            self._eat_mushroom(bot, it.data_id)
            return
        if slot is not None:
            old = next(((s, d, u) for s, d, u in bot.equipments if s == slot and d > 1), None)
            if old is not None:
                did, cnt, rtv = bot.inventory.pop(old[2], (old[1], 1, 0))
                self.drop_item(bot, did, cnt, rtv)
            bot.inventory[it.unique_id] = (it.data_id, it.count, it.runtime_value)
            self._equip_item(bot, slot, it.unique_id, it.data_id, it.runtime_value)
            return
        self._stack_item(bot, it)

    def _stack_item(self, p: Participant, it: PickupItem) -> int:
        if it.data_id < 300 or it.data_id in STACKABLE:
            for uid, (did, cnt, rtv) in p.inventory.items():
                if did == it.data_id and did not in WEAPON_META:
                    p.inventory[uid] = (did, cnt + it.count, rtv)
                    return uid
        p.inventory[it.unique_id] = (it.data_id, it.count, it.runtime_value)
        return it.unique_id

    def _eat_mushroom(self, p: Participant, data_id: int) -> None:
        p.ep = min(p.max_ep, p.ep + MUSHROOM_ENERGY[data_id])
        p.tally.add(tally.ITEM_COLLECT, 1, data_id)
        self._sync_vars(p.rep_id, (REP_UINT8, PRI_CUR_EP, min(255, p.ep)))

    def heal(self, p: Participant, amount: int) -> None:
        p.hp = min(p.max_hp, p.hp + amount)
        self.sync_hp(p)
        hw = BinWriter()
        hw.u32(p.player_id)
        self._broadcast_rudp(UDP_PLAYER_HEAL, hw.bytes(), reliable=False)

    def drop_item(self, p: Participant, data_id: int, count: int, runtime_value: int = 0) -> None:
        uid = self._alloc_uid()
        pos = (p.pos[0], p.pos[1], p.pos[2])
        if p.is_bot:
            for _ in range(6):
                x = p.pos[0] + random.uniform(-0.9, 0.9)
                z = p.pos[2] + random.uniform(-0.9, 0.9)
                if self.terrain.is_walkable(x, z):
                    pos = (x, self.terrain.ground(x, z), z)
                    break
        self._place_drop(PickupItem(uid, data_id, count, pos, runtime_value=runtime_value))

    def _place_drop(self, it: PickupItem) -> None:
        self.pickups[it.unique_id] = it
        self._broadcast_rudp(RUDP_ADD_PICKUP, self._enc_add_pickup(it))

    def broadcast_item_use(self, bot: Participant, data_id: int, starting: bool) -> None:
        if starting:
            self._broadcast_try_use(bot, data_id, self.tick_50hz())
        else:
            self._broadcast_cancel_use(bot, data_id)
        if data_id in HEAL_AMOUNTS:
            state = ACTION_START if starting else ACTION_END
            self._broadcast_action(bot, state, ACTION_USE_MEDKIT, HEAL_PREPARE_MS.get(data_id, 0) if starting else 0)

    def broadcast_bot_fire(self, bot: Participant, firing: bool) -> None:
        if firing:
            self._end_bot_fire(bot.player_id)
            fire = self._write_fire(bot.player_id, 1)
            self._broadcast_rudp_near(RUDP_START_FIRE, fire, bot.pos[0], bot.pos[2], FIRE_AUDIBLE_RANGE)
        else:
            stats = self.cfg.weapon_stats.get(bot.inventory.get(bot.item_on_hand, (0, 0, 0))[0])
            tail = max(0.1, stats.interval * 0.5) if stats else 0.1
            self.fire_stops[bot.player_id] = self.elapsed + tail

    def _step_fire_stops(self) -> None:
        for pid in [pid for pid, due in self.fire_stops.items() if self.elapsed >= due]:
            self._end_bot_fire(pid)

    def _end_bot_fire(self, player_id: int) -> None:
        if self.fire_stops.pop(player_id, None) is None:
            return
        bot = self.players[player_id]
        clip = bot.inventory.get(bot.item_on_hand, (0, 0, 0))[2]
        self._broadcast_rudp(RUDP_STOP_FIRE, self._write_stop_fire(player_id, min(255, clip)))

    def bot_swing(self, bot: Participant) -> None:
        self.broadcast_bot_fire(bot, True)
        self.broadcast_bot_fire(bot, False)

    def bot_hit(self, bot: Participant, entity: Participant | ZombieEntity, dmg: float, weapon_did: int, part: tuple[int, float]) -> None:
        hit_part, scale = part
        amount = max(1, int(dmg * scale))
        if isinstance(entity, ZombieEntity):
            self._damage_zombie(entity, amount, bot, weapon_did, hit_part)
            return
        vehicle = self.vehicles.get(entity.vehicle_id)
        if vehicle is not None and not vehicle.is_dead:
            self.damage_vehicle(vehicle, amount, bot, weapon_did)
        else:
            self._apply_damage(bot, entity, amount, weapon_did, hit_part)

    def yaw_quat(self, yaw: float) -> tuple[float, float, float, float]:
        return yaw_to_quat(yaw)

    def bot_play_emote(self, bot: Participant, emote_id: int) -> None:
        self._broadcast_rudp(RUDP_EMOTION_ANIMATION, self._write_emotion(bot.player_id, emote_id), reliable=True)

    def _step_icewalls(self, now: float) -> None:
        for wall_id, wall in list(self.icewalls.items()):
            if now - wall["created_at"] >= ICEWALL_LIFETIME_S:
                self._remove_icewall(wall_id)

    def bot_start_reload(self, bot: Participant, reload_speed: float = 1.0) -> None:
        rw = BinWriter()
        rw.u32(bot.player_id)
        rw.f32(reload_speed)
        self._broadcast_rudp_near(RUDP_START_RELOAD, rw.bytes(), bot.pos[0], bot.pos[2], 140.0, reliable=True)

    def bot_finish_reload(self, bot: Participant, wuid: int, clip: int) -> None:
        if wuid in bot.inventory:
            did, cnt, _ = bot.inventory[wuid]
            bot.inventory[wuid] = (did, cnt, clip)
        sr = BinWriter()
        sr.u32(bot.player_id)
        sr.i32(clip)
        self._broadcast_rudp_near(RUDP_STOP_RELOAD, sr.bytes(), bot.pos[0], bot.pos[2], 140.0, reliable=True)

    def _seat_player(self, v: VehicleEntity, p: Participant, seat: int) -> None:
        self._leave_vehicle(p)
        v.seats[p.player_id] = seat
        p.vehicle_id = v.vehicle_id
        p.seat_id = seat
        p.vehicle_data_id = v.data_id
        gw = BinWriter()
        gw.u16(v.vehicle_id)
        gw.u32(p.player_id)
        gw.u8(seat)
        self._broadcast_rudp(RUDP_GETON_VEHICLE, gw.bytes())

    def _leave_vehicle(self, p: Participant) -> None:
        vid = p.vehicle_id
        if not vid:
            return
        p.vehicle_id = 0
        p.seat_id = 0
        p.vehicle_data_id = 0
        v = self.vehicles.get(vid)
        if v is not None:
            v.seats.pop(p.player_id, None)
            v.vel = (0.0, 0.0, 0.0)
            v.moved = True
            if p.is_bot:
                side = self.terrain.nearest_walkable(v.pos[0] + 1.8, v.pos[2], 6.0)
                p.pos = [side[0], self.terrain.ground(*side), side[1]]
        gw = BinWriter()
        gw.u16(vid)
        gw.u32(p.player_id)
        self._broadcast_rudp(RUDP_GETOFF_VEHICLE, gw.bytes())

    def set_parachute_state(self, v: VehicleEntity, state: int) -> None:
        v.parachute_state = state
        self._sync_vars(v.rep_id, (REP_UINT8, VPRI_PARACHUTE_STATE, state))

    def _damage_zombie(self, z: ZombieEntity, dmg: int, attacker: Participant | None, weapon_did: int, hit_part: int) -> None:
        if not z.alive:
            return
        dealt = min(z.hp, dmg)
        z.hp -= dealt
        if attacker is not None:
            attacker.damage_dealt += dealt
        if z.hp <= 0:
            self._kill_zombie(z, attacker, weapon_did, hit_part)

    def _kill_zombie(self, z: ZombieEntity, killer: Participant | None, weapon_did: int, hit_part: int) -> None:
        z.alive = False
        dw = BinWriter()
        dw.u32(z.ai_id)
        dw.u32(killer.player_id if killer else 0)
        dw.i32(weapon_did)
        dw.u8(hit_part)
        self._broadcast_rudp(RUDP_AI_DEAD, dw.bytes())
        if killer is None:
            return
        pos = (z.pos[0], self.terrain.ground(z.pos[0], z.pos[2]), z.pos[2])
        if self.spec["is_speed"]:
            if random.random() < 0.6:
                self._drop_container(CONTAINER_INSTANT, pos, [carparts.random_part()])
        elif z.ai_type == AI_BOSS_TYRANT:
            self._drop_container(CONTAINER_AIRDROP, pos, self.cfg.loot.airdrop())
        else:
            for did, count in self.cfg.loot.roll(random.choice(ZOMBIE_DROPS), 0.1):
                self._place_drop(PickupItem(self._alloc_uid(), did, count, pos, runtime_value=self._runtime_value(did)))
        del self.zombies[z.ai_id]

    def _step_zombies(self, dt: float) -> None:
        if not self.spec["has_zombies"]:
            return
        if self.elapsed >= self.next_zombie_wave_t and len(self.zombies) < 24:
            self.next_zombie_wave_t = self.elapsed + 30.0
            rows = [
                (z.ai_id, tuple(z.pos), z.facing, z.ai_type, PHYSX_WALKING, 99)
                for z in self._spawn_zombie_wave(8)
            ]
            if rows:
                self._broadcast_rudp(RUDP_AI_CREATE_BATCH, encode_ai_create_batch(rows))
        prey = [p for p in self.players.values() if p.fighting_fit and p.physx_state not in AIRBORNE_STATES]
        states = []
        for z in list(self.zombies.values()):
            target = min(prey, key=lambda q: math.dist(q.pos, z.pos), default=None)
            if target is not None and target.alive:
                self._step_zombie(z, target, dt)
                if self.ended:
                    return
            if z.alive:
                states.append((z.ai_id, tuple(z.pos), z.facing, PHYSX_WALKING))
        if states:
            tick = self.tick_50hz()
            for i in range(0, len(states), 30):
                self._broadcast_rudp(UDP_AI_STATE_SYNC, encode_ai_states(states[i:i + 30], tick), reliable=False)

    def _spawn_pets(self) -> None:
        for p in self.players.values():
            pet = p.profile.get("pet")
            if pet:
                self.pets[p.player_id] = companions.Companion(
                    p.rep_id, int(pet["id"]), p.player_id, str(pet["name"]), int(pet["level"]), list(p.pos)
                )

    def _step_pets(self, dt: float) -> None:
        now = self.elapsed
        for player_id, pet in list(self.pets.items()):
            owner = self.players.get(player_id)
            if owner is None or not owner.alive:
                del self.pets[player_id]
                self._broadcast_rudp(RUDP_PET_DELETE, struct.pack("<II", pet.pet_id, player_id))
            elif owner.physx_state in (PHYSX_PARACHUTING, PHYSX_SKYDIVING):
                pet.hide(owner.pos, companions.PARACHUTE)
            elif owner.vehicle_id or owner.physx_state != PHYSX_WALKING:
                pet.hide(owner.pos, companions.INVISIBLE)
            else:
                pet.follow(owner.pos, now, dt)
        if self.pets and now >= self.next_pet_sync_t:
            self.next_pet_sync_t = now + companions.SYNC_INTERVAL_S
            for aid, peer in list(self.peers.items()):
                viewer = self.players.get(self.aid_to_pid.get(aid, 0))
                if viewer is not None:
                    self._send_pets(peer, viewer.pos)

    def _send_pets(self, peer: PeerTransport, center: list[float]) -> None:
        near = [pet for pet in self.pets.values() if math.hypot(pet.pos[0] - center[0], pet.pos[2] - center[2]) <= PET_SYNC_RANGE]
        if not near:
            return
        near.sort(key=lambda pet: math.dist(pet.pos, center))
        w = BinWriter()
        w.u32(self.tick_50hz())
        w.i32(len(near[:MAX_SYNCED_PETS]))
        for pet in near[:MAX_SYNCED_PETS]:
            w.u8(pet.pet_id)
            w.u8(pet.action)
            w.u8(0)
            w.vec3_pos(*pet.pos)
            w.vec3(pet.forward[0], 0.0, pet.forward[1])
        peer.send_msg(UDP_PET_STATE_SYNC, w.bytes(), reliable=False)

    def _on_pet_action(self, peer: PeerTransport, human: Participant, r: BinReader) -> None:
        pet, action = self.pets.get(human.player_id), r.u8()
        if pet is not None and action >= companions.CUTE:
            pet.perform(action, self.elapsed)

    def _step_zombie(self, z: ZombieEntity, target: Participant, dt: float) -> None:
        dist = math.hypot(target.pos[0] - z.pos[0], target.pos[2] - z.pos[2])
        reach = ZOMBIE_REACH_CAR if target.vehicle_id else ZOMBIE_REACH
        z.next_attack_t -= dt
        if z.strike_at is not None:
            if self.elapsed >= z.strike_at:
                z.strike_at = None
                if dist <= reach + ZOMBIE_REACH_SLACK and abs(target.pos[1] - z.pos[1]) <= 2.0:
                    self._land_zombie_hit(z, target)
            return
        if dist > ZOMBIE_SENSE_RANGE:
            return
        if dist > reach:
            self._walk_zombie(z, target, dist, dt)
            return
        if abs(target.pos[1] - z.pos[1]) > 2.0:
            return
        z.rot_y = bot_ai.heading(z.pos[0], z.pos[2], target.pos[0], target.pos[2])
        if z.ai_type == AI_ZOMBIE_EXPLOSIVE:
            self._kill_zombie(z, None, 0, HIT_BODY)
            self.zombies.pop(z.ai_id, None)
            self.blast(tuple(z.pos), 4.0, 60.0, 20.0, None, 0)
        elif z.next_attack_t <= 0.0:
            z.next_attack_t = ZOMBIE_ATTACK_EVERY_S
            z.strike_at = self.elapsed + AI_ATTACK_MS / 2000.0
            self._show_zombie_attack(z, target)

    def _land_zombie_hit(self, z: ZombieEntity, target: Participant) -> None:
        dmg = 40 if z.ai_type == AI_BOSS_TYRANT else 14
        if target.vehicle_id:
            self.damage_vehicle(self.vehicles[target.vehicle_id], dmg, None, 0)
        else:
            self._apply_damage(None, target, dmg, 0, HIT_BODY)

    def _show_zombie_attack(self, z: ZombieEntity, target: Participant) -> None:
        now_ms = self.tick_ms()
        w = BinWriter()
        w.u32(z.ai_id)
        w.u32(now_ms)
        w.u8(AI_SKILL_MELEE)
        for _ in range(4):
            w.u16(0)
        w.i32(1)
        w.u32(now_ms)
        w.u32(now_ms + AI_ATTACK_MS)
        w.u8(AI_SKILL_PHASE_ATTACK)
        w.vec3_pos(*z.pos)
        w.vec3_pos(*target.pos)
        self._broadcast_rudp_near(RUDP_SYNC_AI_SKILL, w.bytes(), z.pos[0], z.pos[2])

    def _walk_zombie(self, z: ZombieEntity, target: Participant, dist: float, dt: float) -> None:
        speed = {AI_ZOMBIE_EXPLOSIVE: 4.0, AI_BOSS_TYRANT: 2.8}.get(z.ai_type, 3.3)
        z.next_move_t -= dt
        if not z.path or z.next_move_t <= 0.0:
            z.next_move_t = 1.2 if dist < 35.0 else 2.5
            z.path = self.terrain.find_path(z.pos[0], z.pos[2], target.pos[0], target.pos[2], 500, 24.0)
            if z.path:
                self._broadcast_zombie_path(z, speed)
        x, zz, heading = bot_ai.follow_path(self.terrain, z.pos[0], z.pos[2], z.path, speed * dt)
        if heading is not None:
            z.pos = [x, self.terrain.ground(x, zz), zz]
            z.rot_y = heading

    def _broadcast_zombie_path(self, z: ZombieEntity, speed: float) -> None:
        now_ms = self.tick_ms()
        nodes = []
        x, zz, travelled = z.pos[0], z.pos[2], 0.0
        for seq, (nx, nz) in enumerate(z.path[:8], start=1):
            travelled += math.hypot(nx - x, nz - zz)
            nodes.append(((nx, self.terrain.ground(nx, nz), nz), now_ms + int(travelled / speed * 1000), seq))
            x, zz = nx, nz
        dx, dz = z.path[0][0] - z.pos[0], z.path[0][1] - z.pos[2]
        length = max(0.01, math.hypot(dx, dz))
        z.path_id += 1
        move = encode_sync_ai_move(
            z.ai_id, PHYSX_WALKING, tuple(z.pos), z.facing,
            (dx / length, dz / length), int(speed * 100), now_ms, z.path_id, nodes,
        )
        self._broadcast_rudp(UDP_SYNC_AI_MOVE, move, reliable=False)

    def _step_events(self, dt: float) -> None:
        if not self.spec["is_speed"]:
            self._step_airdrops()
            self._step_danger_zone()
        else:
            self._respawn_parts()

    def _respawn_parts(self) -> None:
        while self.part_respawns and self.part_respawns[0][0] <= self.elapsed:
            _due, x, z = self.part_respawns.pop(0)
            if not self.zone.is_outside(x, z):
                self._drop_container(CONTAINER_INSTANT, (x, self.terrain.ground(x, z), z), [carparts.random_part()])

    def _airdrop_spot(self) -> tuple[float, float] | None:
        reach = max(20.0, min(500.0, self.zone.inner_radius * 0.8))
        for _ in range(30):
            spot = self.terrain.random_land(self.zone.inner_center[0], self.zone.inner_center[1], reach)
            if spot and self.terrain.has_room(*spot, 1.8) and not self.terrain.is_covered(*spot):
                return spot
        return None

    def _step_airdrops(self) -> None:
        if self.elapsed >= self.next_airdrop_t and self.supply_drops < MAX_AIRDROPS and self.zone.inner_radius > 30.0:
            self.next_airdrop_t = self.elapsed + (80.0 if self.spec["is_rush"] else 120.0)
            spot = self._airdrop_spot()
            if spot is not None:
                ground = (spot[0], self.terrain.ground(*spot), spot[1])
                self.supply_drops += 1
                self._launch_airdrop(ground, AIRDROP_NORMAL, AIRDROP_FLIGHT_S * 0.5, 0)
                sw = BinWriter()
                sw.vec3_pos(*ground)
                sw.u32(int(AIRDROP_FLIGHT_S))
                sw.i8(AIRDROP_NORMAL)
                self._broadcast_rudp(RUDP_AIRDROP_START, sw.bytes())
        falling = []
        for ad_id, drop in list(self.airdrops.items()):
            fallen = (self.elapsed - drop["release_at"]) * AIRDROP_FALL_SPEED
            if fallen < 0.0:
                continue
            drop["height"] = max(0.0, drop["from_height"] - fallen)
            if drop["height"] <= 0.0:
                self.landed_airdrops[ad_id] = self.airdrops.pop(ad_id)
                self.airdrop_callers[self._drop_container(AIRDROP_CONTAINERS[drop["kind"]], drop["pos"], self.cfg.loot.airdrop())] = drop["caller"]
            falling.append((ad_id, drop))
        if falling:
            w = BinWriter()
            w.i32(len(falling))
            for ad_id, drop in falling:
                self._write_airdrop(w, ad_id, drop)
            w.u32(self.tick_50hz())
            self._broadcast_rudp(UDP_AIRDROP_STATE_SYNC, w.bytes(), reliable=False)

    def _care_packages(self) -> int:
        flares = sum(proj["data_id"] == loadouts.AIRDROP_FLARE for proj in self.projectiles)
        return flares + sum(drop["kind"] == AIRDROP_PACKAGE for drop in self.airdrops.values())

    def _launch_airdrop(self, ground: tuple[float, float, float], kind: int, delay: float, caller: int) -> None:
        height = loadouts.CARE_PACKAGE_HEIGHT if kind == AIRDROP_PACKAGE else AIRDROP_HEIGHT
        self.airdrops[self.next_airdrop_id] = {
            "pos": ground, "kind": kind, "caller": caller, "from_height": height, "height": height, "release_at": self.elapsed + delay,
        }
        self.next_airdrop_id += 1

    @staticmethod
    def _write_airdrop(w: BinWriter, ad_id: int, drop: dict) -> None:
        x, y, z = drop["pos"]
        w.u32(ad_id)
        w.vec3_pos(x, y + drop["height"], z)
        w.quat(0.0, 0.0, 0.0, 1.0)
        w.vec3(0.0, -AIRDROP_FALL_SPEED if drop["height"] > 0.0 else 0.0, 0.0)
        w.u8(drop["kind"])

    def _send_landed_airdrops(self, peer: PeerTransport) -> None:
        if not self.landed_airdrops:
            return
        w = BinWriter()
        w.i32(len(self.landed_airdrops))
        for ad_id, drop in self.landed_airdrops.items():
            self._write_airdrop(w, ad_id, drop)
        w.i32(0)
        w.u32(self.tick_50hz())
        peer.send_msg(RUDP_AIRDROP_REENTER, w.bytes())

    def _encode_danger(self, danger: DangerZone) -> bytes:
        bw = BinWriter()
        bw.vec2_pos(danger.x, danger.z)
        bw.u8(danger.radius)
        bw.i32(max(0, int((danger.ends_at - self.elapsed) * 1000)))
        bw.i32(len(danger.bombs))
        for bomb in danger.bombs:
            bw.vec2_pos(bomb.x, bomb.z)
            bw.u8(int(BOMB_RADIUS))
            bw.i32(max(0, int((bomb.at_s - self.elapsed) * 1000)))
        return bw.bytes()

    def _step_danger_zone(self) -> None:
        if self.danger is not None:
            for bomb in self.danger.due(self.elapsed):
                self._drop_bomb(bomb.x, bomb.z)
                if self.ended:
                    return
            if self.elapsed >= self.danger.ends_at:
                self.danger = None
            return
        if self.elapsed < self.next_bomb_t or self.spec["is_rush"] or self.zone.stage > 3:
            return
        self.next_bomb_t = self.elapsed + random.uniform(95.0, 140.0)
        self.danger = DangerZone.place(self.terrain, self.zone, self.elapsed)
        if self.danger is not None:
            self._broadcast_rudp(RUDP_BOMB, self._encode_danger(self.danger))

    def _drop_bomb(self, x: float, z: float) -> None:
        scale = self.spec["player_max_hp"] / 200.0
        y = self.terrain.ground(x, z)
        for v in list(self.vehicles.values()):
            if not v.is_dead and math.hypot(v.pos[0] - x, v.pos[2] - z) <= BOMB_RADIUS + 1.0:
                self.damage_vehicle(v, 200, None, 0)
                if self.ended:
                    return
        for p in list(self.players.values()):
            if not p.alive or p.vehicle_id or p.physx_state in AIRBORNE_STATES:
                continue
            gap = math.hypot(p.pos[0] - x, p.pos[2] - z)
            if gap > BOMB_RADIUS or p.pos[1] < y - 3.0 or self.terrain.is_covered(p.pos[0], p.pos[2]):
                continue
            self._apply_damage(None, p, int((150.0 - 110.0 * gap / BOMB_RADIUS) * scale), 0, HIT_NONE)
            if self.ended:
                return

    def _broadcast_player_states(self) -> None:
        in_battle = self.room_type == ROOM_BATTLE
        match_time = self.tick_ms() if in_battle else max(1000, (self.waiting_countdown_s - self.elapsed_s()) * 1000)
        tick = self.tick_50hz()
        rows = [
            (p.player_id, tuple(p.pos), tuple(p.vel), p.rot[1], p.aim_xz, p.physx_state, p.physx_pose, 0)
            for p in self.players.values()
            if p.alive or not in_battle
        ]
        for aid, peer in self.peers.items():
            own_pid = self.aid_to_pid.get(aid, 0)
            states = [row for row in rows if row[0] != own_pid]
            for i in range(0, len(states), 20):
                peer.send_msg(
                    UDP_PLAYER_STATE_SYNC_V2,
                    encode_optimize_player_states(match_time, states[i:i + 20], tick),
                    reliable=False,
                )

    def _broadcast_vehicle_states(self) -> None:
        moved = [v for v in self.vehicles.values() if v.moved]
        if not moved:
            return
        tick = self.tick_50hz()
        for aid, peer in self.peers.items():
            own_pid = self.aid_to_pid.get(aid, 0)
            rows = [
                (v.vehicle_id, tuple(v.pos), v.quat, v.driving_op, v.vel)
                for v in moved if v.driver() != own_pid
            ]
            for i in range(0, len(rows), 20):
                peer.send_msg(UDP_VEHICLE_STATE_SYNC, encode_vehicle_states(rows[i:i + 20], tick), reliable=False)
        for v in moved:
            v.moved = False

    def _send_spectator_ranks(self) -> None:
        w = BinWriter()
        w.i32(len(self.players))
        for p in self.players.values():
            w.u32(p.player_id)
            w.i32(p.final_rank)
        for aid, peer in self.peers.items():
            if aid in self.spectators:
                peer.send_msg(RUDP_PLAYER_RANK, w.bytes())

    def _finish_match(self) -> None:
        if self.ended:
            return
        self.ended = True
        for p in self.players.values():
            if p.alive:
                p.final_rank = 1
            else:
                p.final_rank = p.final_rank or 2
        winners = {p.team_id for p in self.players.values() if p.alive}
        for p in self.players.values():
            if p.team_id in winners:
                p.final_rank = 1
        self._send_spectator_ranks()
        self._broadcast_rudp(RUDP_MATCH_END, b"")
        for aid, _ in self.humans:
            p = self.players.get(self.aid_to_pid.get(aid, 0))
            if p is not None:
                self._settle(p)
        self.server.release_room(self)


class BattleServer:

    def __init__(
        self,
        host: str = "0.0.0.0",
        port: int = 18790,
        config_path: Path | None = None,
        *,
        on_match_result: Callable[[int, dict], dict] | None = None,
        on_match_report: Callable[[int, int, bytes], None] | None = None,
        on_push_tcp: Callable[[int, int, int, bytes], None] | None = None,
        on_custom_closed: Callable[[int], None] | None = None,
    ) -> None:
        self.host = host
        self.port = port
        if config_path is None:
            config_path = Path(__file__).resolve().parent / "assets" / "battle-scenes.json"
        self.cfg = BattleConfig(config_path)
        self.on_match_result = on_match_result
        self.on_match_report = on_match_report
        self.on_push_tcp = on_push_tcp
        self.on_custom_closed = on_custom_closed

        self.sock: socket.socket | None = None
        self._stop_event = threading.Event()
        self._recv_thread: threading.Thread | None = None
        self._sim_thread: threading.Thread | None = None
        self._lock = threading.RLock()

        self._next_match_id = 50_000
        self.waiting_rooms: dict[int, MatchRoom] = {}
        self.battle_rooms: dict[int, MatchRoom] = {}
        self.addr_room: dict[tuple[str, int], MatchRoom] = {}
        self.transports: dict[tuple[str, int], PeerTransport] = {}
        self.account_active: dict[int, dict] = {}

    def start(self) -> int:
        self.cfg.preload_maps()
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.bind((self.host, self.port))
        self.sock.settimeout(0.2)
        self.port = self.sock.getsockname()[1]
        self._stop_event.clear()

        self._recv_thread = threading.Thread(target=self._recv_loop, name="freefire-battle-udp", daemon=True)
        self._sim_thread = threading.Thread(target=self._sim_loop, name="freefire-battle-sim", daemon=True)
        self._recv_thread.start()
        self._sim_thread.start()
        logging.info("Battle UDP/RUDP server listening at %s:%d", self.host, self.port)
        return self.port

    def stop(self) -> None:
        self._stop_event.set()
        if self.sock is not None:
            try:
                self.sock.close()
            except OSError:
                pass
            self.sock = None

    def create_match_for_player(
        self,
        account_id: int,
        profile: dict,
        *,
        map_id: int = 1,
        game_mode: int = 1,
        match_mode: int = 1,
        group_mode: int = 0,
        server_addr: str = "10.0.2.2:18790",
    ) -> dict:
        return self.create_match_for_group(
            [(account_id, profile)],
            group_id=account_id,
            map_id=map_id,
            game_mode=game_mode,
            match_mode=match_mode,
            group_mode=group_mode,
            server_addr=server_addr,
        )

    def create_match_for_group(
        self,
        members: list[tuple[int, dict]],
        *,
        group_id: int = 0,
        map_id: int = 1,
        game_mode: int = 1,
        match_mode: int = 1,
        group_mode: int = 0,
        server_addr: str = "10.0.2.2:18790",
    ) -> dict:
        return self.create_match_for_teams(
            [members],
            group_id=group_id,
            map_id=map_id,
            game_mode=game_mode,
            match_mode=match_mode,
            group_mode=group_mode,
            server_addr=server_addr,
        )

    def create_match_for_teams(
        self,
        teams: list[list[tuple[int, dict]]],
        *,
        group_id: int = 0,
        map_id: int = 1,
        game_mode: int = 1,
        match_mode: int = 1,
        group_mode: int = 0,
        server_addr: str = "10.0.2.2:18790",
        custom: CustomMatch | None = None,
    ) -> dict:
        with self._lock:
            self._next_match_id += 2
            waiting_id = self._next_match_id
            battle_id = self._next_match_id + 1
            flat_members = [pair for t in teams for pair in t] + (custom.spectators if custom else [])
            gid = int(group_id or flat_members[0][0])

            waiting = MatchRoom(
                server=self,
                room_id=waiting_id,
                battle_id=battle_id,
                group_id=gid,
                room_type=ROOM_WAITING,
                map_id=map_id,
                game_mode=game_mode,
                match_mode=match_mode,
                group_mode=group_mode,
                teams=teams,
                custom=custom,
            )
            self.waiting_rooms[waiting_id] = waiting
            ntf_bytes = build_matchmaking_suss_ntf(
                match_id=waiting_id,
                server_addr=server_addr,
                secret=TEA_KEY.hex(),
                prepare_token=f"{battle_id:016x}",
                map_id=map_id,
                game_mode=game_mode,
                match_mode=match_mode,
                level_visual_style=waiting.spec["visual_style"],
            )
            info = {
                "match_id": waiting_id,
                "battle_id": battle_id,
                "map_id": map_id,
                "game_mode": game_mode,
                "match_mode": match_mode,
                "group_mode": group_mode,
                "server_addr": server_addr,
                "ntf_bytes": ntf_bytes,
                "room": waiting,
            }
            for aid, _ in flat_members:
                self.account_active[int(aid)] = info
            return info

    def cancel_matchmaking(self, account_id: int) -> None:
        with self._lock:
            info = self.account_active.pop(account_id, None)
            room = info.get("room") if info else None
            if room is None or any(aid in self.account_active for aid in room.accounts() if aid != account_id):
                return
            room.ended = True
            self.release_room(room)

    def reconnect_info(self, account_id: int) -> dict | None:
        with self._lock:
            info = self.account_active.get(account_id)
            if not info:
                return None
            r = info.get("room")
            if r and r.ended:
                self.account_active.pop(account_id, None)
                return None
            return info

    def transition_waiting_to_battle(self, waiting: MatchRoom) -> None:
        bots = [p for p in waiting.players.values() if p.is_bot]
        battle = MatchRoom(
            server=self,
            room_id=waiting.battle_id,
            battle_id=waiting.battle_id,
            group_id=waiting.group_id,
            room_type=ROOM_BATTLE,
            map_id=waiting.map_id,
            game_mode=waiting.game_mode,
            match_mode=waiting.match_mode,
            group_mode=waiting.group_mode,
            bots=bots,
            teams=waiting.teams,
            custom=waiting.custom,
        )
        with self._lock:
            self.battle_rooms[battle.battle_id] = battle
            for h_aid in waiting.accounts():
                info = self.account_active.get(h_aid)
                if info:
                    info["room"] = battle
                    info["ntf_bytes"] = build_matchmaking_suss_ntf(
                        match_id=battle.battle_id,
                        server_addr=info["server_addr"],
                        secret=TEA_KEY.hex(),
                        prepare_token=f"{battle.battle_id:016x}",
                        map_id=battle.map_id,
                        game_mode=battle.game_mode,
                        match_mode=battle.match_mode,
                        level_visual_style=battle.spec["visual_style"],
                    )

        payload = encode_battle_start_res(
            key=f"{battle.battle_id:016x}",
            room_id=battle.room_id,
            battle_id=battle.battle_id,
        )
        for peer in waiting.peers.values():
            peer.send_msg(RUDP_BATTLE_START, payload)
        logging.info(
            "WAITING -> BATTLE transition waiting=%d battle=%d map=%d mode=%d bots=%d",
            waiting.room_id,
            battle.battle_id,
            battle.map_id,
            battle.game_mode,
            len(bots),
        )

    def release_room(self, room: MatchRoom) -> None:
        with self._lock:
            for rooms in (self.waiting_rooms, self.battle_rooms):
                if rooms.get(room.room_id) is room:
                    del rooms[room.room_id]
            for addr in [a for a, r in self.addr_room.items() if r is room]:
                del self.addr_room[addr]
            for aid in [a for a, info in self.account_active.items() if info.get("room") is room]:
                del self.account_active[aid]
            moved_on = room.room_type == ROOM_WAITING and room.battle_id in self.battle_rooms
        if room.custom is not None and not moved_on and self.on_custom_closed is not None:
            self.on_custom_closed(room.custom.lobby_room_id)

    def forget_account(self, room: MatchRoom, account_id: int) -> None:
        with self._lock:
            info = self.account_active.get(account_id)
            if info and info.get("room") is room:
                del self.account_active[account_id]

    def finalize_match(self, room: MatchRoom, human: Participant, *, rank: int, survival_time: int) -> None:
        player_count = len(room.players)
        coins_gain = max(20, (player_count - rank + 1) * 5 + human.kills * 25)
        exp_gain = max(30, (player_count - rank + 1) * 8 + human.kills * 40 + survival_time // 5)
        rp_delta = (30 if rank <= 3 else (10 if rank <= 15 else -5)) + human.kills * 4 if room.match_mode == 2 else 0

        stats_summary = {
            "match_id": room.battle_id,
            "rank": rank,
            "player_count": player_count,
            "kills": human.kills,
            "damage": human.damage_dealt,
            "survival_time": survival_time,
            "headshots": human.headshots,
            "headshot_kills": human.headshot_kills,
            "knockdowns": human.knockdowns,
            "moving_distance": int(human.moving_distance),
            "coins_gain": coins_gain,
            "exp_gain": exp_gain,
            "rp_delta": rp_delta,
            "map_id": room.map_id,
            "game_mode": room.game_mode,
            "match_mode": room.match_mode,
            "group_mode": room.group_mode,
            "avatar_id": int(human.profile.get("avatar_id", 101000001)),
            "banner_id": int(human.profile.get("banner_id", 901000001)),
            "head_pic": int(human.profile.get("head_pic", 902000001)),
            "clothes": list(human.profile.get("clothes", [])),
            "clan_name": str(human.profile.get("clan_name", "")),
            "nickname": human.nickname,
            "team_size": len([p for p in room.players.values() if p.team_id == human.team_id]),
            "teammates": [p.user_id for p in room.players.values() if p.team_id == human.team_id and p is not human],
            "custom": room.custom is not None,
            "tally": human.tally,
        }

        def _build_res_with_prog(prog: dict) -> bytes:
            stats_summary.update(prog)
            return build_match_stats_res(
                account_id=human.user_id,
                match_id=room.battle_id,
                rank=rank,
                player_count=player_count,
                kills=human.kills,
                damage=human.damage_dealt,
                survival_time=survival_time,
                headshots=human.headshots,
                headshot_kills=human.headshot_kills,
                knockdowns=human.knockdowns,
                moving_distance=int(human.moving_distance),
                map_id=room.map_id,
                game_mode=room.game_mode,
                match_mode=room.match_mode,
                group_mode=room.group_mode,
                avatar_id=stats_summary["avatar_id"],
                banner_id=stats_summary["banner_id"],
                head_pic=stats_summary["head_pic"],
                clothes=stats_summary["clothes"],
                income=prog.get("income", b""),
                elite_pass=tuple(int(human.profile.get(name, 0)) for name in ("has_elite_pass", "ep_badge_id", "ep_badge_cnt", "ep_gold_bonus")),
                teammates=[
                    {
                        "account_id": mate.user_id, "nickname": mate.nickname, "kills": mate.kills,
                        **{key: mate.profile[key] for key in ("avatar_id", "banner_id", "head_pic", "clan_name", "level") if key in mate.profile},
                        "rank": mate.profile.get("season_rank", 1),
                    }
                    for mate in room.players.values() if mate.team_id == human.team_id and mate is not human
                ],
                clan_name=stats_summary["clan_name"],
                nickname=human.nickname,
                level_before=int(prog.get("level_before", 10)),
                level_after=int(prog.get("level_after", 10)),
                rank_after=int(prog.get("rank_after", 1)),
                rp_before=int(prog.get("rp_before", 1000)),
                rp_after=int(prog.get("rp_after", 1000 + rp_delta)),
            )

        res_bytes = b""
        if self.on_match_result is not None:
            try:
                prog = self.on_match_result(human.user_id, stats_summary)
                if isinstance(prog, dict):
                    res_bytes = _build_res_with_prog(prog)
            except Exception:
                logging.exception("Failed persisting match stats")
        if not res_bytes:
            res_bytes = _build_res_with_prog({})

        if self.on_match_report is not None:
            self.on_match_report(human.user_id, room.battle_id, res_bytes)
        if self.on_push_tcp is not None:
            try:
                self.on_push_tcp(human.user_id, 4, 1, res_bytes)
            except Exception:
                logging.exception("Failed pushing MATCHSTATS_NTF over TCP")

        self.forget_account(room, human.user_id)

    def _route_packet(self, addr: tuple[str, int], pkt: UDPPacket) -> MatchRoom | None:
        with self._lock:
            if pkt.cmd == RUDP_JOIN_MATCH and len(pkt.data) >= 18:
                r = BinReader(pkt.data)
                account_id = r.u64()
                room_id = r.u64()
                room = self.waiting_rooms.get(room_id) or self.battle_rooms.get(room_id)
                if room is None:
                    info = self.account_active.get(account_id)
                    room = info.get("room") if info else None
                if room is not None:
                    self.addr_room[addr] = room
                return room
            return self.addr_room.get(addr)

    def _transport_for(self, addr: tuple[str, int], fresh: bool) -> PeerTransport:
        now = time.monotonic()
        with self._lock:
            peer = self.transports.get(addr)
            if peer is None or (fresh and peer.account_id and now - peer.created_at > 5.0):
                assert self.sock is not None
                peer = PeerTransport(addr, self.sock)
                self.transports[addr] = peer
            peer.last_recv_at = now
            return peer

    def _handle_transport(self, peer: PeerTransport, pkt: UDPPacket) -> bool:
        if pkt.cmd == UDP_CMD_HELLO:
            peer.send_raw(
                UDPPacket(
                    send_option=SEND_OPTION_HELLO,
                    cmd=UDP_CMD_HELLO,
                    data=encode_s2c_hello(peer.session_key, order_id=1, required_id=1),
                )
            )
            return True
        if pkt.cmd == UDP_CMD_ACK:
            if len(pkt.data) >= 6:
                peer.on_ack(*struct.unpack_from("<HI", pkt.data, 0))
            return True
        if UDPPacket.is_reliable(pkt.cmd, pkt.send_option):
            peer.send_ack(pkt.seq)
            if not peer.mark_received(pkt.seq):
                return True
        if pkt.cmd == UDP_CMD_PING:
            if len(pkt.data) >= 4:
                echo = encode_s2c_ping(struct.unpack_from("<i", pkt.data, 0)[0])
                peer.send_raw(UDPPacket(send_option=SEND_OPTION_NONE, cmd=UDP_CMD_PING, data=echo))
            return True
        return pkt.cmd == UDP_CMD_BYEBYE

    def _receive(self, addr: tuple[str, int], pkt: UDPPacket) -> None:
        peer = self._transport_for(addr, fresh=pkt.cmd == UDP_CMD_HELLO)
        if self._handle_transport(peer, pkt):
            return
        previous = self.addr_room.get(addr)
        room = self._route_packet(addr, pkt)
        if previous is not None and room is not previous:
            previous.drop_peer(peer)
        if room is not None and not room.ended:
            room.handle_packet(peer, pkt)

    def _recv_loop(self) -> None:
        assert self.sock is not None
        while not self._stop_event.is_set():
            try:
                raw, addr = self.sock.recvfrom(65535)
            except TimeoutError:
                continue
            except OSError:
                if self._stop_event.is_set():
                    break
                continue
            pkt = UDPPacket.decode(raw)
            if pkt is None:
                continue
            try:
                self._receive(addr, pkt)
            except (struct.error, IndexError, ValueError) as exc:
                logging.warning("Dropped malformed UDP packet cmd=%d: %s", pkt.cmd, exc)
            except Exception:
                logging.exception("UDP packet handling failed cmd=%d", pkt.cmd)

    def _sim_loop(self) -> None:
        last = time.monotonic()
        while not self._stop_event.is_set():
            time.sleep(max(0.0, last + SIM_STEP_S - time.monotonic()))
            now = time.monotonic()
            dt = min(0.25, max(0.01, now - last))
            last = now
            self._pump_transports(now)
            with self._lock:
                rooms = list(self.waiting_rooms.values()) + list(self.battle_rooms.values())
            for room in rooms:
                try:
                    room.step(dt, now)
                except Exception:
                    logging.exception("Battle room step error room=%d", room.room_id)

    def _pump_transports(self, now: float) -> None:
        with self._lock:
            for addr in [a for a, p in self.transports.items() if now - p.last_recv_at > TRANSPORT_TTL_S]:
                del self.transports[addr]
                self.addr_room.pop(addr, None)
            peers = list(self.transports.values())
        for peer in peers:
            peer.pump_retransmits(now)
