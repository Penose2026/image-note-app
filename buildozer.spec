[app]

# 应用基本信息
title = ImageNote Dev
package.name = imagenotesdev
package.domain = org.imagenotes

# 源码目录（仓库根目录即源码目录）
source.dir = .
source.include_exts = py,png,jpg,jpeg,kv,atlas,json,txt,ttf,otf,ttc,md,so
# 不打包进 APK 的目录（保持体积精简）；assets/ 必须保留——内置壁纸与字体都在里面
source.exclude_dirs = .git,.github,scripts,termux,bin,.buildozer,__pycache__,data

version = 1.1.0

# 依赖：均为 python-for-android 官方 recipe，可离线打包
requirements = hostpython3==3.11.9,python3==3.11.9,kivy==2.3.0,pillow

# 图标（可选，取消注释并放入 PNG 即可）
# icon.filename = %(source.dir)s/assets/icon.png

orientation = landscape
fullscreen = 1

# 预设启动背景色（与「暖橘咖啡」主题底色一致，避免启动瞬间色差闪烁）
android.presplash_color = #17110E

# ------------------------------------------------------------------ Android
android.api = 33
android.build_tools = 33.0.2
android.minapi = 24
android.ndk = 25b
android.archs = arm64-v8a
android.signing.debug_store = /home/runner/work/image-note-app/image-note-app/ci/debug.keystore
android.signing.debug_store_pass = android
android.signing.debug_key_alias = androiddebugkey
android.signing.debug_key_pass = android

# 自动接受 SDK 许可（CI 必需）
android.accept_sdk_license = True
android.enable_androidx = True

# 运行时权限：读取相册图片
android.permissions = READ_MEDIA_IMAGES,READ_EXTERNAL_STORAGE,WRITE_EXTERNAL_STORAGE,MANAGE_EXTERNAL_STORAGE

# 允许 adb backup（便于导出私有目录数据，可选）
android.allow_backup = True

# 屏幕方向变化时保留 Activity（配合横屏使用）
android.adaptive_icon = False

[buildozer]
log_level = 2
warn_on_root = 1
