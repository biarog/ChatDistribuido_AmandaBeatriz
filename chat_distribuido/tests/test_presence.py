
import time


def create_room(client):
    response = client.post("/rooms", json={"name": "Presence Test Room"})
    assert response.status_code == 201
    return response.get_json()["id"]


def test_heartbeat_registers_user_as_online(client):
    room_id = create_room(client)

    response = client.post(
        f"/rooms/{room_id}/heartbeat",
        json={"username": "Alice"}
    )

    assert response.status_code == 200

    data = response.get_json()
    assert data["username"] == "Alice"
    assert data["online"] is True
    assert "last_seen" in data


def test_multiple_users_can_be_online(client):
    room_id = create_room(client)

    for username in ["Alice", "Bob", "Charlie"]:
        response = client.post(
            f"/rooms/{room_id}/heartbeat",
            json={"username": username}
        )
        assert response.status_code == 200

    response = client.get(f"/rooms/{room_id}/presence")

    assert response.status_code == 200

    usernames = {
        user["username"]
        for user in response.get_json()["online_users"]
    }

    assert usernames == {"Alice", "Bob", "Charlie"}


def test_repeated_heartbeat_updates_last_seen(client):
    room_id = create_room(client)

    first = client.post(
        f"/rooms/{room_id}/heartbeat",
        json={"username": "Alice"}
    ).get_json()

    time.sleep(0.01)

    second = client.post(
        f"/rooms/{room_id}/heartbeat",
        json={"username": "Alice"}
    ).get_json()

    assert second["last_seen"] > first["last_seen"]


def test_expired_user_becomes_offline(client, app):
    room_id = create_room(client)

    client.post(
        f"/rooms/{room_id}/heartbeat",
        json={"username": "Alice"}
    )

    redis_client = app.extensions["redis"]

    # Simulate a heartbeat older than the 30-second timeout.
    redis_client.zadd(
        f"room:{room_id}:presence",
        {"Alice": time.time() - 60}
    )

    response = client.get(f"/rooms/{room_id}/presence")

    assert response.status_code == 200
    assert response.get_json()["online_users"] == []


def test_expired_user_generates_only_one_offline_event(client, app):
    room_id = create_room(client)

    client.post(
        f"/rooms/{room_id}/heartbeat",
        json={"username": "Alice"}
    )

    redis_client = app.extensions["redis"]

    redis_client.zadd(
        f"room:{room_id}:presence",
        {"Alice": time.time() - 60}
    )

    # First cleanup removes Alice and generates an offline event.
    from app.presence import cleanup_expired_users

    with app.app_context():
        first_cleanup = cleanup_expired_users(room_id)

        # Second cleanup must not generate another event.
        second_cleanup = cleanup_expired_users(room_id)

    assert first_cleanup == ["Alice"]
    assert second_cleanup == []

    events = redis_client.zrange(
        f"room:{room_id}:event_history",
        0,
        -1
    )

    offline_events = [
        event for event in events
        if '"type":"offline"' in event
    ]

    assert len(offline_events) == 1
