"""NetworkManager（nmcli）で、カメラの Wi-Fi に「それ専用」でつなぐ。

インターネットの出口と名前解決はカメラへ向けないので、有線の通信はそのまま使える。
"""
import os
import subprocess
import tempfile
import time

CON = "osmo-pull"


def nmcli(*args, timeout=60):
    return subprocess.run(["nmcli", *args], capture_output=True, text=True, timeout=timeout)


class Wifi:
    def __init__(self, iface=None, log=print):
        self.log = log
        self.before = None  # 切り替える前につながっていた接続
        self.turned_on = nmcli("radio", "wifi").stdout.strip() == "disabled"
        if self.turned_on:
            nmcli("radio", "wifi", "on")
            time.sleep(5)
        self.iface = iface or self._first()
        if not self.iface:
            raise RuntimeError("Wi-Fi の機器が見つかりません")
        if self.turned_on:  # 入れたとたん家の Wi-Fi につながっていたら、切り離す
            nmcli("device", "set", self.iface, "autoconnect", "no")
            nmcli("device", "disconnect", self.iface)

    @staticmethod
    def _devices():
        return [line.split(":", 3) for line in nmcli("-t", "-f", "DEVICE,TYPE,STATE,CONNECTION", "device").stdout.splitlines()]

    def _first(self):
        return next((d[0] for d in self._devices() if d[1] == "wifi"), None)

    def used_by(self):
        """いまつながっている接続の名前（無ければ空）"""
        return next((d[3] for d in self._devices() if d[0] == self.iface and d[2].startswith("connect")), "")

    def find(self, prefix):
        nmcli("device", "wifi", "rescan", "ifname", self.iface)
        time.sleep(5)
        names = nmcli("-t", "-f", "SSID", "device", "wifi", "list", "ifname", self.iface, "--rescan", "no").stdout.splitlines()
        return next((n for n in names if n.startswith(prefix)), None)

    def join(self, ssid, password):
        now = self.used_by()
        if now and now != CON:
            self.before = now
        nmcli("connection", "delete", CON)
        r = nmcli("connection", "add", "type", "wifi", "ifname", self.iface, "con-name", CON, "ssid", ssid,
                  "autoconnect", "no", "ipv4.never-default", "yes", "ipv4.ignore-auto-dns", "yes", "ipv6.method", "disabled",
                  "wifi-sec.key-mgmt", "wpa-psk", "wifi-sec.psk-flags", "2")
        if r.returncode:
            raise RuntimeError(r.stderr.strip())
        fd, path = tempfile.mkstemp()  # 0600。パスワードをコマンドの引数に出さない
        try:
            os.write(fd, f"802-11-wireless-security.psk:{password}\n".encode())
            os.close(fd)
            r = nmcli("-w", "40", "connection", "up", CON, "passwd-file", path)
        finally:
            os.unlink(path)
        return r.returncode == 0

    def restore(self):
        nmcli("connection", "delete", CON)
        if self.before:
            nmcli("-w", "30", "connection", "up", self.before)
        if self.turned_on:
            nmcli("device", "set", self.iface, "autoconnect", "yes")
            nmcli("radio", "wifi", "off")
