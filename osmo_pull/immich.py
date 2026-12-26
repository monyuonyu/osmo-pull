"""Immich への登録。同じ中身のものは Immich 側が見分けるので、二重には入らない。"""
import hashlib
import http.client
import json
import os
import re
import urllib.parse
import uuid
from datetime import datetime


def sha1(path):
    h = hashlib.sha1()
    with open(path, "rb") as f:
        while b := f.read(1 << 20):
            h.update(b)
    return h.hexdigest()


def taken_at(path):
    m = re.search(r"_(\d{14})_", os.path.basename(path))
    t = datetime.strptime(m[1], "%Y%m%d%H%M%S") if m else datetime.fromtimestamp(os.path.getmtime(path))
    return t.astimezone().isoformat()


def upload(base_url, api_key, path):
    """登録して (id, 'created' か 'duplicate') を返す。"""
    name, when, mark = os.path.basename(path), taken_at(path), uuid.uuid4().hex
    fields = {"deviceAssetId": name, "deviceId": "osmo-pull", "fileCreatedAt": when, "fileModifiedAt": when, "filename": name}
    head = "".join(f'--{mark}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n' for k, v in fields.items())
    head += f'--{mark}\r\nContent-Disposition: form-data; name="assetData"; filename="{name}"\r\nContent-Type: application/octet-stream\r\n\r\n'
    head, tail = head.encode(), f"\r\n--{mark}--\r\n".encode()
    u = urllib.parse.urlsplit(base_url.rstrip("/"))
    conn = (http.client.HTTPSConnection if u.scheme == "https" else http.client.HTTPConnection)(u.netloc, timeout=900)
    try:
        conn.putrequest("POST", u.path + "/api/assets")
        for k, v in {
            "x-api-key": api_key, "x-immich-checksum": sha1(path), "Accept": "application/json",
            "Content-Type": f"multipart/form-data; boundary={mark}",
            "Content-Length": str(len(head) + os.path.getsize(path) + len(tail)),
        }.items():
            conn.putheader(k, v)
        conn.endheaders()
        conn.send(head)
        with open(path, "rb") as f:
            while b := f.read(1 << 20):
                conn.send(b)
        conn.send(tail)
        r = conn.getresponse()
        body = r.read().decode("utf-8", "replace")
    finally:
        conn.close()
    if r.status not in (200, 201):
        raise RuntimeError(f"Immich {r.status}: {body[:200]}")
    d = json.loads(body)
    return d["id"], d["status"]
