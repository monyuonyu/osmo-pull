[日本語](README.md) | [English](README.en.md) | **简体中文**

# osmo-pull

把 DJI Osmo Pocket 3 中的视频和照片取到 Linux 上，**无需数据线，也无需手机应用**。

```
$ osmo-pull -o ~/Videos/osmo
```

- 中断后可继续
- 保持原画质，不改动相机内容
- 也可导入 Immich

## 安装

需要带 Wi-Fi 和蓝牙的 Linux，以及 Python 3.10 以上。提示信息为日语。

```
pipx install 'osmo-pull[people] @ git+https://github.com/monyuonyu/osmo-pull'
```

打开相机并接上充电器，运行 `osmo-pull`。第一次使用时，请在相机屏幕上选择同意。

[详细说明](docs/guide.zh-CN.md)

MIT 许可证。非官方工具，与 DJI 无关。
