[app]

title = Beilia vs Nailong
package.name = happynewyear
package.domain = org.mobile
source.dir = .
source.include_exts = py,png,jpg,ttf,json
version = 1.0
icon.filename = %(source.dir)s/icon.png
requirements = python3,pygame
orientation = landscape
fullscreen = 1

# ===== 固定 SDK 版本，避免选到不稳定的 RC 版 =====
android.api = 33
android.minapi = 24
android.ndk = 25b
android.build_tools.version = 33.0.1
android.accept_sdk_license = True
android.archs = arm64-v8a
android.permissions = INTERNET
log_level = 2
android.skip_update = True
