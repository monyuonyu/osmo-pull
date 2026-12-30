[日本語](README.md) | **English** | [简体中文](README.zh-CN.md)

# osmo-pull

Pulls the videos and photos off a DJI Osmo Pocket 3 onto a Linux computer, **without a cable or the phone app**.

```
$ osmo-pull -o ~/Videos/osmo
```

That finds the camera over Bluetooth, wakes its Wi-Fi, connects, and takes only what you don't have yet.

- **Goes on where it stopped.** If the camera switches off, turn it on again and it resumes by itself
- **The original quality.** A file only gets its final name (`.MP4`) once its size matches the original
- **Leaves the camera as it is.** It never tells it to delete, record or change a setting
- **Leaves your network alone.** It works beside a wired connection, and waits if something else is using the Wi-Fi
- **Into Immich, too.** With `--immich`
- **Finds the stretches without people.** `--people` looks for them on your own computer: no video leaves it

**→ [Install](#what-you-need) (Linux)**. Tried from listing to download on a real Osmo Pocket 3.
Unofficial, and not affiliated with DJI. **Its messages are in Japanese.**

## What you need

- Linux with Wi-Fi and Bluetooth (NetworkManager and BlueZ), and Python 3.10 or later
- ffmpeg, for `--people`

```
pipx install 'osmo-pull[people] @ git+https://github.com/monyuonyu/osmo-pull'
```

## How to use it

1. Turn the camera on and **connect it to a charger**. For long transfers, set its auto power off to "never".
2. Run `osmo-pull`. The first time, agree on the camera's screen.
3. If it asks for a password, it's on the camera's wireless information screen. It's remembered from then on.

| To | run |
|---|---|
| only list what's there | `osmo-pull --list` |
| put it into Immich as well | `osmo-pull --immich http://localhost:2283 --immich-key-file ~/.config/immich/api_key` |
| find the stretches without people | `osmo-pull --people` |
| only check a video you already have | `osmo-pull --check VIDEO.MP4` |
| take everything again | `osmo-pull --again` |
| use a computer that's on your home Wi-Fi (put back afterwards) | `osmo-pull --take-wifi` |

The password is kept in `~/.config/osmo-pull/config.json`, readable only by you.

## Good to know

- Only tried with the Osmo Pocket 3
- Over 2.4 GHz it ran at 3 to 6 MB a second: about 1.5 to 3 hours for 30 GB
- People can be missed when the picture is blurred or shows only part of them
- An update of the camera may break it

## Thanks

How to talk to the camera was worked out by [smithplus/Osmotic](https://github.com/smithplus/Osmotic) (MIT), which this
rewrites in Python, [KonradIT/osmosis](https://github.com/KonradIT/osmosis) and
[KonradIT/osmo-download](https://github.com/KonradIT/osmo-download). People are found with
[YOLOX](https://github.com/Megvii-BaseDetection/YOLOX) (Apache-2.0), fetched the first time it's needed.

MIT License. Notices of the originals are in `THIRD_PARTY_LICENSE`.
