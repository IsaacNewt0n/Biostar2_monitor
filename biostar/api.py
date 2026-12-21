import json
import ssl
from datetime import datetime, timedelta, timezone
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPSHandler, HTTPRedirectHandler, Request, build_opener


class BioStarError(Exception):
    pass


class SessionExpired(BioStarError):
    pass


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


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
                if code == 400:
                    body = json.loads(exc.read(4096))
                    result = body.get("Response") if isinstance(body, dict) else None
                    message = result.get("message") if isinstance(result, dict) else None
                    if isinstance(message, str):
                        detail = " ".join(message.split())[:240]
            except (OSError, ValueError):
                pass
            finally:
                exc.close()
            if code == 401 and self.session:
                raise SessionExpired("Sesija beigusies. Pieslēdzies vēlreiz.") from None
            hints = {401: "Pārbaudi lietotājvārdu un paroli.", 403: "Pārbaudi konta tiesības.",
                     404: "Pārbaudi BioStar servera adresi un portu."}
            raise BioStarError(f"HTTP {code}. {detail or hints.get(code, 'Pieprasījums neizdevās.')}") from None
        except URLError as exc:
            if isinstance(exc.reason, ssl.SSLCertVerificationError):
                raise BioStarError("HTTPS sertifikātu nevar pārbaudīt. Pārbaudi servera adresi vai izvēlies atbilstošo PEM sertifikātu.") from None
            raise BioStarError("Savienojums neizdevās. Pārbaudi servera adresi un tīklu.") from None
        except (OSError, ValueError) as exc:
            raise BioStarError("Serveris neatbildēja laikā vai atgrieza nederīgu JSON.") from exc

        if not isinstance(body, dict):
            raise BioStarError("Nederīga BioStar API atbilde.")
        result = body.get("Response")
        if isinstance(result, dict) and str(result.get("code", 0)) != "0":
            message = str(result.get("message") or "Pieprasījums neizdevās.")
            if self.session and ("login required" in message.lower() or "session expired" in message.lower()):
                raise SessionExpired("Sesija beigusies. Pieslēdzies vēlreiz.")
            raise BioStarError(f"BioStar {result.get('code')} · {message[:240]}")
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
        now = datetime.now(timezone.utc)
        devices, _ = self._request("/api/devices")
        events, _ = self.search_events(now - timedelta(hours=24), now)
        return self._rows(devices, "DeviceCollection"), events

    def search_events(self, start, end, *, limit=200, offset=0, event_codes=()):
        values = [value.isoformat(timespec="milliseconds").replace("+00:00", "Z")
                  for value in (start, end)]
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

    def list_doors(self):
        doors = []
        seen = set()
        while True:
            body, _ = self._request(f"/api/doors?limit=200&offset={len(doors)}")
            rows = self._rows(body, "DoorCollection")
            page_ids = {str(row["id"]) for row in rows if "id" in row}
            if seen & page_ids:
                raise BioStarError("BioStar atkārtoti atgrieza tās pašas durvis.")
            seen.update(page_ids)
            doors.extend(rows)
            total = str(body["DoorCollection"].get("total", ""))
            if not rows or (total.isdecimal() and len(doors) >= int(total)):
                return doors
            if not total.isdecimal() and len(rows) < 200:
                return doors

    @staticmethod
    def _door_path(door_id):
        if not isinstance(door_id, str) or not door_id.isascii() or not door_id.isdecimal():
            raise BioStarError("Nederīgs durvju ID.")
        return f"/api/doors/{door_id}"

    def door(self, door_id):
        body, _ = self._request(self._door_path(door_id))
        door = body.get("Door")
        if not isinstance(door, dict):
            raise BioStarError("Nederīga BioStar API atbilde (Door).")
        return door

    def door_command(self, door_id, command):
        path = self._door_path(door_id)
        if command == "unlock":
            self._request("/api/doors/open", {"DoorCollection": {"rows": [{"id": door_id}]}})
            return
        if command not in ("lock", "clear_alarm"):
            raise BioStarError("Neatbalstīta durvju komanda.")
        self._request(f"{path}/{command}", {})
