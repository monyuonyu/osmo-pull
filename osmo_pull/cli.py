"""osmo-pull: DJI Osmo Pocket 3 から、ケーブルなしで動画と写真を取り出す。"""
import argparse
import getpass
import json
import os
import shutil
import sys
import time

from . import __version__, ble, download, immich, people
from .session import Session
from .wifi import CON, Wifi


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def xdg(var, default):
    return os.path.join(os.environ.get(var) or os.path.expanduser(default), "osmo-pull")


def load(path):
    try:
        with open(path) as f:
            return json.load(f)
    except FileNotFoundError:
        return {}


def save(path, data):
    os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
    fd = os.open(path + ".new", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace(path + ".new", path)


def clock(s):
    return f"{int(s) // 60}:{int(s) % 60:02d}"


class Link:
    """Bluetooth → Wi-Fi → 会話 のつなぎ直しを受け持つ。"""

    def __init__(self, args, conf, conf_path):
        self.args, self.conf, self.conf_path = args, conf, conf_path
        self.session = None
        self.wifi = None if args.no_wifi else Wifi(args.iface, log)
        self.waiting = None

    def note(self, text):
        if text != self.waiting:
            log(text)
            self.waiting = text

    def up(self):
        if self.session and self.session.alive:
            return True
        if self.session:
            log("切れました:", self.session.error or "原因不明")
            self.session.close()
            self.session = None
        if self.wifi and not self._join():
            return False
        s = Session(self.args.ip, self.args.port, self.args.poke_port, log)
        if not s.start():
            self.note(f"カメラと話せません: {s.error}")
            s.close()
            return False
        self.session, self.waiting = s, None
        if s.battery:
            log(f"電池 {s.battery[0]}%", "（充電中）" if s.battery[1] > 0 else "")
        return True

    def _join(self):
        now = self.wifi.used_by()
        if now == CON:
            return True
        if now and not self.args.take_wifi:
            self.note(f"Wi-Fi は「{now}」が使用中です。空くのを待ちます（切り替えてよければ --take-wifi）")
            time.sleep(self.args.retry_wait)
            return False
        ssid = self.wifi.find(self.args.name)
        if not ssid:
            self.note("カメラの Wi-Fi が見えません。Bluetooth で起こします（電源は入っていますか）")
            got = ble.wake(self.args.name, log=log)
            if got and got["ssid"] and got["password"]:
                self.remember(got["ssid"], got["password"])
            ssid = self.wifi.find(self.args.name)
            if not ssid:
                return False
        password = self.args.password or self.conf.get("cameras", {}).get(ssid)
        if not password:
            if not sys.stdin.isatty():
                raise SystemExit(f"{ssid} のパスワードが分かりません。一度、端末から動かして入力してください")
            password = getpass.getpass(f"{ssid} のパスワード（カメラの「無線情報」の画面）: ")
        if not self.wifi.join(ssid, password):
            self.note("カメラの Wi-Fi につながりません（パスワードは合っていますか）")
            return False
        self.remember(ssid, password)
        return True

    def remember(self, ssid, password):
        if self.conf.setdefault("cameras", {}).get(ssid) != password:
            self.conf["cameras"][ssid] = password
            save(self.conf_path, self.conf)

    def close(self):
        if self.session:
            self.session.close()
        if self.wifi:
            self.wifi.restore()


def parser():
    p = argparse.ArgumentParser(prog="osmo-pull", description=__doc__, epilog="カメラのファイルは消しません。")
    p.add_argument("-o", "--out", help="保存先（既定 ~/Videos/osmo。一度指定すると覚えます）")
    p.add_argument("-l", "--list", action="store_true", help="一覧だけ見る")
    p.add_argument("--again", action="store_true", help="前に取り出したものも、もう一度取り出す")
    p.add_argument("--immich", metavar="URL", help="取り出したあと Immich にも入れる（例 http://localhost:2283）")
    p.add_argument("--immich-key-file", metavar="FILE", help="Immich の API キーを書いたファイル（既定は環境変数 IMMICH_API_KEY）")
    p.add_argument("--people", action="store_true", help="人が映っていない時間を調べる（ffmpeg と onnxruntime が要ります）")
    p.add_argument("--check", metavar="動画", nargs="+", help="カメラにはつながず、手元の動画で人が映っていない時間を調べる")
    p.add_argument("--name", default="OsmoPocket3", help="カメラの名前の始まり（既定 %(default)s）")
    p.add_argument("--iface", help="使う Wi-Fi の機器（既定は自動）")
    p.add_argument("--take-wifi", action="store_true", help="ほかの接続が使っている Wi-Fi でも、カメラに切り替える")
    p.add_argument("--give-up", type=float, default=60, metavar="分", help="進まないまま待つ時間（既定 %(default)g 分）")
    p.add_argument("--version", action="version", version=__version__)
    for name, default in (("--ip", "192.168.2.1"), ("--port", 9004), ("--poke-port", 7001), ("--http-port", 80), ("--retry-wait", 10.0)):
        p.add_argument(name, default=default, type=type(default), help=argparse.SUPPRESS)
    p.add_argument("--no-wifi", action="store_true", help=argparse.SUPPRESS)
    p.set_defaults(password=os.environ.get("OSMO_PASSWORD"))
    return p


def show_gaps(path):
    d, g = people.report(path)
    log(os.path.basename(path), clock(d), "人が映っていない時間:", "、".join(f"{clock(a)}〜{clock(b)}" for a, b in g) or "なし")


def pull(args, link, conf, seen, seen_path):
    base = f"http://{args.ip}:{args.http_port}"
    last_ok, files = time.time(), None

    def wait_or_quit(why):
        if time.time() - last_ok > args.give_up * 60:
            raise SystemExit(f"{args.give_up:g} 分進まなかったので終わります（{why}）。もう一度動かせば続きから再開します")
        time.sleep(args.retry_wait)

    while files is None:
        if link.up():
            try:
                files = [{**f, "size": download.size_of(base, f)} for f in link.session.files]
                break
            except OSError as e:
                log("大きさを調べられません:", e)
        wait_or_quit("カメラにつながらない")
    key = lambda f: f"{os.path.basename(f['path'])}|{f['size']}"
    todo = [f for f in files if args.again or key(f) not in seen]
    log(f"カメラに {len(files)} 件、まだ取り出していないもの {len(todo)} 件（{sum(f['size'] for f in todo) / 1e9:.1f} GB）")
    if args.list:
        for f in files:
            print(f"  {'　' if f in todo else '済'} {os.path.basename(f['path'])}  {f['size'] / 1e6:9.1f} MB  {clock(f['sec']) if f['sec'] else ''}")
        return []
    os.makedirs(args.out, exist_ok=True)
    part = lambda f: os.path.join(args.out, os.path.basename(f["path"]) + ".part")
    have = lambda f: os.path.getsize(part(f)) if os.path.exists(part(f)) else 0
    need, free = sum(f["size"] - have(f) for f in todo), shutil.disk_usage(args.out).free
    if need > free:
        raise SystemExit(f"保存先の空きが足りません（要るのは {need / 1e9:.1f} GB、空きは {free / 1e9:.1f} GB）")
    done = []
    for n, f in enumerate(sorted(todo, key=lambda f: f["size"]), 1):
        name, shown = os.path.basename(f["path"]), [time.time()]

        def progress(at, total):
            nonlocal last_ok
            last_ok = time.time()
            if last_ok - shown[0] > 30:
                shown[0] = last_ok
                b = link.session.battery if link.session else None
                log(f"  {name} {100 * at // total}%", f"電池 {b[0]}%" if b else "")

        while True:
            try:
                if link.up():
                    path = download.fetch(base, f, args.out, progress)
                    break
                why = "カメラにつながらない"
            except FileExistsError:
                raise
            except OSError as e:
                why = str(e)
                log(f"  {name} {have(f) / 1e6:.0f} MB で止まりました: {e}")
            wait_or_quit(why)
        last_ok = time.time()
        seen[key(f)] = time.strftime("%Y-%m-%d %H:%M:%S")
        save(seen_path, seen)
        done.append(path)
        log(f"{n}/{len(todo)} {name} {f['size'] / 1e6:.0f} MB")
    return done


def main(argv=None):
    args = parser().parse_args(argv)
    if args.check:
        for v in args.check:
            show_gaps(v)
        return 0
    conf_path = os.path.join(xdg("XDG_CONFIG_HOME", "~/.config"), "config.json")
    seen_path = os.path.join(xdg("XDG_STATE_HOME", "~/.local/state"), "pulled.json")
    conf, seen = load(conf_path), load(seen_path)
    if args.out and conf.get("out") != os.path.abspath(args.out):
        conf["out"] = os.path.abspath(args.out)
        save(conf_path, conf)
    args.out = conf.get("out") or os.path.expanduser("~/Videos/osmo")
    api_key = None
    if args.immich:
        api_key = os.environ.get("IMMICH_API_KEY")
        if args.immich_key_file:
            with open(os.path.expanduser(args.immich_key_file)) as f:
                api_key = f.read().strip()
        if not api_key:
            raise SystemExit("Immich の API キーがありません（--immich-key-file か IMMICH_API_KEY）")
    link, failed = None, 0
    try:
        link = Link(args, conf, conf_path)
        done = pull(args, link, conf, seen, seen_path)
    except KeyboardInterrupt:
        log("中断しました。もう一度動かせば続きから再開します")
        return 130
    except (RuntimeError, FileExistsError) as e:
        raise SystemExit(str(e))
    finally:
        if link:
            link.close()
    for path in done:  # ここから先はカメラとつながっていなくてよい
        for wanted, job in ((args.immich, lambda: log("Immich", os.path.basename(path), immich.upload(args.immich, api_key, path)[1])),
                            (args.people and path.upper().endswith((".MP4", ".MOV")), lambda: show_gaps(path))):
            if wanted:
                try:
                    job()
                except Exception as e:
                    failed += 1
                    log("失敗:", os.path.basename(path), e)
    if not args.list:
        log(f"終わり: {len(done)} 件を {args.out} に取り出しました" + (f"。あとの処理で {failed} 件失敗" if failed else ""))
    return 1 if failed else 0
