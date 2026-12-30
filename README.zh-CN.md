[日本語](README.md) | [English](README.en.md) | **简体中文**

# osmo-pull

把 DJI Osmo Pocket 3 中的视频和照片取到 Linux 电脑上，**无需数据线，也无需手机应用**。

```
$ osmo-pull -o ~/Videos/osmo
```

它会通过蓝牙找到相机，唤醒相机的 Wi-Fi 并连接，只取出尚未取过的内容。

- **中断后可继续。** 相机断电后重新开机，会自动接着传
- **保持原画质。** 只有大小与原文件一致后，才会改成最终文件名（`.MP4`）
- **不改动相机内容。** 不会发送删除、录制或更改设置的命令
- **不影响其他网络。** 可在有线联网的同时使用；如果 Wi-Fi 正被占用，会等待而不会抢占
- **也可导入 Immich。** 使用 `--immich`
- **可以找出没有人的片段。** `--people` 在本机上分析，视频不会外传

**→ [安装](#准备)（Linux）**。已在真实的 Osmo Pocket 3 上从列表到取出全程验证。
非官方工具，与 DJI 无关。**提示信息为日语。**

## 准备

- 带 Wi-Fi 和蓝牙的 Linux（NetworkManager 和 BlueZ），Python 3.10 以上
- 使用 `--people` 需要 ffmpeg

```
pipx install 'osmo-pull[people] @ git+https://github.com/monyuonyu/osmo-pull'
```

## 使用方法

1. 打开相机并**接上充电器**。传输时间较长时，请把自动关机设为“从不”。
2. 运行 `osmo-pull`。第一次使用时，请在相机屏幕上选择同意。
3. 如果询问密码，请查看相机的无线信息画面。之后会自动记住。

| 想做的事 | 命令 |
|---|---|
| 只看列表 | `osmo-pull --list` |
| 同时导入 Immich | `osmo-pull --immich http://localhost:2283 --immich-key-file ~/.config/immich/api_key` |
| 找出没有人的片段 | `osmo-pull --people` |
| 全部重新取出 | `osmo-pull --again` |
| 在连着家里 Wi-Fi 的电脑上使用（结束后恢复） | `osmo-pull --take-wifi` |

## 注意

- 只在 Osmo Pocket 3 上验证过
- 2.4GHz 下速度为每秒 3～6MB，30GB 约需 1.5～3 小时
- 画面模糊或只拍到身体一部分时，可能认不出人
- 相机更新后可能无法使用

## 致谢

与相机通信的方法来自 [smithplus/Osmotic](https://github.com/smithplus/Osmotic)（MIT）、[KonradIT/osmosis](https://github.com/KonradIT/osmosis)
和 [KonradIT/osmo-download](https://github.com/KonradIT/osmo-download)。识别人物使用 [YOLOX](https://github.com/Megvii-BaseDetection/YOLOX)（Apache-2.0）。

MIT 许可证。原项目的声明见 `THIRD_PARTY_LICENSE`。
