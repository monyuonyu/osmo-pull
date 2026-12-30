[日本語](README.md) | **English** | [简体中文](README.zh-CN.md)

# osmo-pull

Pulls the videos and photos off a DJI Osmo Pocket 3 onto Linux, **without a cable or the phone app**.

```
$ osmo-pull -o ~/Videos/osmo
```

- Goes on where it stopped
- The original quality, and nothing on the camera is changed
- Into Immich as well, if you like

## Install

You need Linux with Wi-Fi and Bluetooth, and Python 3.10 or later. Its messages are in Japanese.

```
pipx install 'osmo-pull[people] @ git+https://github.com/monyuonyu/osmo-pull'
```

Turn the camera on, connect it to a charger, and run `osmo-pull`. The first time, agree on the camera's screen.

[More about it](docs/guide.en.md): all options, speed, and whose work it builds on

MIT License. Unofficial, not affiliated with DJI.
