
def create_room(client):
    response = client.post(
        "/rooms",
        json={"name": "Idempotency Test Room"}
    )
    return response.get_json()["id"]


def send_message(client, room_id, text, key):
    return client.post(
        f"/rooms/{room_id}/messages",
        json={
            "username": "Alice",
            "text": text
        },
        headers={
            "Idempotency-Key": key
        }
    )


def test_same_key_same_payload_returns_original_message(client):
    room_id = create_room(client)

    first = send_message(
        client, room_id, "Hello!", "same-key-001"
    )

    second = send_message(
        client, room_id, "Hello!", "same-key-001"
    )

    assert first.status_code == 201
    assert second.status_code == 200

    assert first.get_json() == second.get_json()


def test_same_key_different_payload_returns_422(client):
    room_id = create_room(client)

    first = send_message(
        client, room_id, "Original message", "conflict-001"
    )

    second = send_message(
        client, room_id, "Different message", "conflict-001"
    )

    assert first.status_code == 201
    assert second.status_code == 422


def test_repeated_request_does_not_create_duplicates(client):
    room_id = create_room(client)

    for _ in range(5):
        response = send_message(
            client, room_id, "Repeated message", "duplicate-001"
        )

    assert response.status_code == 200

    history = client.get(
        f"/rooms/{room_id}/messages"
    ).get_json()

    assert len(history) == 1
    assert history[0]["seq"] == 1


def test_replayed_request_does_not_increment_sequence(client):
    room_id = create_room(client)

    first = send_message(
        client, room_id, "First", "sequence-001"
    )

    replay = send_message(
        client, room_id, "First", "sequence-001"
    )

    second = send_message(
        client, room_id, "Second", "sequence-002"
    )

    assert first.get_json()["seq"] == 1
    assert replay.get_json()["seq"] == 1
    assert second.get_json()["seq"] == 2


def test_different_keys_create_different_messages(client):
    room_id = create_room(client)

    first = send_message(
        client, room_id, "Hello!", "different-key-001"
    )

    second = send_message(
        client, room_id, "Hello!", "different-key-002"
    )

    assert first.status_code == 201
    assert second.status_code == 201

    assert first.get_json()["id"] != second.get_json()["id"]

    history = client.get(
        f"/rooms/{room_id}/messages"
    ).get_json()

    assert len(history) == 2
