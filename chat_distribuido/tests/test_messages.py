
def create_room(client):
    response = client.post(
        "/rooms",
        json={"name": "Messages Test Room"}
    )
    return response.get_json()["id"]


def send_message(client, room_id, username, text, key):
    return client.post(
        f"/rooms/{room_id}/messages",
        json={
            "username": username,
            "text": text
        },
        headers={
            "Idempotency-Key": key
        }
    )


def test_send_message(client):
    room_id = create_room(client)

    response = send_message(
        client,
        room_id,
        "Alice",
        "Hello!",
        "message-001"
    )

    assert response.status_code == 201

    message = response.get_json()

    assert message["username"] == "Alice"
    assert message["text"] == "Hello!"
    assert message["seq"] == 1
    assert message["deleted"] is False
    assert "id" in message
    assert "event_id" in message


def test_send_message_without_idempotency_key(client):
    room_id = create_room(client)

    response = client.post(
        f"/rooms/{room_id}/messages",
        json={
            "username": "Alice",
            "text": "Hello!"
        }
    )

    assert response.status_code == 400


def test_send_message_to_nonexistent_room(client):
    response = send_message(
        client,
        "nonexistent",
        "Alice",
        "Hello!",
        "message-002"
    )

    assert response.status_code == 404


def test_message_sequence(client):
    room_id = create_room(client)

    first = send_message(
        client, room_id, "Alice", "First", "seq-001"
    )

    second = send_message(
        client, room_id, "Bob", "Second", "seq-002"
    )

    third = send_message(
        client, room_id, "Alice", "Third", "seq-003"
    )

    assert first.get_json()["seq"] == 1
    assert second.get_json()["seq"] == 2
    assert third.get_json()["seq"] == 3


def test_get_message_history(client):
    room_id = create_room(client)

    send_message(client, room_id, "Alice", "First", "history-001")
    send_message(client, room_id, "Bob", "Second", "history-002")

    response = client.get(
        f"/rooms/{room_id}/messages"
    )

    assert response.status_code == 200

    messages = response.get_json()

    assert len(messages) == 2
    assert [message["seq"] for message in messages] == [1, 2]


def test_get_messages_after_sequence(client):
    room_id = create_room(client)

    for i in range(1, 4):
        send_message(
            client,
            room_id,
            "Alice",
            f"Message {i}",
            f"after-seq-{i}"
        )

    response = client.get(
        f"/rooms/{room_id}/messages?after_seq=1"
    )

    messages = response.get_json()

    assert response.status_code == 200
    assert [message["seq"] for message in messages] == [2, 3]


def test_get_messages_from_nonexistent_room(client):
    response = client.get(
        "/rooms/nonexistent/messages"
    )

    assert response.status_code == 404


def test_delete_message(client):
    room_id = create_room(client)

    send_response = send_message(
        client,
        room_id,
        "Alice",
        "Delete me",
        "delete-001"
    )

    message = send_response.get_json()

    response = client.delete(
        f"/rooms/{room_id}/messages/{message['id']}",
        json={"username": "Alice"}
    )

    assert response.status_code == 200

    deleted = response.get_json()

    assert deleted["deleted"] is True
    assert deleted["text"] is None
    assert deleted["seq"] == message["seq"]

    # Verify the tombstone remains in message history.
    history = client.get(
        f"/rooms/{room_id}/messages"
    ).get_json()

    assert len(history) == 1
    assert history[0]["deleted"] is True
    assert history[0]["seq"] == message["seq"]


def test_cannot_delete_another_users_message(client):
    room_id = create_room(client)

    message = send_message(
        client,
        room_id,
        "Alice",
        "Private message",
        "delete-002"
    ).get_json()

    response = client.delete(
        f"/rooms/{room_id}/messages/{message['id']}",
        json={"username": "Bob"}
    )

    assert response.status_code == 403


def test_delete_message_twice(client):
    room_id = create_room(client)

    message = send_message(
        client,
        room_id,
        "Alice",
        "Delete twice",
        "delete-003"
    ).get_json()

    url = f"/rooms/{room_id}/messages/{message['id']}"

    first = client.delete(
        url,
        json={"username": "Alice"}
    )

    second = client.delete(
        url,
        json={"username": "Alice"}
    )

    assert first.status_code == 200
    assert second.status_code == 409


def test_delete_nonexistent_message(client):
    room_id = create_room(client)

    response = client.delete(
        f"/rooms/{room_id}/messages/nonexistent",
        json={"username": "Alice"}
    )

    assert response.status_code == 404
