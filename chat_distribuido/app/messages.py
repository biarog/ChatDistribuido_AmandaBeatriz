import uuid
import time
import json
import hashlib

from app.redis_client import get_redis
from app.rooms import room_exists
from flask import current_app


# Lua script guarantees atomic message creation and deletion, including sequence generation,
# event creation, and history trimming.
CREATE_MESSAGE_SCRIPT = """
-- Check whether this idempotency key has already been used.
local existing = redis.call('GET', KEYS[7])

if existing then
    local record = cjson.decode(existing)

    -- Same key, different request body.
    if record.request ~= ARGV[6] then
        return {'conflict'}
    end

    -- Same key, same request body: return the original message.
    return {'replayed', record.message}
end

-- Generate the message sequence.
local seq = redis.call('INCR', KEYS[1])

-- Generate a separate event ID.
local event_id = redis.call('INCR', KEYS[5])

local message_id = ARGV[1]
local username = ARGV[2]
local text = ARGV[3]
local timestamp = ARGV[4]
local max_messages = tonumber(ARGV[5])
local idempotency_ttl = tonumber(ARGV[7])

local message_key = KEYS[2] .. message_id

-- Save the message.
redis.call(
    'HSET',
    message_key,
    'id', message_id,
    'username', username,
    'text', text,
    'seq', seq,
    'event_id', event_id,
    'timestamp', timestamp,
    'deleted', '0'
)

redis.call('ZADD', KEYS[3], seq, message_id)

-- Remove old messages if the history exceeds its limit.
local count = redis.call('ZCARD', KEYS[3])

if count > max_messages then
    local excess = count - max_messages

    local old_messages = redis.call(
        'ZRANGE',
        KEYS[3],
        0,
        excess - 1
    )

    for _, old_id in ipairs(old_messages) do
        redis.call('DEL', KEYS[2] .. old_id)
    end

    redis.call(
        'ZREMRANGEBYRANK',
        KEYS[3],
        0,
        excess - 1
    )
end

-- Create the persistent event.
local event = cjson.encode({
    type = 'message',
    event_id = event_id,
    id = message_id,
    username = username,
    text = text,
    seq = seq,
    timestamp = timestamp,
    deleted = false
})

-- Save the event and publish it to all connected instances.
redis.call('ZADD', KEYS[6], event_id, event)
redis.call('PUBLISH', KEYS[4], event)

-- Construct the original API message response.
local message = {
    id = message_id,
    username = username,
    text = text,
    seq = seq,
    event_id = event_id,
    timestamp = timestamp,
    deleted = false
}

local message_json = cjson.encode(message)

-- Save the idempotency record with an expiration time.
local record = cjson.encode({
    request = ARGV[6],
    message = message_json
})

redis.call(
    'SET',
    KEYS[7],
    record,
    'EX',
    idempotency_ttl
)

return {'created', message_json}
"""

DELETE_MESSAGE_SCRIPT = """
local message_key = KEYS[1]
local channel = KEYS[2]
local event_sequence_key = KEYS[3]
local event_history_key = KEYS[4]

local message_id = ARGV[1]
local username = ARGV[2]

local message = redis.call('HGETALL', message_key)

if #message == 0 then
    return {'message_not_found'}
end

local stored_username = redis.call('HGET', message_key, 'username')

if stored_username ~= username then
    return {'forbidden'}
end

local deleted = redis.call('HGET', message_key, 'deleted')

if deleted == '1' then
    return {'already_deleted'}
end

local sequence = redis.call('HGET', message_key, 'seq')
local timestamp = redis.call('HGET', message_key, 'timestamp')

-- Mark the message as deleted.
redis.call(
    'HSET',
    message_key,
    'text', '',
    'deleted', '1'
)

-- Generate a NEW event ID, independent of the message sequence.
local event_id = redis.call('INCR', event_sequence_key)

-- Create the deletion event.
local event = cjson.encode({
    type = 'delete',
    event_id = event_id,
    id = message_id,
    username = stored_username,
    seq = tonumber(sequence),
    timestamp = timestamp,
    deleted = true
})

-- Persist and publish the event.
redis.call('ZADD', event_history_key, event_id, event)
redis.call('PUBLISH', channel, event)

return {
    'success',
    sequence,
    timestamp,
    stored_username,
    event_id
}
"""


def send_message(
    room_id,
    username,
    text,
    idempotency_key=None,
    return_replay_status=False
):
    if not room_exists(room_id):
        return None

    r = get_redis()

    # If no key is supplied, generate a unique one.
    # This preserves compatibility with existing direct calls.
    if idempotency_key is None:
        idempotency_key = uuid.uuid4().hex

    # Hash the key so arbitrary client-provided strings
    # are not used directly in Redis key names.
    key_hash = hashlib.sha256(
        idempotency_key.encode("utf-8")
    ).hexdigest()

    idempotency_redis_key = (
        f"room:{room_id}:idempotency:{key_hash}"
    )

    # Represent the request body consistently.
    request_fingerprint = json.dumps(
        {
            "username": username,
            "text": text
        },
        sort_keys=True,
        separators=(",", ":")
    )

    message_id = uuid.uuid4().hex[:12]
    timestamp = str(time.time())

    result = r.eval(
        CREATE_MESSAGE_SCRIPT,
        7,
        f"room:{room_id}:sequence",
        f"room:{room_id}:message:",
        f"room:{room_id}:messages",
        f"room:{room_id}:events",
        f"room:{room_id}:event_sequence",
        f"room:{room_id}:event_history",
        idempotency_redis_key,
        message_id,
        username,
        text,
        timestamp,
        current_app.config["MAX_MESSAGES"],
        request_fingerprint,
        current_app.config["IDEMPOTENCY_TTL"]
    )

    status = result[0]

    if status == "conflict":
        return (None, False) if return_replay_status else None

    message = json.loads(result[1])

    was_replayed = status == "replayed"

    if return_replay_status:
        return message, was_replayed

    return message


def get_messages(room_id, after_seq=0):

    if not room_exists(room_id):
        return None

    r = get_redis()

    message_ids = r.zrangebyscore(
        f"room:{room_id}:messages",
        f"({after_seq}",
        "+inf"
    )

    messages = []

    for message_id in message_ids:

        message = r.hgetall(
            f"room:{room_id}:message:{message_id}"
        )

        if message:

            messages.append({
                "id": message["id"],
                "username": message["username"],
                "text": (
                    None if message["deleted"] == "1"
                    else message["text"]
                ),
                "seq": int(message["seq"]),
                "event_id": int(message["event_id"]),
                "timestamp": message["timestamp"],
                "deleted": message["deleted"] == "1"
            })

    return messages



def delete_message(room_id, message_id, username):
    if not room_exists(room_id):
        return "room_not_found"

    r = get_redis()

    result = r.eval(
        DELETE_MESSAGE_SCRIPT,
        4,
        f"room:{room_id}:message:{message_id}",
        f"room:{room_id}:events",
        f"room:{room_id}:event_sequence",
        f"room:{room_id}:event_history",
        message_id,
        username
    )

    status = result[0]

    if status != "success":
        return status

    return {
        "id": message_id,
        "username": result[3],
        "text": None,
        "deleted": True,
        "seq": int(result[1]),
        "timestamp": result[2],
        "event_id": int(result[4])
    }
