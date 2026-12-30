**日本語** | [English](guide.en.md) | [简体中文](guide.zh-CN.md)

# osmo-pull

DJI Osmo Pocket 3 の動画と写真を、**ケーブルもスマホのアプリも使わずに** Linux のパソコンへ取り出す道具です。

Pull videos and photos from a DJI Osmo Pocket 3 to a Linux PC over Wi-Fi: no cable, no phone app. → [English](../README.en.md)

```
$ osmo-pull -o ~/Videos/osmo
```

これだけで、カメラを Bluetooth で見つけ、カメラの Wi-Fi を起こしてつなぎ、まだ取り出していないものだけを取り出します。

- **途中で切れても続きから。** カメラの電源が落ちても、入れ直せば自動で再開します。
- **元の画質のまま。** 大きさが元と合うまで、完成の名前（`.MP4`）にはなりません。
- **カメラの中身は変えません。** 消す・録画する・設定を変える命令は送りません。
- **ほかの通信はそのまま。** 有線でネットにつないだまま使えます。ほかの接続が Wi-Fi を使っているときは、割り込まずに待ちます。
- **Immich にも入れられます。** `--immich`
- **人が映っていない時間を調べられます。** `--people`（手元で調べるので、映像は外へ出ません）

**→ [入れ方](#用意するもの)（Linux）**　本物の Osmo Pocket 3 で、一覧から取り出しまで確かめています。DJI とは関係のない、非公式の道具です。

## 用意するもの

- Wi-Fi と Bluetooth のある Linux（NetworkManager と BlueZ）
- Python 3.10 以上
- `--people` を使うなら ffmpeg

```
pipx install 'osmo-pull[people] @ git+https://github.com/monyuonyu/osmo-pull'
```

## 使い方

1. カメラの電源を入れて、**充電につなぐ**。
2. カメラの設定で、自動電源オフを「しない」にしておく（長くかかるとき）。
3. `osmo-pull` を動かす。初めてのときは、カメラの画面に出る確認で「同意する」を押す。
4. パスワードを聞かれたら、カメラの「無線情報」の画面にあるものを入れる。次からは覚えています。

| したいこと | 命令 |
|---|---|
| 一覧だけ見る | `osmo-pull --list` |
| Immich にも入れる | `osmo-pull --immich http://localhost:2283 --immich-key-file ~/.config/immich/api_key` |
| 人が映っていない時間も調べる | `osmo-pull --people` |
| 手元の動画だけ調べる | `osmo-pull --check 動画.MP4` |
| 一度取り出したものも取り直す | `osmo-pull --again` |
| 家の Wi-Fi につながっているパソコンで使う（終わったら元に戻します） | `osmo-pull --take-wifi` |

パスワードは `~/.config/osmo-pull/config.json`（自分だけが読める）に、取り出した記録は `~/.local/state/osmo-pull/pulled.json` に置きます。

## 知っておくこと

- 確かめたのは Osmo Pocket 3 だけです。
- 2.4GHz のつながりで、速さは毎秒 3〜6MB でした。30GB で 1.5〜3 時間ほどかかります。
- 取り出しの間は、カメラへ数秒おきに合図を送っています。自動電源オフを防ぐ狙いですが、効くかどうかは確かめられていません。
- 人の見分けは、ぶれた場面や、体の一部しか映っていない場面で外すことがあります。
- DJI の公式のものではありません。カメラの更新で使えなくなることがあります。

## 試験

本物のカメラは要りません（偽のカメラを立てて試します）。

```
python -m unittest -v tests.test_all
```

## もとになったもの

カメラとの会話の手順は、次の方々の解析によるものです。ありがとうございます。

- [smithplus/Osmotic](https://github.com/smithplus/Osmotic)（MIT）— Mac 用。会話の手順と一覧の読み解きは、これを Python に書き直したものです。
- [KonradIT/osmosis](https://github.com/KonradIT/osmosis) — Android 用。Osmotic のもとになった解析です。
- [KonradIT/osmo-download](https://github.com/KonradIT/osmo-download) — 合図を送り続ける考え方を参考にしました。

人の見分けには [YOLOX](https://github.com/Megvii-BaseDetection/YOLOX)（Apache-2.0）のモデルを、初めて使うときに取ってきます。

ライセンスは MIT です。もとの表示は `THIRD_PARTY_LICENSE` にあります。
