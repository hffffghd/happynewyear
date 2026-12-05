[app]

title = Beilia vs Nailong
package.name = happynewyear
package.domain = org.mobile

source.dir = .
source.include_exts = py,png,jpg,ttf,json

version = 1.0
icon.filename = %(source.dir)s/icon.png

# pygame 2.1.3：C 源码与 Python 3.11 兼容性较好
requirements = python3,pygame==2.1.3

orientation = landscape
fullscreen = 1

# ===== p4a 要求 NDK >= 25，用 25b =====
android.api = 30
android.minapi = 21
android.ndk = 25b
android.build_tools.version = 30.0.3
android.accept_sdk_license = True

android.archs = arm64-v8a
android.permissions = INTERNET
log_level = 2
