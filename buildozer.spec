[app]

# 应用标题（手机桌面显示的名字）
title = Beilia vs Nailong

# 包名：只能用小写字母、数字、下划线
package.name = happynewyear
package.domain = org.mobile

# 源代码目录（本文件所在目录）
source.dir = .

# 打进 APK 的文件类型
source.include_exts = py,png,jpg,ttf,json

# 版本
version = 1.0

# 图标
icon.filename = %(source.dir)s/icon.png

# 依赖：只要 pygame（本游戏不用 kivy）
requirements = python3,pygame

# 屏幕方向：游戏是 640x480 (4:3)，用横屏
orientation = landscape

fullscreen = 1

# ===== Android SDK 版本 =====
android.api = 33
android.minapi = 24
android.ndk = 25b

# 固定 build-tools 版本，避免选到 38.0.0rc1 这种不存在的预览版
android.build_tools.version = 33.0.1
android.accept_sdk_license = True

# 架构：只打 arm64（现代手机主流，体积小）
android.archs = arm64-v8a

# 权限
android.permissions = INTERNET

# 日志级别
log_level = 2
