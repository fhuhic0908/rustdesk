#!/usr/bin/env python3
"""Generate .github/workflows/brand-build.yml from upstream flutter-build.yml.

Keeps only the Windows x64 and macOS jobs, turns off RustDesk's own signing
service, drops the MSI steps, and runs brand/apply_brand.py before each build.
Re-run after syncing with upstream:  python3 brand/make_workflow.py
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / ".github/workflows/flutter-build.yml"
DST = ROOT / ".github/workflows/brand-build.yml"
APP = "FivePDRemote"

lines = SRC.read_text(encoding="utf-8").splitlines()


def die(msg):
    sys.exit(f"[make_workflow] {msg}")


def index_of(pred, start=0):
    for i in range(start, len(lines)):
        if pred(lines[i]):
            return i
    die("pattern not found")


env_start = index_of(lambda l: l == "env:")
jobs_start = index_of(lambda l: l == "jobs:")
env_block = lines[env_start:jobs_start]
env_block = [
    '  SIGN_BASE_URL: "-2"' if l.startswith("  SIGN_BASE_URL:") else l for l in env_block
]

job_starts = [i for i in range(jobs_start + 1, len(lines)) if re.match(r"^  [A-Za-z0-9_-]+:$", lines[i])]


def job(name):
    for n, s in enumerate(job_starts):
        if lines[s] == f"  {name}:":
            end = job_starts[n + 1] if n + 1 < len(job_starts) else len(lines)
            block = lines[s:end]
            while block and (not block[-1].strip() or block[-1].lstrip().startswith("#")):
                block.pop()
            return block
    die(f"job {name} not found")


def split_steps(block):
    i = next(k for k, l in enumerate(block) if l == "    steps:")
    head, body = block[: i + 1], block[i + 1:]
    steps, cur = [], []
    for l in body:
        if l.startswith("      - name:") and cur:
            steps.append(cur)
            cur = []
        cur.append(l)
    if cur:
        steps.append(cur)
    return head, steps


def step_name(step):
    return step[0].split("- name:", 1)[1].strip()


def drop_needs(block):
    return [l for l in block if l.strip() != "needs: [validate-update-metadata-keys]"]


def drop_matrix_entry(block, marker):
    """Remove the `- { ... }` matrix entry containing marker."""
    out, i = [], 0
    while i < len(block):
        l = block[i]
        if l.strip() == "- {":
            j = i
            while block[j].strip() != "}":
                j += 1
            entry = block[i:j + 1]
            if any(marker in e for e in entry):
                i = j + 1
                continue
        out.append(l)
        i += 1
    return out


BRAND_STEP = [
    "      - name: Apply 5pd branding",
    "        shell: bash",
    "        run: python3 brand/apply_brand.py",
    "",
]

# Without an Apple certificate the bundle is left with a broken ad-hoc signature
# (files are added after Xcode signs it), which macOS reports as "damaged".
ADHOC_SIGN_STEP = [
    "      - name: Re-sign app ad-hoc (no Apple certificate)",
    "        if: env.UPLOAD_ARTIFACT == 'true' && env.MACOS_P12_BASE64 == null",
    "        run: |",
    f"          codesign --force --deep --sign - ./flutter/build/macos/Build/Products/Release/{APP}.app",
    f"          codesign --verify --deep --strict --verbose=2 ./flutter/build/macos/Build/Products/Release/{APP}.app",
    "",
]

ONLY_MAC_IF = "    if: ${{ !inputs.only-macos }}"

# --- bridge and topmost window helper
bridge = drop_needs(job("generate-bridge"))
topmost = drop_matrix_entry(drop_needs(job("build-RustDeskTempTopMostWindow")), "ARM64")

# --- Windows
win = drop_matrix_entry(job("build-for-windows-flutter"), "aarch64-pc-windows-msvc")
head, steps = split_steps(win)
drop = {
    "Add MSBuild to PATH", "Build MSI custom actions", "Sign MSI custom actions", "Build msi",
    "Build pre-built MSI template", "Verify embedded MSI custom action signatures",
    "Upload unsigned msi template", "Run the Rust tests",
}
new_steps = []
for s in steps:
    n = step_name(s)
    if n in drop:
        continue
    if n == "Build rustdesk":
        new_steps.append(BRAND_STEP)
    if n == "Build self-extracted executable":
        s = [l.replace("mv ./target/release/rustdesk-portable-packer.exe ./SignOutput/rustdesk-${{ env.VERSION }}-${{ matrix.job.arch }}.exe",
                       "cp ./target/release/rustdesk-portable-packer.exe ./SignOutput/5pd-remote-${{ env.VERSION }}-windows-x64-portable.exe\n"
                       "          mv ./target/release/rustdesk-portable-packer.exe ./SignOutput/5pd-remote-${{ env.VERSION }}-windows-x64-install.exe")
             for l in s]
    if n == "Publish Release":
        s = [l for l in s if "rustdesk-*.msi" not in l]
        s = [l.replace("./SignOutput/rustdesk-*.exe", "./SignOutput/5pd-remote-*.exe") for l in s]
    new_steps.append(s)
win = head + [l for s in new_steps for l in s]
win.insert(1, ONLY_MAC_IF)
topmost.insert(1, ONLY_MAC_IF)

# --- macOS
# Apple silicon runners never get assigned to this account; the Intel build runs on M-series Macs via Rosetta 2.
mac = drop_matrix_entry(job("build-for-macOS"), "aarch64-apple-darwin")
head, steps = split_steps(mac)
new_steps = []
for s in steps:
    n = step_name(s)
    if n in {"Run the Rust tests", "Run the Dart tests", "Test verified updates"}:
        continue
    if n == "Build rustdesk":
        new_steps.append(BRAND_STEP)
    if n == "create unsigned dmg":
        new_steps.append(ADHOC_SIGN_STEP)
    s = [l.replace("RustDesk.app", f"{APP}.app")
          .replace("/Contents/MacOS/RustDesk ", f"/Contents/MacOS/{APP} ") for l in s]
    if n == "Rename rustdesk":
        s.append('          mv "rustdesk-${VERSION}-${ARCH}.dmg" "5pd-remote-${VERSION}-macos-${ARCH}.dmg"')
    if n == "Publish DMG package":
        s = [l.replace("rustdesk*-${{ matrix.job.arch }}.dmg", "5pd-remote-*-macos-${{ matrix.job.arch }}.dmg")
             for l in s]
    if n == "Upload signed macOS DMG":
        continue
    new_steps.append(s)
mac = head + [l for s in new_steps for l in s]

header = [
    "# Generated by brand/make_workflow.py from flutter-build.yml. Do not edit by hand.",
    "name: Build 5pd Remote (Windows x64 + macOS)",
    "",
    "on:",
    "  workflow_dispatch:",
    "    inputs:",
    "      upload-artifact:",
    "        type: boolean",
    "        default: true",
    "      upload-tag:",
    "        type: string",
    '        default: "5pd-remote"',
    "      only-macos:",
    "        type: boolean",
    "        default: false",
    "      publish-update-metadata:",
    "        type: boolean",
    "        default: false",
    "",
    "permissions:",
    "  contents: write",
    "",
]
# Release builds upstream skip the vcpkg binary cache; reuse it here so each brand build
# does not recompile ffmpeg and friends from scratch.
def enable_vcpkg_cache(block):
    out = []
    for l in block:
        if l.strip() == "if: ${{ !inputs.upload-artifact }}" and out and "id: vcpkg-cache" in out[-1]:
            continue
        if l.strip() == "if: ${{ !inputs.upload-artifact && github.ref == 'refs/heads/master' }}":
            l = l.replace("!inputs.upload-artifact && ", "")
        out.append(l)
    return out


win, mac = enable_vcpkg_cache(win), enable_vcpkg_cache(mac)

out = header + env_block + ["jobs:"] + bridge + [""] + topmost + [""] + win + [""] + mac + [""]
DST.write_text("\n".join(out), encoding="utf-8")
print(f"[make_workflow] wrote {DST.relative_to(ROOT)} ({len(out)} lines)")
