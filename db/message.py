from datetime import datetime, timezone
from bson.binary import Binary
from db.mongo_connection import get_mongo_db

def send_message(
    sender_id,
    sender_type,
    receiver_id,
    receiver_type,
    text=None,
    image=None,
    image_name=None,
    image_type=None
):
    db = get_mongo_db()

    message = {
        "sender_id": sender_id,
        "sender_type": sender_type,
        "receiver_id": receiver_id,
        "receiver_type": receiver_type,
        "text": text,
        "timestamp": datetime.now(timezone.utc)
    }

    if image is not None:
        message["image"] = Binary(image)
        message["image_name"] = image_name
        message["image_type"] = image_type

    result = db.messages.insert_one(message)

    return result.inserted_id


def get_conversation(user1_id, user1_type, user2_id, user2_type):
    db = get_mongo_db()

    messages = db.messages.find({
        "$or": [
            {
                "sender_id": user1_id,
                "sender_type": user1_type,
                "receiver_id": user2_id,
                "receiver_type": user2_type
            },
            {
                "sender_id": user2_id,
                "sender_type": user2_type,
                "receiver_id": user1_id,
                "receiver_type": user1_type
            }
        ]
    }).sort("timestamp", 1)

    return list(messages)