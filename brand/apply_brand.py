#!/usr/bin/env python3
"""Apply the 5pd branding to a RustDesk checkout before building.

Run from the repository root after the submodules are checked out:
    python3 brand/apply_brand.py

Every edit is an exact text replacement that must match once; if upstream
changes the matched text, the script stops with an error instead of
building an unbranded app.
"""
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BRAND = ROOT / "brand"
CFG = json.loads((BRAND / "brand.json").read_text(encoding="utf-8"))


def patch(rel, old, new, count=1):
    path = ROOT / rel
    text = path.read_bytes().decode("utf-8")
    if "\r\n" in text:
        old, new = old.replace("\n", "\r\n"), new.replace("\n", "\r\n")
    found = text.count(old)
    if found != count:
        sys.exit(f"[brand] {rel}: expected {count} match(es), found {found}:\n{old}")
    path.write_bytes(text.replace(old, new).encode("utf-8"))
    print(f"[brand] patched {rel}")


def copy(src, dst):
    (ROOT / dst).parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(BRAND / "assets" / src, ROOT / dst)
    print(f"[brand] copied {src} -> {dst}")


app = CFG["app_name"]
display = CFG["display_name"]
server = CFG["server"]
key = CFG["key"]
bundle_id = CFG["mac_bundle_id"]

# Server, key and internal app name (hbb_common submodule).
patch(
    "libs/hbb_common/src/config.rs",
    'pub const RENDEZVOUS_SERVERS: &[&str] = &["rs-ny.rustdesk.com"];',
    f'pub const RENDEZVOUS_SERVERS: &[&str] = &["{server}"];',
)
patch(
    "libs/hbb_common/src/config.rs",
    'pub const RS_PUB_KEY: &str = "OeVuKk5nlHiXp+APNn0Y3pC1Iwpwn44JGqrQCsWqmBw=";',
    f'pub const RS_PUB_KEY: &str = "{key}";',
)
patch(
    "libs/hbb_common/src/config.rs",
    'pub static ref APP_NAME: RwLock<String> = RwLock::new("RustDesk".to_owned());',
    f'pub static ref APP_NAME: RwLock<String> = RwLock::new("{app}".to_owned());',
)

# Display name in translated UI text ("RustDesk" inside strings).
patch(
    "src/lang.rs",
    '                if !app_name.contains("RustDesk") {\n'
    '                    s = s.replace("RustDesk", &app_name);',
    '                if !app_name.contains("RustDesk") {\n'
    f'                    s = s.replace("RustDesk", "{display}");',
)

# Display name in window titles.
patch(
    "flutter/lib/common.dart",
    "String getWindowName({WindowType? overrideType}) {\n  final name = bind.mainGetAppNameSync();",
    f"String getWindowName({{WindowType? overrideType}}) {{\n  final name = '{display}';",
)
patch(
    "flutter/lib/main.dart",
    "              : bind.mainGetAppNameSync(),",
    f"              : '{display}',",
)

# macOS bundle: /Applications/<app>.app/Contents/MacOS/<app> is what the app expects.
patch(
    "flutter/macos/Runner/Configs/AppInfo.xcconfig",
    "PRODUCT_NAME = RustDesk",
    f"PRODUCT_NAME = {app}",
)
patch(
    "flutter/macos/Runner/Configs/AppInfo.xcconfig",
    "PRODUCT_BUNDLE_IDENTIFIER = com.carriez.flutterHbb",
    f"PRODUCT_BUNDLE_IDENTIFIER = {bundle_id}",
)
# The Runner target overrides the xcconfig value, so this is the one that ends up in the app.
patch(
    "flutter/macos/Runner.xcodeproj/project.pbxproj",
    "PRODUCT_BUNDLE_IDENTIFIER = com.carriez.rustdesk;",
    f"PRODUCT_BUNDLE_IDENTIFIER = {bundle_id};",
    count=3,
)
patch(
    "flutter/macos/Runner/Info.plist",
    "<string>com.carriez.rustdesk</string>",
    f"<string>{bundle_id}</string>",
)
patch("build.py", "Build/Products/Release/RustDesk.app", f"Build/Products/Release/{app}.app", count=2)
patch("build.py", "--icon RustDesk.app 200 190 --hide-extension RustDesk.app",
      f"--icon {app}.app 200 190 --hide-extension {app}.app")

# Icons.
for name in ("icon.ico", "tray-icon.ico", "icon.png", "mac-icon.png",
             "32x32.png", "64x64.png", "128x128.png"):
    copy(name, f"res/{name}")
copy("256x256.png", "res/128x128@2x.png")
copy("icon.ico", "flutter/windows/runner/resources/app_icon.ico")
copy("AppIcon.icns", "flutter/macos/Runner/AppIcon.icns")
copy("icon.png", "flutter/assets/icon.png")
copy("icon.ico", "flutter/assets/icon.ico")

print("[brand] done")
