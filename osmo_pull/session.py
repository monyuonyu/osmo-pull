"""カメラとの UDP の会話: 登録、再生モード、一覧、接続の維持。

手順は smithplus/Osmotic と KonradIT/osmosis（どちらも MIT）の解析による。
カメラの設定を変える命令（時計合わせ・録画・削除など）は送らない。
"""
import random
import socket
import struct
import threading
import time

from . import duml
from .duml import u16

BEAT = bytes.fromhex("170046237c415050000000000002")
HANDSHAKE = "000064006400c005140000640000019001c005140000640014006400c00514000064000101040102"
SD, INTERNAL = 1, 2  # 一覧の問い合わせ番号
NEWEST = {SD: 1, INTERNAL: 0x40000001}


class Session:
    pace = 1.0  # 返事を待つ時間の倍率（試験では縮める）

    def __init__(self, ip="192.168.2.1", port=9004, poke_port=7001, log=print):
        self.ip, self.port, self.poke_port, self.log = ip, port, poke_port, log
        self.battery = None  # (残り%, mA)
        self.playback = None
        self.files = None
        self.error = None
        self.ready = threading.Event()
        self._stop = threading.Event()
        self._thread = None

    # ---- 外から使うもの ----
    def start(self, timeout=60):
        """つないで一覧を取り、あとは裏で接続を保つ。うまくいけば True。"""
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()
        self.ready.wait(timeout)
        return self.files is not None

    @property
    def alive(self):
        return bool(self._thread and self._thread.is_alive() and self.files is not None)

    def close(self):
        self._stop.set()
        if self._thread:
            self._thread.join(10)

    # ---- 裏の仕事 ----
    def _run(self):
        try:
            if self._open():
                self._enter_playback()
                self.files = self._list_all()
                self.ready.set()
                self._keep()
            else:
                self.error = "カメラから返事がない"
        except Exception as e:  # 裏の仕事なので、理由を残して終える
            self.error = f"{type(e).__name__}: {e}"
        finally:
            self.ready.set()
            if hasattr(self, "sock"):
                self.sock.close()

    def _keep(self):
        threading.Thread(target=self._stay_awake, daemon=True).start()
        n = 0
        while not self._stop.is_set():
            self._recv(200)
            self._ack()
            if n % 3 == 0:
                self._beat()
            if n % 33 == 0:
                self._send(2, 0x0C, bytes.fromhex("01010001"), 1, 0)
            if time.time() - self.last_rx > 10:
                self.error = "カメラが黙った"
                return
            n += 1
            self._stop.wait(0.3)
        self._send(2, 0x0C, bytes.fromhex("01010000"), 1, 0)  # 再生モードを終える
        time.sleep(0.2)

    def _stay_awake(self):
        """7001 番へ合図を送り続ける。自動電源オフを防ぐ狙いだが、Pocket 3 での効き目は未確認。"""
        while not self._stop.is_set() and self._thread.is_alive():
            try:
                with socket.create_connection((self.ip, self.poke_port), 3) as s:
                    while not self._stop.wait(4) and self._thread.is_alive():
                        s.sendall(duml.pair())
            except OSError:
                self._stop.wait(5)

    def _open(self):
        try:
            with socket.create_connection((self.ip, self.poke_port), 1.5) as s:
                s.sendall(duml.pair())
                time.sleep(0.4 * self.pace)
        except OSError:
            pass
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4 << 20)
        self.sock.connect((self.ip, self.port))
        self.sid = random.randrange(0x1000, 0xFFFE)
        self.base = self.channel = random.randrange(0x1000, 0xF000) & 0xFFF8
        self.seq, self.msg_id, self.counter = 0, 0xA000, 0
        self.cursor = self.dl_cursor = 0
        self.reply_0c = None
        self.last_rx = time.time()
        hello = bytearray.fromhex(HANDSHAKE)
        hello[:2] = u16(self.base)
        for _ in range(20):
            self._raw(0, bytes(hello))
            if any(d[6] == 0 for d in self._recv(350)):
                break
        else:
            return False
        for _ in range(5):
            self._recv(400)
            self._ack()
        self.seq = (self.channel + 8) & 0xFFFF
        for args in ((0, 0x81, duml.info(), 8, 2, 4), (0, 0x88, BEAT, 8, 1), (3, 0xDA, bytes.fromhex("05ffffffff"), 3, 0)):
            self._send(*args)
            self._recv(400)
            self._ack()
        for i, name in enumerate((b"cam_storage", b"cam_status")):
            body = b"\2\2\0\0" + struct.pack("<I", 0x69DF + i) + b"\0\0\0" + u16(len(name) + 6) + u16(len(name)) + name + b"\0" * 4
            self._send(0, 0x99, body, 8, 1)
        for _ in range(4):
            self._recv(400)
            self._ack()
        return True

    # ---- 送る・受け取る ----
    def _header(self, kind, size, seq):
        h = u16(0x8000 | (8 + size) & 0x3FFF) + u16(self.sid) + u16(seq) + bytes([kind])
        x = 0
        for b in h:
            x ^= b
        return h + bytes([x])

    def _tx(self, data):
        try:
            self.sock.send(data)
        except OSError:
            pass

    def _raw(self, kind, payload):
        self._tx(self._header(kind, len(payload), self.seq) + payload)
        self.seq = (self.seq + 8) & 0xFFFF

    def _ack(self):
        group = lambda v: u16(v) * 2 + b"\0" * 4
        p = group(self.cursor) + group(self.dl_cursor) + group(self.base) + b"\0\0"
        self._tx(self._header(4, len(p), 0) + p)

    def _beat(self):
        self._send(0, 0x88, BEAT, 8, 1)

    def _send(self, cset, cid, payload, rtype, rid, ctype=2):
        self.counter += 1
        frame = duml.encode(2 | ((rid << 5 | rtype) << 8), self.msg_id, ctype << 5 | cset << 8 | cid << 16, payload)
        self.msg_id = (self.msg_id + 1) & 0xFFFF
        self._raw(5, u16(self.seq - 8) + u16(self.seq) + b"\0" * 4 + bytes([self.counter & 255, 1, 0, 0]) + frame)

    def _recv(self, ms):
        out, end = [], time.time() + ms / 1000 * self.pace
        while (left := end - time.time()) > 0:
            self.sock.settimeout(left)
            try:
                d = self.sock.recv(65536)
            except socket.timeout:
                break
            except OSError:
                time.sleep(0.05)
                continue
            if len(d) < 8:
                continue
            self.last_rx = time.time()
            kind = d[6]
            if kind == 2:  # 映像は使わない
                continue
            if len(d) >= 10 and (ch := d[8] | d[9] << 8):
                self.channel = ch
            if kind == 1 and len(d) == 34:
                self.cursor, self.dl_cursor = d[10] | d[11] << 8, d[18] | d[19] << 8
            for f in duml.frames(d):
                key, p = f[:2], f[5]
                if key == (2, 0x80) and len(p) >= 13:
                    self.playback = bool(duml.u32(p, 0) & 0x40000000)
                elif key == (2, 0x0C) and p:
                    self.reply_0c = p[0]
                elif key == (0x0D, 2) and len(p) > 20 and p[20] <= 100:
                    self.battery = (p[20], int.from_bytes(p[5:9], "little", signed=True))
            out.append(d)
        return out

    # ---- 再生モードと一覧 ----
    def _enter_playback(self):
        self._recv(120)
        self.reply_0c = None
        for _ in range(3):
            if self.playback:
                return True
            self._send(2, 0x0C, bytes.fromhex("01010001"), 1, 0)
            end = time.time() + 0.9
            while time.time() < end and not self.playback and not self.reply_0c:
                self._recv(100)
                self._ack()
            if self.reply_0c:  # Pocket 3 はこちらを断るので、下の道を使う
                break
        for i in range(50):
            if self.playback:
                return True
            self._send(1, 1, bytes.fromhex("0300000000040000000701" if i < 6 else "0000000000040000000401"), 1, 0, 0)
            self._recv(50)
        return bool(self.playback)

    def _page(self, cursors):
        blob = b""
        self._send(0, 0x26, duml.listcmd(SD, cursors[SD]), 1, 0)
        for n in range(18):
            for d in self._recv(700):
                blob += b"".join(f[6] for f in duml.frames(d) if f[:2] == (0, 0x27))
            self._ack()
            self._beat()
            if n == 1:
                self._send(0, 0x26, duml.TRIGGER, 1, 0)
            if n == 2:
                self._send(0, 0x26, duml.listcmd(INTERNAL, cursors[INTERNAL]), 1, 0)
            if n >= 3 and duml.ended(blob, [SD, INTERNAL]):
                break
        return {c: duml.decode(duml.manifest(blob, c)) for c in (SD, INTERNAL)}

    def _list_all(self):
        cursors, found, empty = dict(NEWEST), {}, 0
        for _ in range(200):
            fresh = 0
            for c, (files, declared) in self._page(cursors).items():
                if 0 < declared <= 512 and len(files) < declared:
                    self.log(f"一覧の一部が届いていません（{len(files)}/{declared}）")
                for f in files:
                    if f["path"] not in found:
                        found[f["path"]] = {**f, "store": c - 1}
                        fresh += 1
                handles = [f["handle"] for f in files if f["handle"] and (cursors[c] == NEWEST[c] or f["handle"] < cursors[c])]
                if handles:
                    cursors[c] = min(handles)
            if fresh:
                empty = 0
                continue
            empty += 1
            if found or empty >= 2:  # 記録が見え始める前のことがあるので、空なら一度だけ聞き直す
                break
            self._enter_playback()
        return sorted(found.values(), key=lambda f: f["path"])
