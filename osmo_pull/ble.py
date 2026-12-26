"""Bluetooth でカメラを見つけ、Wi-Fi を出してもらう。初回はカメラの画面で「同意する」を押す。"""
import asyncio
import time

from . import duml

FFF4 = "0000fff4-0000-1000-8000-00805f9b34fb"
FFF5 = "0000fff5-0000-1000-8000-00805f9b34fb"


async def _wake(prefix, scan_s, hold_s, log):
    from bleak import BleakClient, BleakScanner

    dev = await BleakScanner.find_device_by_filter(lambda d, a: (d.name or a.local_name or "").startswith(prefix), timeout=scan_s)
    if not dev:
        return None
    got = {"name": dev.name, "ssid": None, "password": None, "approval": False}
    gone, inbox, buf = asyncio.Event(), asyncio.Queue(), bytearray()

    def on_data(_, data):
        buf.extend(data)
        frames = duml.frames(bytes(buf))
        for f in frames:
            inbox.put_nowait(f)
        if frames:
            last = frames[-1][6]
            del buf[: bytes(buf).rfind(last) + len(last)]
        if len(buf) > 2048:
            buf.clear()

    async with BleakClient(dev, disconnected_callback=lambda _: gone.set(), timeout=30) as c:

        async def write(frame):
            if not gone.is_set():
                await c.write_gatt_char(FFF5, frame, response=False)
                await asyncio.sleep(0.06)

        async def ask_wifi():
            await write(duml.cmd(0x53, 0x10, b"\0" * 4, 0x1C02, 0x8053))
            await asyncio.sleep(0.8)
            for _ in range(4):
                if not got["ssid"]:
                    await write(duml.cmd(7, 7, b"", 0x0702, 0x8007))
                    await asyncio.sleep(0.5)
                if not got["password"]:
                    await write(duml.cmd(7, 0x0E, b"", 0x0702, 0x800E))
                    await asyncio.sleep(1.8)

        await c.start_notify(FFF4, on_data)
        await c.start_notify(FFF5, on_data)
        await c.write_gatt_char(FFF4, b"\1\0", response=True)
        await asyncio.sleep(0.2)
        await write(duml.cmd(0, 0x2B, b"\4\0", 0xF002, 0x802B))
        await write(duml.pair())
        task, end = None, time.time() + hold_s
        while time.time() < end and not gone.is_set() and not (got["ssid"] and got["password"]):
            try:
                f = await asyncio.wait_for(inbox.get(), 0.5)
            except asyncio.TimeoutError:
                continue
            cset, cid, flags, _, _, p, _ = f
            if flags == 0x40:
                await write(duml.response(f))
            approved = (cset, cid) == (7, 0x46) or ((cset, cid) == (7, 0x45) and p[1:2] == b"\1")
            if (cset, cid) == (7, 0x45) and p[1:2] == b"\2" and not got["approval"]:
                got["approval"] = True
                log("カメラの画面で「同意する」を押してください")
            if approved and not task:
                task = asyncio.create_task(ask_wifi())
            if flags != 0x40 and cset == 7 and cid in (7, 0x0E) and len(p) > 2:
                got["ssid" if cid == 7 else "password"] = p[2 : 2 + p[1]].decode("utf-8", "replace")
        if task:
            task.cancel()
    return got


def wake(prefix="Osmo", scan_s=15, hold_s=25, log=print):
    """見つからなければ None。つながった直後にカメラ側から切られることがあるが、それでも Wi-Fi は出る。"""
    try:
        return asyncio.run(_wake(prefix, scan_s, hold_s, log))
    except Exception as e:
        log(f"Bluetooth: {type(e).__name__} {e}")
        return {"name": None, "ssid": None, "password": None, "approval": False}
