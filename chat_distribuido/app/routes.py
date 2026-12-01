from flask import Blueprint, request, jsonify, Response, stream_with_context

from app.events import stream_room_events

from app.rooms import (
    room_exists,
    create_room,
    list_rooms,
    delete_room
)

from app.messages import (
    send_message,
    get_messages,
    delete_message
)


main = Blueprint("main", __name__)


@main.route("/rooms", methods=["POST"])
def create_room_endpoint():

    data = request.get_json(silent=True)

    if not data or not isinstance(data.get("name"), str):
        return jsonify({
            "error": "Room name is required"
        }), 400

    name = data["name"].strip()

    if not name:
        return jsonify({
            "error": "Room name cannot be empty"
        }), 400

    room = create_room(name)

    if room is None:
        return jsonify({
            "error": "Could not generate a unique room ID"
        }), 500

    return jsonify(room), 201


@main.route("/rooms", methods=["GET"])
def list_rooms_endpoint():

    rooms = list_rooms()

    return jsonify(rooms), 200

@main.route(
    "/rooms/<room_id>/messages",
    methods=["POST"]
)
def send_message_endpoint(room_id):

    data = request.get_json(silent=True)

    if not data:
        return jsonify({"error": "Invalid JSON"}), 400

    username = data.get("username")
    text = data.get("text")

    if not isinstance(username, str) or not username.strip():
        return jsonify({"error": "Username is required"}), 400

    if not isinstance(text, str) or not text.strip():
        return jsonify({"error": "Message text is required"}), 400

    message = send_message(
        room_id,
        username.strip(),
        text.strip()
    )

    if message is None:
        return jsonify({"error": "Room not found"}), 404

    return jsonify(message), 201

@main.route(
    "/rooms/<room_id>/messages",
    methods=["GET"]
)
def get_messages_endpoint(room_id):

    after_seq = request.args.get("after_seq", default=0, type=int)

    if after_seq is None or after_seq < 0:
        return jsonify({"error": "Invalid after_seq"}), 400

    messages = get_messages(room_id, after_seq)

    if messages is None:
        return jsonify({"error": "Room not found"}), 404

    return jsonify(messages), 200

@main.route(
    "/rooms/<room_id>/messages/<message_id>",
    methods=["DELETE"]
)
def delete_message_endpoint(room_id, message_id):

    data = request.get_json(silent=True) or {}

    username = data.get("username")

    if not isinstance(username, str) or not username.strip():
        return jsonify({"error": "Username is required"}), 400

    result = delete_message(
        room_id,
        message_id,
        username.strip()
    )

    if result == "room_not_found":
        return jsonify({"error": "Room not found"}), 404

    if result == "message_not_found":
        return jsonify({"error": "Message not found"}), 404

    if result == "forbidden":
        return jsonify({
            "error": "You cannot delete another user's message"
        }), 403

    if result == "already_deleted":
        return jsonify({
            "error": "Message already deleted"
        }), 409

    return jsonify(result), 200

@main.route("/rooms/<room_id>", methods=["DELETE"])
def delete_room_endpoint(room_id):

    deleted = delete_room(room_id)

    if not deleted:
        return jsonify({
            "error": "Room not found"
        }), 404

    return jsonify({
        "message": "Room deleted successfully",
        "room_id": room_id
    }), 200

@main.route("/rooms/<room_id>/events", methods=["GET"])
def room_events_endpoint(room_id):

    if not room_exists(room_id):
        return jsonify({"error": "Room not found"}), 404

    # Last-Event-ID is automatically sent by browsers when
    # reconnecting to an EventSource connection.
    last_event_id = request.headers.get("Last-Event-ID")

    if last_event_id is not None:
        try:
            after_event_id = int(last_event_id)
        except ValueError:
            return jsonify({"error": "Invalid Last-Event-ID"}), 400
    else:
        # after_seq is accepted temporarily for backwards compatibility.
        raw_cursor = request.args.get(
            "after_event_id",
            request.args.get("after_seq", "0")
        )

        try:
            after_event_id = int(raw_cursor)
        except ValueError:
            return jsonify({"error": "Invalid event ID"}), 400

    if after_event_id < 0:
        return jsonify({"error": "Invalid event ID"}), 400

    return Response(
        stream_with_context(
            stream_room_events(room_id, after_event_id)
        ),
        content_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no"
        }
    )