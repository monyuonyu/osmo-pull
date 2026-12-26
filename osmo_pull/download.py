"""HTTP での取り出し。途中で切れたら続きから。カメラのファイルは消さない。"""
import os
import urllib.request


def url(base, f, path=None):
    return f"{base}/v2?storage={f['store']}&path={path or f['path']}"


def size_of(base, f, timeout=8):
    req = urllib.request.Request(url(base, f), method="HEAD")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return int(r.headers["Content-Length"])


def fetch(base, f, out_dir, progress=lambda done, total: None, timeout=20):
    """f['size'] まで取り切ったら完成の名前に変える。届いたバイト数が合わなければ OSError。"""
    dst = os.path.join(out_dir, os.path.basename(f["path"]))
    part = dst + ".part"
    if os.path.exists(dst):
        if os.path.getsize(dst) == f["size"]:
            return dst
        raise FileExistsError(f"同じ名前で大きさの違うファイルがあります: {dst}")
    at = os.path.getsize(part) if os.path.exists(part) else 0
    if at > f["size"]:
        os.unlink(part)
        at = 0
    if at < f["size"]:
        req = urllib.request.Request(url(base, f), headers={"Range": f"bytes={at}-", "Accept": "*/*"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            if at and (r.status != 206 or not r.headers.get("Content-Range", "").startswith(f"bytes {at}-")):
                raise OSError("続きから読めません")
            with open(part, "ab") as o:
                while chunk := r.read(1 << 20):
                    o.write(chunk)
                    at += len(chunk)
                    progress(at, f["size"])
    if os.path.getsize(part) != f["size"]:
        raise OSError("途中で切れました")
    os.rename(part, dst)
    return dst
