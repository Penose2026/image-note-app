# 内置默认壁纸目录。

本目录的 5 张 JPG 会随 APK 一起打包，是「外观设置」面板里的默认壁纸：

| 文件 | 名称 | 配套配色 |
|---|---|---|
| cafe_warm.jpg | 暖橘咖啡（默认） | cafe_warm |
| cafe_night.jpg | 雪夜蓝调 | cafe_night |
| cafe_soft.jpg | 柔焦奶白 | cafe_soft |
| cafe_window.jpg | 橱窗霓虹 | cafe_window |
| cafe_street.jpg | 落雪街角 | cafe_street |

- 尺寸统一为 1600×1000（16:10 横屏），应用内按 cover 方式等比铺满并居中裁切，
  因此换成其它比例的屏幕也不会变形。
- 每张壁纸的配色定义在 `src/ui/theme.py` 的 `THEMES` 里；
  想增删壁纸，需同步修改 `src/ui/wallpaper.py` 的 `BUILTIN_WALLPAPERS` 与 `THEMES`。
- 用户自己的壁纸不放在这里（它们在应用私有目录 `wallpapers/` 下），
  从「外观设置 → 从相册添加」导入。
