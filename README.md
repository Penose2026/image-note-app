# 图片笔记管理与二次标注应用（ImageNote）

一个**纯本地、单用户、离线**运行的 Android 平板应用：上传题目图片 → 离线识别文字 → 手指/触控笔框选区域 → 在侧边为每个区域写解题笔记 → 按学科分类与搜索。优先横屏使用。

- 交付物：本仓库源码（解压后根目录即可直接作为 GitHub 仓库根目录）。
- 主方案：**GitHub Actions + Buildozer 自动构建 APK** → 平板本地离线运行。
- 备选方案：**Termux 本地运行**（APK 构建失败或需要更强 OCR 时使用）。

---

## 1. 技术选型

| 层 | 选型 | 理由 |
|---|---|---|
| 语言 | Python 3 | 需求指定；生态成熟 |
| GUI 框架 | **Kivy 2.3**（纯 Kivy，不用 KivyMD） | Kivy 是 Python 打包安卓最成熟的方案（python-for-android），原生支持多点触控/触控笔，`Canvas` 便于自绘标注框。不用 KivyMD 可减少打包依赖与失败面 |
| 打包 | **Buildozer** + python-for-android | 官方推荐，`buildozer.spec` 一条配置即可产出 APK；GitHub Actions 有成熟实践 |
| 数据库 | **SQLite**（Python 内置 `sqlite3`） | 零依赖、单文件、支持外键级联删除，满足"删除图片同步删除识别结果/标注/笔记" |
| 图片处理 | **Pillow**（缩略图、裁剪）+ **numpy**（手写/打印启发式） | 均为 p4a 官方 recipe，可离线打包 |
| OCR | **可插拔后端**：`NullBackend`（手动录入）+ `TesseractBackend`（pytesseract） | 详见第 4 节。引擎缺失时自动降级，不影响其它功能 |
| 手写/打印区分 | 图像统计**启发式 + 人工校正** | 离线且轻量；明确不承诺准确率（见第 4 节） |
| CI/CD | **GitHub Actions**（ubuntu-22.04） | 自动构建 APK artifact，打 tag 时生成 Release |

**为什么不做纯 WebView/H5 或 Flutter？** 需求限定用 Python 制作，且要求离线 + 触控框选 + 本地文件与数据库，Kivy 是 Python 侧唯一能在 APK 内自成一体、无需后端服务的成熟选择。

---

## 2. Android 兼容性风险（务必先读）

| 风险 | 影响 | 本项目处理 |
|---|---|---|
| **中文字体**：Kivy 默认 Roboto 不含中文字形，直接跑会显示方块 | 界面中文全部变方块 | [theme.py](file:///workspace/image-note-app/src/ui/theme.py) 自动查找系统 CJK 字体并"顶替" Roboto 注册；找不到时可放字体到 `assets/fonts/` |
| **OCR 引擎不随 APK 打包**：Tesseract 需交叉编译 Android 二进制，p4a 无官方 recipe | APK 内默认无文字识别 | 默认降级为"手动录入"；Termux 方案里用 `pkg install tesseract` 获得完整离线 OCR（见第 4 节） |
| **Android 11+ 分区存储**：应用不能随意读写共享存储 | 无法直接选外部图片/写入相册 | 图片**复制进应用私有目录**；读取相册用系统文件选择器 + `READ_MEDIA_IMAGES` 权限；备份导出到 `Android/data/<包名>/files/backup`（无需额外权限即可被文件管理器访问） |
| **Buildozer 首次构建耗时且依赖系统库** | CI 容易因缺 `libtinfo5` 等失败 | workflow 固定 `ubuntu-22.04`（含 `libtinfo5`），并缓存 `~/.buildozer` |
| **权限声明与 targetSdk** | Android 13+ 需要 `READ_MEDIA_IMAGES` | `buildozer.spec` 同时声明新旧权限 |
| **横屏/软键盘遮挡输入框** | 笔记输入被键盘挡住 | `Window.softinput_mode = below_target` |
| **APK 与 Termux 数据目录不同** | 两套环境数据不互通 | 提供"备份导出 zip"功能并在第 6 节给出迁移建议 |
| **大图内存** | 超大图可能 OOM | 生成并优先加载缩略图；标注画布只加载原图纹理 |

> 结论：**除"APK 内离线 OCR"这一项外，其余需求在 APK 内均可完整实现。** OCR 在 APK 内默认降级为手动录入，完整离线 OCR 在 Termux 方案中提供。

---

## 3. 目录结构

```
image-note-app/                     # 解压后即 GitHub 仓库根目录
├── .github/
│   └── workflows/
│       └── build-apk.yml           # GitHub Actions：自动构建 APK
├── .gitignore
├── buildozer.spec                  # Buildozer 打包配置（产出 APK）
├── requirements.txt                # 桌面 / Termux 运行依赖
├── main.py                         # 应用入口
├── LICENSE
├── README.md                       # 本文件
├── assets/
│   ├── README.txt                  # 可选：放置中文字体
│   └── wallpapers/                 # 内置默认壁纸（随 APK 打包）
│       ├── cafe_warm.jpg           # 暖橘咖啡（默认，配套暖色系）
│       ├── cafe_night.jpg          # 雪夜蓝调
│       ├── cafe_soft.jpg           # 柔焦奶白（浅色主题）
│       ├── cafe_window.jpg         # 橱窗霓虹
│       └── cafe_street.jpg         # 落雪街角
├── scripts/
│   ├── download_ocr_assets.sh      # 可选：OCR 资源 / 字体获取说明
│   └── package_zip.sh              # 本地打包 zip 命令
├── src/
│   ├── __init__.py
│   ├── config.py                   # 路径 / 学科 / 常量
│   ├── db.py                       # SQLite 数据访问层
│   ├── importer.py                 # 图片导入 + 缩略图
│   ├── backup.py                   # 备份导出 / 恢复
│   ├── android_utils.py            # 权限申请、外部目录
│   ├── appearance.py               # 外观设置持久化（壁纸 / 配色 / 遮罩）
│   ├── ocr/
│   │   ├── __init__.py
│   │   ├── base.py                 # OCR 后端接口 + Null/Tesseract 实现
│   │   ├── registry.py             # 后端选择（自动降级）
│   │   └── handwriting.py          # 手写 / 打印启发式判别
│   └── ui/
│       ├── __init__.py
│       ├── theme.py                # 中文字体 + 多套配色方案
│       ├── widgets.py              # 通用控件（主题化按钮 / 下拉选项）
│       ├── wallpaper.py            # 壁纸系统（内置 + 自定义 + 绘制层）
│       ├── appearance_panel.py     # 外观设置面板（壁纸 / 配色 / 遮罩）
│       ├── canvas.py               # 标注画布（框选/移动/缩放/删除）
│       ├── notes.py                # 侧边笔记栏（编辑/删除/收起/展开）
│       ├── library.py              # 图片库（上传/筛选/搜索/外观入口）
│       └── viewer.py               # 查看页（标注 + 笔记 + OCR）
└── termux/
    ├── install.sh                  # Termux 一键安装
    └── run.sh                      # Termux 启动
```

---

## 3.5 壁纸与外观（v1.1 新增）

### 功能

图片库页面左侧抽屉顶部新增 **🎨 外观** 按钮，打开「外观设置」面板：

| 项 | 说明 |
|---|---|
| **壁纸** | 5 张内置默认壁纸缩略图，点击即切换；自定义壁纸排在后面 |
| **从相册添加** | 调系统文件选择器（SAF）选一张自己的图作为壁纸，复制进应用私有目录 |
| **配色** | 默认「跟随壁纸」，也可单独指定某套配色 |
| **遮罩** | 滑块调节壁纸上的压暗程度（0~90%），保证前景文字始终清晰 |
| **柔化背景** | 对壁纸做高斯模糊，进一步提升文字对比度 |
| **恢复默认** | 一键回到默认壁纸 + 跟随配色 |

### 内置壁纸与配套配色

配色取自默认壁纸的取色（橙发、奶油大衣、红砖墙、暖黄霓虹、窗外冷蓝雪景），
每张壁纸绑定一套配色，切换壁纸时**自动同步**界面强调色、面板色与文字色：

| 壁纸 | 配色 | 底色 | 强调色 | 遮罩 |
|---|---|---|---|---|
| 暖橘咖啡（默认） | cafe_warm | 暖黑棕 | 暖橙 | 55% |
| 雪夜蓝调 | cafe_night | 冷夜蓝 | 冰蓝 | 58% |
| 柔焦奶白 | cafe_soft | 奶白 | 赭橙 | 30% |
| 橱窗霓虹 | cafe_window | 暖褐黑 | 金黄 | 60% |
| 落雪街角 | cafe_street | 青灰蓝 | 雾蓝 | 56% |

### 实现要点

- **渲染**：`ui/wallpaper.py` 的 `WallpaperLayer` 铺在界面最底层，按 cover 方式等比铺满并居中裁切，
  其上叠一层可调透明度的遮罩。面板使用半透明底色，透出壁纸形成毛玻璃质感。
- **自定义壁纸**：从 SAF 选中的图会被**复制**到 `wallpapers/`（而非引用原路径），
  避免用户移动文件导致壁纸丢失；主色从图片中提取作为强调色，界面与壁纸自动同色系。
- **持久化**：壁纸 id / 配色 / 遮罩 / 柔化开关写入 SQLite 的 `settings` 表，
  随备份 zip 一起迁移；自定义壁纸文件在应用私有目录，备份时一并导出。
- **切换代价**：控件在创建时读取颜色，配色切换后需重建界面；
  `main.py` 的 `ImageNoteApp.rebuild_screens()` 负责重建，并保留当前页面、
  正在查看的图片与图片库的筛选条件。

---

## 4. OCR 能力与限制（重要，切勿误解）

### 4.1 方案
- OCR 采用**可插拔后端**：`get_backend()` 依次探测，返回第一个可用后端，最差回退 `NullBackend`（不识别、手动录入）。
- 后端 `TesseractBackend` 通过 `pytesseract` 调用系统 `tesseract` 可执行文件，**完全离线**。

### 4.2 离线 / 打包能力对照

| 运行方式 | 能否离线 OCR | 能否打包进 APK | 说明 |
|---|---|---|---|
| **APK（Buildozer）** | ❌ 默认不具备 | — | Tesseract 需交叉编译 Android 二进制，p4a 无官方 recipe，成本高、体积大，本项目**默认不打包**；无引擎时自动降级为手动录入 |
| **Termux** | ✅ 支持 | 不适用（本机安装） | `pkg install tesseract tesseract-lang` 后即可离线识别中英文 |
| 桌面调试 | ✅ 支持 | 不适用 | `sudo apt-get install tesseract-ocr tesseract-ocr-chi-sim` |

> **APK 中 OCR 受限的替代实现：见 Termux 方案（`termux/install.sh` 已自动安装 Tesseract 中文语言包）。**

### 4.3 手写 vs 打印文字
- 本项目的"手写/打印区分"是**图像统计启发式**（笔画粗细波动、字高一致性、行基线整齐度、倾斜波动），输出一个 **0~1 的"偏手写"分值**及中文标签（偏手写/偏打印/不确定），见 [handwriting.py](file:///workspace/image-note-app/src/ocr/handwriting.py)。
- **它不是训练过的手写识别模型，准确率无法保证。** 因此采用需求要求的"**自动分类 + 人工校正**"：
  - 框选区域后自动给出一个初始标签写在框上；
  - 识别文本一律可在弹窗中**人工编辑校正**并保存。
- **明确限制：不承诺能可靠区分手写与打印文字，也不承诺手写内容的识别准确率。** 该分值仅作参考。

---

## 5. GitHub Actions 构建 APK 方案

### 触发方式
- `push` 到 `main` / `master` 分支：自动构建。
- 手动触发：仓库 **Actions** 页 → 选中 **Build Android APK** → **Run workflow**。
- 发布 Release：打 tag 并创建 Release 时，除 artifact 外还会把 APK **附加到 Release**。

### workflow 做了什么
1. `ubuntu-22.04` + Python 3.11；
2. 安装系统依赖（openjdk-17、autoconf、cmake、`libtinfo5` 等）；
3. `pip install buildozer cython==0.29.36`；
4. 缓存 `~/.buildozer` 与 `.buildozer`（加速二次构建）；
5. `buildozer -v android debug` 产出 `bin/*.apk`；
6. 上传 artifact `imagenotes-debug-apk`；打 tag 时附加到 Release。

### 查看日志 / 下载 artifact
- 日志：**Actions → 对应运行 → build-apk → 各步骤**。构建失败时看 `Build debug APK` 步骤尾部错误。
- artifact：一次成功运行页面底部的 **Artifacts → imagenotes-debug-apk**（zip 内含 `*.apk`）。

### 常见失败原因
| 现象 | 原因 | 处理 |
|---|---|---|
| 找不到 `libtinfo5` | 用了 ubuntu-24.04 | 本 workflow 已固定 22.04 |
| Android SDK 许可未接受 | 首次构建 | `buildozer.spec` 已设 `android.accept_sdk_license = True` |
| 下载 NDK/SDK 超时 | 网络抖动 | 重跑一次；已启用缓存 |
| 首次构建超过 6 小时被取消 | 需编译 Python/Cython 依赖 | 已启用缓存；失败可重跑（缓存命中后很快） |
| `requirements` 里的包编译失败 | recipe 不兼容 | 本项目仅用官方 recipe（kivy/pillow/numpy）|

> 若 Actions 长期无法出包，直接采用 **Termux 方案**（第 7 节），功能完全可用（且 OCR 更强）。

---

## 6. 数据目录与备份 / 迁移

| 环境 | 数据目录 | 图片目录 | 数据库 |
|---|---|---|---|
| **APK** | 应用私有目录 `/data/data/org.imagenotes.imagenotes/files/image_notes/` | `…/image_notes/images/` | `…/image_notes/imagenotes.db` |
| **Termux** | `$HOME/.local/share/image_notes/` | `…/image_notes/images/` | `…/image_notes/imagenotes.db` |
| 桌面 | `~/.local/share/image_notes/`（可用 `IMAGENOTES_DATA_DIR` 覆盖） | 同上 | 同上 |

> **两套环境的数据目录互不相同，不能直接共用。** 迁移方式：
> 1. 在来源端点击**「备份」**按钮导出 `imagenotes_backup_*.zip`（含 `imagenotes.db` + `images/`）。
> 2. 在目标端点击**「恢复」**按钮，用系统文件选择器选中该 zip，程序会**先关闭数据库、再覆盖文件、最后重新打开**，完成后自动刷新列表。
>
> **导出到用户可见位置（SAF）：**
> - 点击「备份」后，应用会**弹出 Android 系统文件选择器**（Storage Access Framework，`ACTION_CREATE_DOCUMENT`），由你选择保存位置（下载 / 文档 / 网盘等），文件会写入你指定的位置。
> - **为什么用系统选择器？** Android 11+（API 30）起启用**分区存储**，普通应用**无法任意读写共享存储**（`/sdcard`、相册等），也无法直接申请 `WRITE_EXTERNAL_STORAGE` 权限。官方的合规做法就是 SAF：由用户主动选择位置，系统只授予该文件 URI 的临时读写权限，因此无需任何存储权限即可把备份导出到用户可见目录。
> - **兜底路径**：若系统选择器不可用（例如非安卓平台或极端机型），备份会落到应用外部私有目录
>   `Android/data/org.imagenotes.imagenotes/files/backup/`，该目录**无需额外权限**即可被文件管理器 / USB 取出（无需 root）。
> - **桌面 / Termux**：备份直接写入数据目录下的 `backup/`，控制台会打印完整路径。

---

## 7. 三种运行方式与对比

### 7.1 桌面调试（开发用）
```bash
pip install -r requirements.txt
python main.py
```

### 7.2 构建 APK（主交付）
**本地构建：**
```bash
# 需要 Linux + OpenJDK 17
pip install buildozer "cython==0.29.36"
sudo apt-get install -y git zip unzip openjdk-17-jdk autoconf libtool pkg-config \
    zlib1g-dev libncurses5-dev libncursesw5-dev libtinfo5 cmake libffi-dev libssl-dev
buildozer android debug            # 产物在 bin/*.apk
buildozer android debug deploy run # 直接安装到已连接设备
```

**用 GitHub Actions 构建（推荐，无需本地环境）：**
```bash
# 1) 本地打包 zip（在仓库根目录执行）
bash scripts/package_zip.sh
# 2) 上传：GitHub 新建仓库 → 上传并解压后的全部文件（保持 .github/ 等目录结构）
# 3) 等待 Actions 完成 → 下载 artifact 中的 APK
# 4) 传到平板安装（需允许"未知来源"）
```

### 7.3 Termux 本地运行（备选）
```bash
# 在平板的 Termux 中：
git clone <你的仓库地址> image-note-app   # 或把 zip 解压到本地
cd image-note-app
bash termux/install.sh      # 安装 Kivy/Pillow/numpy/Tesseract+中文包
# 图形显示二选一：
#   推荐：安装并打开 Termux:X11 应用
#   或： pkg install -y tigervnc xfce4 && vncserver -localhost :1  然后 VNC 客户端连 127.0.0.1:5901
bash termux/run.sh
```

### 7.4 方案对比与推荐

| 维度 | APK（GitHub Actions 构建） | Termux 本地运行 |
|---|---|---|
| 安装难度 | 低（装 APK 即用） | 中（需装 Termux + X11/VNC，跑安装脚本） |
| 离线能力 | 完全离线 | 完全离线 |
| **OCR 支持** | ❌ 默认无（手动录入） | ✅ 完整离线 OCR（Tesseract 中英文） |
| 数据存储 | 应用私有目录 | `$HOME/.local/share`（可直接访问） |
| 性能 | 好（原生集成） | 一般（Kivy 在 Termux 走 SDL2/X11，图形性能略低） |
| 可维护性 | 改代码需重新构建 APK | 改代码重启即生效，迭代快 |
| 触控/触控笔 | 原生支持 | 依赖 Termux:X11/VNC，体验略逊 |

> **推荐**：日常整理题库用 **APK**（安装简单、体验好）；**需要离线 OCR 识别文字时用 Termux**。两者用"备份 zip"互通数据。

---

## 8. 实现步骤（本项目已完成的顺序）

1. 路径与配置：`config.py` 解决 APK/Termux 数据目录差异，学科列表可扩展。
2. 数据层：`db.py` 建 `images/regions/notes` 三表，外键级联 → 删图片即删标注与笔记。
3. 图片导入：`importer.py` 复制进私有目录 + 生成缩略图。
4. OCR 抽象：`ocr/base.py`、`registry.py`（自动降级）、`handwriting.py`（手写启发式）。
5. 标注画布：`ui/canvas.py` 归一化坐标、框选/移动/缩放/删除。
6. 侧边笔记：`ui/notes.py` 每条标注一个笔记栏，支持编辑/删除/收起/展开；面板整体可收起为窄条。
7. 图片库：`ui/library.py` 学科筛选 + 标题/识别文字搜索 + 上传。
8. 查看页：`ui/viewer.py` 组装画布 + 笔记栏 + OCR + 元信息编辑。
9. 打包与 CI：`buildozer.spec`、`.github/workflows/build-apk.yml`、`termux/*`、`scripts/*`。

---

## 9. 验收对照

| 验收项 | 实现位置 |
|---|---|
| zip 目录完整，可直接作为仓库根 | 第 3 节结构 + `scripts/package_zip.sh` |
| Actions 构建 APK 并下载 artifact | `.github/workflows/build-apk.yml` |
| 平板安装 APK 并启动 / 或用 Termux 启动 | 第 7 节 |
| 触控上传图片、预览、查看识别结果 | [library.py](file:///workspace/image-note-app/src/ui/library.py)、[viewer.py](file:///workspace/image-note-app/src/ui/viewer.py) |
| 手势/触控笔框选并生成多个关联笔记栏 | [canvas.py](file:///workspace/image-note-app/src/ui/canvas.py)、[notes.py](file:///workspace/image-note-app/src/ui/notes.py) |
| 笔记栏可编辑/删除/收起/展开 | [notes.py](file:///workspace/image-note-app/src/ui/notes.py) |
| 按数学/政治/历史/生物筛选 | [config.py](file:///workspace/image-note-app/src/config.py) + library 学科栏 |
| 重启后图片/标注/笔记仍在 | SQLite 持久化 + [db.py](file:///workspace/image-note-app/src/db.py) |
| 横屏可用，笔记栏收起不遮挡 | `buildozer.spec: orientation = landscape` + 笔记栏整体收起 |
| 删除图片同步删除标注与笔记 | `db.py` 外键 `ON DELETE CASCADE` |

---

## 10. 已知限制

- **APK 内无离线 OCR**（原因与替代见第 4 节）。
- 手写/打印判别为启发式，**不保证准确**，需人工校正。
- 图片在导入时被**复制**到应用私有目录，会占用额外空间（原图请自行保留）。
- 首次 Buildozer 构建慢、易受网络影响；已用缓存与固定 runner 缓解。

## 11. 许可

MIT，见 [LICENSE](file:///workspace/image-note-app/LICENSE)。
