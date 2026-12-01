
import time

from app.redis_client import get_redis


HEARTBEAT_TIMEOUT = 30


HEARTBEAT_SCRIPT = """
local presence_key = KEYS[1]
local channel = KEYS[2]
local event_sequence_key = KEYS[3]
local event_history_key = KEYS[4]

local username = ARGV[1]
local now = tonumber(ARGV[2])
local timeout = tonumber(ARGV[3])

local previous = redis.call('ZSCORE', presence_key, username)

redis.call('ZADD', presence_key, now, username)

-- Publish an online event only when the user is new
-- or their previous heartbeat had expired.
if not previous or tonumber(previous) <= now - timeout then
    local event_id = redis.call('INCR', event_sequence_key)

    local event = cjson.encode({
        type = 'online',
        event_id = event_id,
        username = username,
        timestamp = now
    })

    redis.call('ZADD', event_history_key, event_id, event)
    redis.call('PUBLISH', channel, event)
end

return 1
"""


CLEANUP_PRESENCE_SCRIPT = """
local presence_key = KEYS[1]
local channel = KEYS[2]
local event_sequence_key = KEYS[3]
local event_history_key = KEYS[4]

local expiration_time = tonumber(ARGV[1])
local now = tonumber(ARGV[2])

local expired_users = redis.call(
    'ZRANGEBYSCORE',
    presence_key,
    '-inf',
    expiration_time
)

local removed = {}

for _, username in ipairs(expired_users) do
    local result = redis.call('ZREM', presence_key, username)

    if result == 1 then
        local event_id = redis.call('INCR', event_sequence_key)

        local event = cjson.encode({
            type = 'offline',
            event_id = event_id,
            username = username,
            timestamp = now
        })

        redis.call('ZADD', event_history_key, event_id, event)
        redis.call('PUBLISH', channel, event)

        table.insert(removed, username)
    end
end

return removed
"""


def send_heartbeat(room_id, username):
    r = get_redis()
    now = time.time()

    r.eval(
        HEARTBEAT_SCRIPT,
        4,
        f"room:{room_id}:presence",
        f"room:{room_id}:events",
        f"room:{room_id}:event_sequence",
        f"room:{room_id}:event_history",
        username,
        now,
        HEARTBEAT_TIMEOUT
    )

    return {
        "username": username,
        "last_seen": now,
        "online": True
    }


def cleanup_expired_users(room_id):
    r = get_redis()
    now = time.time()
    expiration_time = now - HEARTBEAT_TIMEOUT

    return r.eval(
        CLEANUP_PRESENCE_SCRIPT,
        4,
        f"room:{room_id}:presence",
        f"room:{room_id}:events",
        f"room:{room_id}:event_sequence",
        f"room:{room_id}:event_history",
        expiration_time,
        now
    )


def get_online_users(room_id):
    r = get_redis()

    cleanup_expired_users(room_id)

    now = time.time()
    expiration_time = now - HEARTBEAT_TIMEOUT

    online_users = r.zrangebyscore(
        f"room:{room_id}:presence",
        f"({expiration_time}",
        "+inf",
        withscores=True
    )

    return [
        {
            "username": username,
            "last_seen": last_seen
        }
        for username, last_seen in online_users
    ]
