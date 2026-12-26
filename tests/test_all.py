"""偽のカメラ（UDP の会話と HTTP）を立てて、つなぐ所から取り出しまでを通しで試す。本物のカメラは要らない。"""
import contextlib
import http.server
import io
import json
import os
import socket
import struct
import tempfile
import threading
import unittest
import urllib.parse
from unittest import mock

from osmo_pull import cli, duml, immich, people
from osmo_pull.session import Session

Session.pace = 0.1


def record(path, handle, sec, ext, last):
    base = path.split("/")[-1].encode()
    field = lambda sub, s: bytes([0x1A, len(s) + 6, 0, 0, 0, sub]) + s
    head = struct.pack("<I", 0) + struct.pack("<IH", handle, sec) + b"\0\0" + b"\x03\xff\x19\x06" + b"\0" * 20
    name = b"\x0d" + bytes([len(base) + 1 + len(ext)]) + base + b"." + ext
    return b"\0" * 8 + head + field(1, path.encode()) + (b"\x0c\x01" if last else b"") + name + b"\0" * 6


class FakeCamera:
    """drop_after: 1回の HTTP でこのバイト数を送ったら切る。"""

    def __init__(self, files, page=2, drop_after=None):
        self.files, self.page, self.drop_after = files, page, drop_after
        self.commands, self.methods, self.playback = [], set(), False
        self.udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.udp.bind(("127.0.0.1", 0))
        self.tcp = socket.create_server(("127.0.0.1", 0))
        cam = self

        class H(http.server.BaseHTTPRequestHandler):
            def reply(self, body):
                cam.methods.add(self.command)
                q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(self.path).query))
                data = cam.files[q["path"]]
                at = int((self.headers.get("Range") or "bytes=0-").split("=")[1].split("-")[0])
                self.send_response(206 if at else 200)
                if at:
                    self.send_header("Content-Range", f"bytes {at}-{len(data) - 1}/{len(data)}")
                self.send_header("Content-Length", str(len(data) - at))
                self.end_headers()
                if body:
                    self.wfile.write(data[at:][: cam.drop_after])
                    self.close_connection = True

            def do_GET(self):
                self.reply(True)

            def do_HEAD(self):
                self.reply(False)

            def log_message(self, *a):
                pass

        self.http = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        for t in (self.http.serve_forever, self.run_udp, self.run_tcp):
            threading.Thread(target=t, daemon=True).start()

    def close(self):
        self.http.shutdown()
        self.http.server_close()
        self.udp.close()
        self.tcp.close()

    def run_tcp(self):
        with contextlib.suppress(OSError):
            while True:
                self.tcp.accept()

    def push(self, who, cset, cid, payload, sender=1):
        d = duml.encode(0x0200 | sender, 1, cset << 8 | cid << 16, payload)
        self.udp.sendto(struct.pack("<HHHBB", 0x8000 | 20 + len(d), 1, 8, 3, 0) + struct.pack("<H", 0x1000) + b"\0" * 10 + d, who)

    def run_udp(self):
        with contextlib.suppress(OSError):
            while True:
                d, who = self.udp.recvfrom(65536)
                if d[6] == 0:
                    self.udp.sendto(struct.pack("<HHHBB", 0x8008, 1, 0, 0, 0), who)
                for cset, cid, _, _, _, p, _ in duml.frames(d):
                    self.commands.append((cset, cid))
                    self.push(who, 2, 0x80, struct.pack("<IBII", 0x40000000 if self.playback else 0, 0, 60000, 100))
                    self.push(who, 0x0D, 2, b"\0" * 5 + struct.pack("<i", 500) + b"\0" * 11 + bytes([77]) + b"\0" * 13, sender=5)
                    if (cset, cid) == (2, 0x0C):
                        self.push(who, 2, 0x0C, b"\xe0")  # Pocket 3 と同じく断る
                    if (cset, cid) == (1, 1) and p[0] == 0:
                        self.playback = True
                    if (cset, cid) == (0, 0x26) and p[1] == 0:
                        self.answer(who, p[4], duml.u32(p, 10))

    def answer(self, who, ctr, cursor):
        chunk = lambda sub, b=b"": self.push(who, 0, 0x27, bytes([0x4A, sub, 0, 0, ctr, 0, 0, 0, 0, 0]) + b)
        chunk(4)
        if ctr == 1:  # 新しい順に page 件ずつ
            every = [(p, 0x40000 + 16 * (i + 1)) for i, p in enumerate(sorted(self.files))][::-1]
            old = [x for x in every if cursor == 1 or x[1] < cursor]
            show = old[: self.page]
            if show:
                body = struct.pack("<I", len(show))
                for i, (p, h) in enumerate(show):
                    stem, ext = p.rsplit(".", 1)
                    body += record(stem, h, 65, ext.encode(), i + 1 == len(show) == len(old))
                for i in range(0, len(body), 200):
                    chunk(1, body[i : i + 200])
        chunk(3)


FILES = {f"DCIM/DJI_001/DJI_2026010{n}120000_000{n}_D.MP4": os.urandom(300_000 + n) for n in range(1, 6)}


class EndToEnd(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.out = os.path.join(self.tmp.name, "動画 置き場")
        self.env = mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": self.tmp.name + "/c", "XDG_STATE_HOME": self.tmp.name + "/s"})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()

    def run_cli(self, cam, *more):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = cli.main(["--no-wifi", "--ip", "127.0.0.1", "--port", str(cam.udp.getsockname()[1]), "--poke-port",
                             str(cam.tcp.getsockname()[1]), "--http-port", str(cam.http.server_port), "--retry-wait", "0.05",
                             "-o", self.out, *more])
        return code, out.getvalue()

    def test_pull_resume_and_skip(self):
        cam = FakeCamera(FILES, drop_after=120_000)
        self.addCleanup(cam.close)
        code, text = self.run_cli(cam)
        self.assertEqual(code, 0, text)
        self.assertEqual(sorted(os.listdir(self.out)), sorted(p.split("/")[-1] for p in FILES))
        for p, data in FILES.items():
            with open(os.path.join(self.out, p.split("/")[-1]), "rb") as f:
                self.assertEqual(f.read(), data)
        self.assertIn("止まりました", text)
        self.assertIn("電池 77%", text)
        # カメラを書きかえる命令を送っていないこと
        self.assertLessEqual(set(cam.commands), {(0, 0x81), (0, 0x88), (3, 0xDA), (0, 0x99), (2, 0x0C), (1, 1), (0, 0x26)})
        self.assertLessEqual(cam.methods, {"GET", "HEAD"})
        # 2回目は、手元のファイルをよそへ動かしていても取り直さない
        os.unlink(os.path.join(self.out, sorted(os.listdir(self.out))[0]))
        code, text = self.run_cli(cam)
        self.assertEqual(code, 0)
        self.assertIn("まだ取り出していないもの 0 件", text)

    def test_never_overwrites(self):
        cam = FakeCamera(dict(list(FILES.items())[:1]))
        self.addCleanup(cam.close)
        os.makedirs(self.out)
        path = os.path.join(self.out, next(iter(FILES)).split("/")[-1])
        with open(path, "w") as f:
            f.write("別のもの")
        with self.assertRaises(SystemExit):
            self.run_cli(cam)
        with open(path) as f:
            self.assertEqual(f.read(), "別のもの")

    def test_list_only(self):
        cam = FakeCamera(FILES)
        self.addCleanup(cam.close)
        code, text = self.run_cli(cam, "--list")
        self.assertEqual(code, 0)
        self.assertEqual(text.count("1:05"), 5, text)
        self.assertFalse(os.path.exists(self.out))


class Parts(unittest.TestCase):
    def test_frame_round_trip(self):
        raw = duml.cmd(7, 0x45, b"abc")
        self.assertEqual([f[:2] + (f[5],) for f in duml.frames(b"\x55\x01" + raw + raw[:-1])], [(7, 0x45, b"abc")])

    def test_gaps(self):
        pts = [(0, 0.9), (4, 0.1), (8, 0.1), (12, 0.9), (16, 0.1)]
        self.assertEqual(people.gaps(pts, 18), [(4, 12)])
        self.assertEqual(people.gaps(pts, 30), [(4, 12), (16, 30)])

    def test_immich_upload(self):
        got = {}

        class H(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                got.update(key=self.headers["x-api-key"], sha=self.headers["x-immich-checksum"], body=self.rfile.read(int(self.headers["Content-Length"])))
                self.send_response(201)
                self.end_headers()
                self.wfile.write(json.dumps({"id": "1", "status": "created"}).encode())

            def log_message(self, *a):
                pass

        srv = http.server.HTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "DJI_20260102030405_0001_D.MP4")
            with open(p, "wb") as f:
                f.write(b"\0movie\xff" * 1000)
            self.assertEqual(immich.upload(f"http://127.0.0.1:{srv.server_port}/", "k", p), ("1", "created"))
            self.assertEqual(got["sha"], immich.sha1(p))
        srv.shutdown()
        srv.server_close()
        self.assertIn(b"\0movie\xff" * 1000, got["body"])
        self.assertIn(b"2026-01-02T03:04:05", got["body"])


if __name__ == "__main__":
    unittest.main()
