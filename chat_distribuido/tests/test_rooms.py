
def test_create_room(client):
    response = client.post(
        "/rooms",
        json={"name": "Test Room"}
    )

    assert response.status_code == 201

    data = response.get_json()

    assert "id" in data
    assert data["name"] == "Test Room"
    assert "created_at" in data


def test_create_room_without_name(client):
    response = client.post("/rooms", json={})

    assert response.status_code == 400


def test_create_room_with_empty_name(client):
    response = client.post(
        "/rooms",
        json={"name": "   "}
    )

    assert response.status_code == 400


def test_list_rooms(client):
    client.post("/rooms", json={"name": "Room A"})
    client.post("/rooms", json={"name": "Room B"})

    response = client.get("/rooms")

    assert response.status_code == 200

    rooms = response.get_json()

    assert len(rooms) == 2
    assert {room["name"] for room in rooms} == {
        "Room A",
        "Room B"
    }


def test_delete_room(client):
    create_response = client.post(
        "/rooms",
        json={"name": "Room to Delete"}
    )

    room_id = create_response.get_json()["id"]

    response = client.delete(f"/rooms/{room_id}")

    assert response.status_code == 200
    assert response.get_json()["room_id"] == room_id

    # Verify that the room no longer appears in the list.
    rooms_response = client.get("/rooms")

    assert rooms_response.get_json() == []


def test_delete_nonexistent_room(client):
    response = client.delete("/rooms/nonexistent")

    assert response.status_code == 404
