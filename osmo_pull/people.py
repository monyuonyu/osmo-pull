"""人が映っていない時間を調べる。手元の YOLOX-tiny で見るので、映像は外へ出ない。"""
import os
import subprocess
import urllib.request

MODEL_URL = "https://github.com/Megvii-BaseDetection/YOLOX/releases/download/0.1.1rc0/yolox_tiny.onnx"
N = 416


def model_path():
    d = os.path.join(os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache"), "osmo-pull")
    p = os.path.join(d, "yolox_tiny.onnx")
    if not os.path.exists(p):
        os.makedirs(d, exist_ok=True)
        urllib.request.urlretrieve(MODEL_URL, p + ".part")
        os.rename(p + ".part", p)
    return p


def scores(video, step):
    """[(秒, 人らしさ 0〜1)] を step 秒おきに返す。"""
    import numpy as np
    import onnxruntime as ort

    opt = ort.SessionOptions()
    opt.intra_op_num_threads = 2
    net = ort.InferenceSession(model_path(), opt, providers=["CPUExecutionProvider"])
    name = net.get_inputs()[0].name
    vf = (f"fps=1/{step}:round=up,scale={N}:{N}:force_original_aspect_ratio=decrease,"
          f"pad={N}:{N}:(ow-iw)/2:(oh-ih)/2:color=0x727272,format=bgr24")
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-threads", "2", "-skip_frame", "nokey", "-i", video, "-map", "0:v:0",
                          "-vf", vf, "-f", "rawvideo", "-"], stdout=subprocess.PIPE)
    out = []
    while len(b := p.stdout.read(N * N * 3)) == N * N * 3:
        a = np.frombuffer(b, np.uint8).reshape(N, N, 3).transpose(2, 0, 1)[None].astype(np.float32)
        d = net.run(None, {name: a})[0][0]
        out.append((len(out) * step, float((d[:, 4] * d[:, 5]).max())))
    if p.wait() or not out:
        raise RuntimeError(f"動画を読めません: {video}")
    return out


def gaps(points, duration, at_least=8, threshold=0.35):
    """人が映っていない時間 [(始まり, 終わり)]。at_least 秒より短いものは除く。"""
    out, start = [], None
    for t, p in [x for x in points if x[0] < duration] + [(duration, 1.0)]:
        if p <= threshold and start is None:
            start = t
        elif p > threshold and start is not None:
            if t - start >= at_least:
                out.append((start, t))
            start = None
    return out


def duration(video):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", video],
                       capture_output=True, text=True, check=True)
    return float(r.stdout)


def report(video):
    d = duration(video)
    return d, gaps(scores(video, 4 if d > 240 else 2), d)
