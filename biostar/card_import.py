import json


def event_key(event, *, imported=False):
    device_id = event.get("device_id")
    if isinstance(device_id, dict):
        device_id = device_id.get("id")
    event_id = event.get("event_id" if imported else "id")
    if any(type(value) not in (str, int) or not str(value).strip()
           for value in (device_id, event_id)):
        return None
    return str(device_id).strip(), str(event_id).strip()


def load_card_ids(path):
    with open(path, "rb") as source:
        contents = source.read(1_048_577)
    if len(contents) > 1_048_576:
        raise ValueError("JSON fails pārsniedz 1 MiB.")
    try:
        rows = json.loads(contents)
    except ValueError:
        raise ValueError("Failā nav derīga JSON.") from None
    if not isinstance(rows, list):
        raise ValueError("JSON failā jābūt nolasījumu sarakstam.")

    cards = {}
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("Katram nolasījumam jābūt JSON objektam.")
        key = event_key(row, imported=True)
        card_id = row.get("card_id")
        if key is None or not isinstance(card_id, str) or not card_id.strip():
            raise ValueError("Katram nolasījumam vajag device_id, event_id un kartes ID tekstā.")
        card_id = card_id.strip()
        if key in cards and cards[key] != card_id:
            raise ValueError("Vienam notikumam failā norādīti atšķirīgi kartes ID.")
        cards[key] = card_id
    return cards
