import json
import ssl
from datetime import datetime, timedelta, timezone
from http.client import HTTPException
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPSHandler, HTTPRedirectHandler, Request, build_opener


class BioStarError(Exception):
    retryable = True


class RequestRejected(BioStarError):
    retryable = False


class UnsupportedRequest(RequestRejected):
    pass


class SessionExpired(BioStarError):
    pass


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _response_message(body):
    result = body.get("Response") if isinstance(body, dict) else None
    message = result.get("message") if isinstance(result, dict) else None
    return " ".join(message.split())[:240] if isinstance(message, str) else ""


class BioStarClient:
    def __init__(self, address, ca_file=None, *, verify=True):
        try:
            url = urlsplit(address.strip())
            port = url.port
        except ValueError as exc:
            raise BioStarError("Pārbaudi servera adresi un portu.") from exc

        if (
            url.scheme != "https" or not url.hostname or url.username is not None
            or url.path not in ("", "/") or url.query or url.fragment
            or port == 0 or any(char.isspace() for char in address.strip())
        ):
            raise BioStarError("Ievadi BioStar servera HTTPS adresi, piemēram, https://biostar.example.")

        self.address = f"https://{url.netloc}"
        try:
            context = ssl.create_default_context()
            if not verify:
                context.check_hostname = False
                context.verify_mode = ssl.CERT_NONE
            elif ca_file:
                context.load_verify_locations(cafile=ca_file)
        except (OSError, ValueError) as exc:
            raise BioStarError("Neizdevās ielādēt PEM sertifikātu.") from exc

        self.opener = build_opener(NoRedirect(), HTTPSHandler(context=context))
        self.session = None

    def _check_session(self, message, http_code=None):
        if self.session and (http_code == 401 or "login required" in message.lower()
                             or "session expired" in message.lower()):
            raise SessionExpired("Sesija beigusies. Pieslēdzies vēlreiz.") from None

    def _request(self, path, payload=None):
        headers = {"Accept": "application/json"}
        data = None
        if payload is not None:
            data = json.dumps(payload).encode("utf-8")
            headers["Content-Type"] = "application/json"
        if self.session:
            headers["bs-session-id"] = self.session

        request = Request(self.address + path, data=data, headers=headers)
        try:
            with self.opener.open(request, timeout=8) as response:
                body = json.load(response)
                session = response.headers.get("bs-session-id")
        except HTTPError as exc:
            code = exc.code
            detail = ""
            try:
                if code != 401:
                    detail = _response_message(json.loads(exc.read(4096)))
            except (HTTPException, OSError, ValueError):
                pass
            finally:
                exc.close()
            self._check_session(detail, code)
            hints = {401: "Pārbaudi lietotājvārdu un paroli.", 403: "Pārbaudi konta tiesības.",
                     404: "Pārbaudi BioStar servera adresi un portu."}
            error = BioStarError
            if code == 400 and detail.casefold().rstrip(".") == "request is not supported":
                error = UnsupportedRequest
            elif 400 <= code < 500 and code not in (408, 429):
                error = RequestRejected
            raise error(f"HTTP {code}. {detail or hints.get(code, 'Pieprasījums neizdevās.')}") from None
        except URLError as exc:
            if isinstance(exc.reason, ssl.SSLCertVerificationError):
                raise BioStarError("HTTPS sertifikātu nevar pārbaudīt. Pārbaudi servera adresi vai izvēlies atbilstošo PEM sertifikātu.") from None
            raise BioStarError("Savienojums neizdevās. Pārbaudi servera adresi un tīklu.") from None
        except (HTTPException, OSError, ValueError) as exc:
            raise BioStarError("Serveris neatbildēja laikā vai atgrieza nederīgu JSON.") from exc

        if not isinstance(body, dict):
            raise BioStarError("Nederīga BioStar API atbilde.")
        if "Response" in body:
            result = body["Response"]
            if not isinstance(result, dict):
                raise BioStarError("Nederīga BioStar API atbilde (Response).")
            status = str(result.get("status", "")).strip().lower()
            if str(result.get("code", 0)) != "0" or status in ("fail", "failed", "error"):
                message = _response_message(body) or "Pieprasījums neizdevās."
                self._check_session(message)
                code = f" {result['code']}" if "code" in result else ""
                raise BioStarError(f"BioStar{code} · {message}")
            if "code" not in result and status != "success":
                raise BioStarError("BioStar neatgrieza pieprasījuma rezultātu.")
        return body, session

    def login(self, username, password):
        _, self.session = self._request("/api/login", {"User": {
            "login_id": username, "password": password,
        }})
        if not self.session:
            raise BioStarError("BioStar neatgrieza sesijas identifikatoru.")

    @staticmethod
    def _rows(body, key):
        collection = body.get(key)
        if isinstance(collection, dict):
            rows = collection.get("rows")
            if isinstance(rows, list) and all(isinstance(row, dict) for row in rows):
                return rows
            if rows is None and str(collection.get("total")) == "0":
                return []
        raise BioStarError(f"Nederīga API atbilde ({key}).")

    def snapshot(self):
        devices = self.list_devices()
        now = datetime.now(timezone.utc)
        events, _ = self.search_events(now - timedelta(hours=24), now)
        return devices, events

    def list_event_types(self):
        body, _ = self._request("/api/event_types?setting_all=true")
        return self._rows(body, "EventTypeCollection")

    def search_events(self, start, end, *, limit=200, offset=0, event_codes=()):
        values = []
        for value in (start, end):
            if value.tzinfo is None:
                value = value.replace(tzinfo=timezone.utc)
            values.append(value.astimezone(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z"))
        conditions = [{"column": "datetime", "operator": 3, "values": values}]
        if event_codes:
            conditions.append({"column": "event_type_id", "operator": 2, "values": [str(code) for code in event_codes]})
        events, _ = self._request("/api/events/search", {"Query": {
            "limit": limit,
            "offset": offset,
            "conditions": conditions,
            "orders": [{"column": "datetime", "descending": True}],
        }})
        rows = self._rows(events, "EventCollection")
        total = str(events["EventCollection"].get("total", ""))
        has_more = bool(rows) and (offset + len(rows) < int(total) if total.isdecimal() else len(rows) == limit)
        return rows, has_more

    def _list_collection(self, path, key):
        limit = 200
        items = []
        seen = set()
        total = None
        while True:
            body, _ = self._request(f"{path}?limit={limit}&offset={len(items)}")
            rows = self._rows(body, key)
            for row in rows:
                value = row.get("id")
                item_id = str(value) if type(value) in (str, int) else ""
                if key == "DoorCollection":
                    self._door_path(item_id)
                elif not item_id.strip():
                    raise BioStarError(f"BioStar neatgrieza derīgu ID ({key}).")
                if item_id in seen:
                    raise BioStarError(f"BioStar atkārtoti atgrieza to pašu ID ({key}).")
                seen.add(item_id)
            items.extend(rows)
            reported = str(body[key].get("total", ""))
            if reported.isdecimal():
                total = int(reported)
            if total is not None:
                if len(items) >= total:
                    return items
                if not rows:
                    raise BioStarError(f"BioStar atgrieza nepilnīgu sarakstu ({key}).")
            elif len(rows) < limit:
                return items

    def list_devices(self):
        return self._list_collection("/api/devices", "DeviceCollection")

    def list_doors(self):
        return self._list_collection("/api/doors", "DoorCollection")

    @staticmethod
    def _door_path(door_id):
        if not isinstance(door_id, str) or not door_id.isascii() or not door_id.isdecimal():
            raise BioStarError("Nederīgs durvju ID.")
        return f"/api/doors/{door_id}"

    def device(self, device_id):
        if not isinstance(device_id, str) or not device_id.isascii() or not device_id.isdecimal():
            raise BioStarError("Nederīgs ierīces ID.")
        body, _ = self._request(f"/api/devices/{device_id}")
        device = body.get("Device")
        if not isinstance(device, dict) or str(device.get("id")) != device_id:
            raise BioStarError("BioStar neatgrieza izvēlētās ierīces konfigurāciju.")
        return device

    def door(self, door_id):
        body, _ = self._request(self._door_path(door_id))
        door = body.get("Door")
        if not isinstance(door, dict):
            raise BioStarError("Nederīga BioStar API atbilde (Door).")
        return door

    def door_command(self, door_id, command):
        path = self._door_path(door_id)
        if command == "unlock":
            body, _ = self._request("/api/doors/open", {"DoorCollection": {"rows": [{"id": door_id}]}})
        elif command == "clear_alarm":
            try:
                body, _ = self._request(f"{path}/clear_alarm", {})
            except UnsupportedRequest:
                # Only after an explicit rejection, never after a timeout.
                # Use one canonical ID and require the matching per-door result.
                if len(door_id) > 10 or door_id.startswith("0") or int(door_id) >= 0xffffffff:
                    raise RequestRejected("Nederīgs durvju ID atkārtotajam pieprasījumam.") from None
                try:
                    body, _ = self._request("/api/doors/clear_alarm", {
                        "DoorCollection": {"rows": [{"id": int(door_id)}]},
                    })
                except SessionExpired:
                    raise
                except BioStarError as exc:
                    raise RequestRejected(f"BioStar neatbalsta sākotnējo komandu. "
                                          f"Rezerves pieprasījums neizdevās. {exc}") from exc
                if "DoorResponse" not in body:
                    raise RequestRejected(f"BioStar neatgrieza rezultātu durvīm ID {door_id}.")
        elif command == "lock":
            body, _ = self._request(f"{path}/{command}", {})
        else:
            raise BioStarError("Neatbalstīta durvju komanda.")
        # A collection command can carry a separate result for the addressed door.
        if "DoorResponse" in body:
            try:
                rows = self._rows(body, "DoorResponse")
            except BioStarError as exc:
                raise RequestRejected(str(exc)) from exc
            matches = [row for row in rows if str(row.get("id")) == door_id]
            if len(matches) != 1 or len(rows) != 1:
                raise RequestRejected(f"BioStar neapstiprināja komandu durvīm ID {door_id}.")
            code = str(matches[0].get("code", "—"))
            if code != "0":
                raise RequestRejected(f"BioStar neapstiprināja komandu durvīm ID {door_id}. Kods {code}.")
        elif "Response" not in body:
            raise BioStarError("BioStar neapstiprināja durvju komandu.")
