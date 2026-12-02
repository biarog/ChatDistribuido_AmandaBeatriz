
#!/usr/bin/env bash
set -Eeuo pipefail

INSTANCE_1="${CHAT_INSTANCE_1_URL:-http://localhost:5001}"
INSTANCE_2="${CHAT_INSTANCE_2_URL:-http://localhost:5002}"

USERNAME="DemoUser"
MESSAGE="Hello from the distributed chat demo!"

TMP_DIR=$(mktemp -d)
SSE1_PID=""
SSE2_PID=""
ROOM_ID=""

cleanup() {
    echo
    echo "Cleaning up demo..."

    [[ -n "$SSE1_PID" ]] && kill "$SSE1_PID" 2>/dev/null || true
    [[ -n "$SSE2_PID" ]] && kill "$SSE2_PID" 2>/dev/null || true

    if [[ -n "$ROOM_ID" ]]; then
        curl -s -X DELETE "$INSTANCE_1/rooms/$ROOM_ID" >/dev/null || true
    fi

    rm -rf "$TMP_DIR"
}

trap cleanup EXIT

wait_for_event() {
    local file="$1"
    local event="$2"
    local description="$3"
    local timeout="${4:-15}"

    echo "Waiting for $description..."

    for ((i = 0; i < timeout; i++)); do
        if grep -q "^event: $event$" "$file" 2>/dev/null; then
            echo "Received $description."
            return 0
        fi

        sleep 1
    done

    echo "ERROR: Timed out waiting for $description."
    echo "SSE output:"
    cat "$file"
    return 1
}

echo "======================================"
echo "      DISTRIBUTED CHAT DEMO"
echo "======================================"

# 1. Create a room.
echo
echo "[1/6] Creating room..."

ROOM_RESPONSE=$(curl -fsS \
    -X POST "$INSTANCE_1/rooms" \
    -H "Content-Type: application/json" \
    -d '{"name":"Distributed Demo Room"}')

ROOM_ID=$(echo "$ROOM_RESPONSE" | jq -r '.id')

if [[ -z "$ROOM_ID" || "$ROOM_ID" == "null" ]]; then
    echo "ERROR: Could not create room."
    exit 1
fi

echo "Room created: $ROOM_ID"

# 2. Open SSE connections on both instances.
echo
echo "[2/6] Opening SSE connections..."

SSE1_FILE="$TMP_DIR/instance1.sse"
SSE2_FILE="$TMP_DIR/instance2.sse"

touch "$SSE1_FILE" "$SSE2_FILE"

curl -fsSN "$INSTANCE_1/rooms/$ROOM_ID/events" > "$SSE1_FILE" &
SSE1_PID=$!

curl -fsSN "$INSTANCE_2/rooms/$ROOM_ID/events" > "$SSE2_FILE" &
SSE2_PID=$!

# The streams send keep-alive comments, which confirm connection readiness.
for file in "$SSE1_FILE" "$SSE2_FILE"; do
    for ((i = 0; i < 10; i++)); do
        grep -q '^: keep-alive' "$file" 2>/dev/null && break
        sleep 1
    done

    if ! grep -q '^: keep-alive' "$file" 2>/dev/null; then
        echo "ERROR: SSE connection did not become ready."
        exit 1
    fi
done

echo "Both SSE connections are active."

# 3. Send a message through instance 1.
echo
echo "[3/6] Sending message through instance 1..."

MESSAGE_RESPONSE=$(curl -fsS \
    -X POST "$INSTANCE_1/rooms/$ROOM_ID/messages" \
    -H "Content-Type: application/json" \
    -H "Idempotency-Key: demo-$(date +%s)-$$" \
    -d "{\"username\":\"$USERNAME\",\"text\":\"$MESSAGE\"}")

MESSAGE_ID=$(echo "$MESSAGE_RESPONSE" | jq -r '.id')

if [[ -z "$MESSAGE_ID" || "$MESSAGE_ID" == "null" ]]; then
    echo "ERROR: Could not send message."
    exit 1
fi

wait_for_event "$SSE1_FILE" "message" "message on instance 1"
wait_for_event "$SSE2_FILE" "message" "message on instance 2"

grep -q "$MESSAGE" "$SSE1_FILE"
grep -q "$MESSAGE" "$SSE2_FILE"

echo "Message successfully delivered to both instances."

# 4. Delete the message.
echo
echo "[4/6] Deleting message..."

curl -fsS \
    -X DELETE "$INSTANCE_1/rooms/$ROOM_ID/messages/$MESSAGE_ID" \
    -H "Content-Type: application/json" \
    -d "{\"username\":\"$USERNAME\"}" >/dev/null

wait_for_event "$SSE1_FILE" "delete" "deletion on instance 1"
wait_for_event "$SSE2_FILE" "delete" "deletion on instance 2"

echo "Deletion successfully broadcast to both instances."

# 5. Send a heartbeat.
echo
echo "[5/6] Sending heartbeat..."

curl -fsS \
    -X POST "$INSTANCE_1/rooms/$ROOM_ID/heartbeat" \
    -H "Content-Type: application/json" \
    -d "{\"username\":\"$USERNAME\"}" >/dev/null

wait_for_event "$SSE1_FILE" "online" "online event on instance 1"
wait_for_event "$SSE2_FILE" "online" "online event on instance 2"

echo "User is online."

# 6. Wait for expiration and trigger cleanup.
echo
echo "[6/6] Waiting for user to become offline..."

sleep 31

# get_online_users() triggers cleanup of expired users.
curl -fsS "$INSTANCE_1/rooms/$ROOM_ID/presence" >/dev/null

wait_for_event "$SSE1_FILE" "offline" "offline event on instance 1"
wait_for_event "$SSE2_FILE" "offline" "offline event on instance 2"

echo
echo "======================================"
echo "       DEMO COMPLETED SUCCESSFULLY"
echo "======================================"
