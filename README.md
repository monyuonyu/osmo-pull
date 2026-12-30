**日本語** | [English](README.en.md) | [简体中文](README.zh-CN.md)

# osmo-pull

DJI Osmo Pocket 3 の動画と写真を、**ケーブルもスマホのアプリも使わずに** Linux へ取り出す道具です。

```
$ osmo-pull -o ~/Videos/osmo
```

- 途中で切れても、続きから取り出す
- 元の画質のまま。カメラの中身は変えない
- Immich にも入れられる

## 入れる

Wi-Fi と Bluetooth のある Linux と、Python 3.10 以降が要ります。

```
pipx install 'osmo-pull[people] @ git+https://github.com/monyuonyu/osmo-pull'
```

カメラの電源を入れて充電につなぎ、`osmo-pull` を動かします。初めてのときは、カメラの画面で「同意する」を押してください。

[くわしい説明](docs/guide.md)（全部の命令・速さ・もとになったもの）

MIT License。DJI とは関係のない、非公式の道具です。
