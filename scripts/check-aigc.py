#!/usr/bin/env python3
"""AIGC 水印门禁（DEV-RULES §6.1 / §6.2）。

用途：拦截任何"AI 生成 / AIGC"类噪声标记进入仓库，包括
  1. Markdown/YAML 头部的 AIGC 元数据块（AIGC: / ContentProducer / ProduceID / ...）
  2. 文末 AI 免责注脚（"内容由 … AI 生成，仅供参考" 的各类变体）
  3. PNG/JPEG 内嵌的 AIGC 文本元数据（iTXt / tEXt / zTXt / XMP）

自指注意：本文件自身会被扫描。描述被检出的字面量时必须打断连续性
（如写 "内容由 … AI 生成" 而非连续四字），否则门禁会拦住自己的说明文字。

不拦截：真实业务字段（如商品表的 `is_ai_generated` 布尔列、接口返回字段），
按 §6.1 "正文中真实存在的业务描述不属于水印，必须保留"。

退出码：
  0 通过
  1 发现违规
  2 环境异常（git 不可用等）

用法：
  python scripts/check-aigc.py            # 扫描全部 Git 跟踪文件
  python scripts/check-aigc.py --staged   # 仅扫描已暂存文件（pre-commit 用）
"""

from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
import unicodedata

# ---------------------------------------------------------------------------
# 规则定义
# ---------------------------------------------------------------------------

# 文本水印：逐行匹配。注意 ^ 锚定 YAML 顶层键，避免误伤 `is_ai_generated`
TEXT_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"^\s*AIGC:\s*$"), "AIGC YAML 元数据块头"),
    (re.compile(r"^\s*ContentProducer:\s*\S"), "ContentProducer 元数据"),
    (re.compile(r"^\s*ProduceID:\s*\S"), "ProduceID 元数据"),
    (re.compile(r"^\s*ContentPropagator:\s*\S"), "ContentPropagator 元数据"),
    (re.compile(r"^\s*PropagateID:\s*\S"), "PropagateID 元数据"),
    (re.compile(r"内容由\s*AI\s*生成"), "AI 免责注脚"),
    (re.compile(r"^\s*ai_generated:\s*(true|false|\"|')", re.I), "ai_generated YAML 键"),
    (re.compile(r"Created\s+with\s+(AI|Claude|GPT|Midjourney|Stable\s*Diffusion)", re.I), "AI 工具署名"),
    (re.compile(r"Generated\s+by\s+(AI|Claude|GPT|Midjourney|Stable\s*Diffusion)", re.I), "AI 工具署名"),
]

# 需要扫描的文本扩展名
TEXT_EXTS = {
    ".md", ".markdown", ".txt", ".rst",
    ".py", ".ts", ".tsx", ".js", ".mjs", ".cjs", ".vue",
    ".json", ".yml", ".yaml", ".toml", ".ini", ".cfg",
    ".html", ".htm", ".css", ".scss", ".sql",
    ".sh", ".ps1", ".bat", ".dockerfile",
}

# 图片扩展名 → 是否需做二进制元数据扫描
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp"}

# 目录排除（前缀匹配，相对仓库根，统一小写 + 正斜杠）
EXCLUDE_PREFIXES = (
    "node_modules/",
    ".git/",
    "temp/",
    "dist/",
    "build/",
    ".venv/",
    "venv/",
    "__pycache__/",
    ".mypy_cache/",
    ".ruff_cache/",
    ".pytest_cache/",
    "uploads/",
)

# PNG 文本类 chunk 类型
PNG_TEXT_CHUNKS = (b"iTXt", b"tEXt", b"zTXt")


def find_git() -> str:
    """定位 git 可执行文件，兼容本地 Windows 未加入 PATH 的情况。"""
    git = shutil.which("git")
    if git:
        return git
    for candidate in (
        r"D:\Program Files\Git\cmd\git.exe",
        r"C:\Program Files\Git\cmd\git.exe",
        r"C:\Program Files (x86)\Git\cmd\git.exe",
    ):
        try:
            with open(candidate, "rb"):
                return candidate
        except OSError:
            continue
    print("[check-aigc] ERROR: 未找到 git 可执行文件，无法列出待检查文件", file=sys.stderr)
    sys.exit(2)


def list_tracked_files(git: str, staged_only: bool) -> list[str]:
    """返回仓库相对路径列表（正斜杠）。"""
    args = [git, "diff", "--cached", "--name-only", "--diff-filter=ACMR", "-z"] if staged_only else [
        git, "ls-files", "-z"
    ]
    proc = subprocess.run(args, capture_output=True)  # noqa: S603
    if proc.returncode != 0:
        print(f"[check-aigc] ERROR: git 列出文件失败: {proc.stderr.decode('utf-8', 'replace')}", file=sys.stderr)
        sys.exit(2)
    raw = proc.stdout.decode("utf-8", "replace")
    return [p for p in raw.split("\0") if p]


def is_excluded(path: str) -> bool:
    low = path.replace("\\", "/").lower()
    return any(low.startswith(p) or f"/{p}" in low for p in EXCLUDE_PREFIXES)


def scan_text(path: str) -> list[tuple[int, str, str]]:
    """返回 [(行号, 规则名, 行摘要)]。"""
    hits: list[tuple[int, str, str]] = []
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            for lineno, line in enumerate(fh, 1):
                # 只对前 30 行与后 10 行做区块级判断不重要，逐行匹配，成本可控
                for pattern, label in TEXT_PATTERNS:
                    if pattern.search(line):
                        hits.append((lineno, label, line.strip()[:120]))
                        break
    except OSError as exc:
        print(f"[check-aigc] WARN: 读取失败 {path}: {exc}", file=sys.stderr)
    return hits


def scan_image_metadata(path: str) -> list[str]:
    """扫描 PNG/JPEG 内嵌的 AIGC 文本元数据。"""
    findings: list[str] = []
    try:
        with open(path, "rb") as fh:
            data = fh.read()
    except OSError as exc:
        print(f"[check-aigc] WARN: 读取失败 {path}: {exc}", file=sys.stderr)
        return findings

    if not data.startswith(b"\x89PNG\r\n\x1a\n"):
        # 非 PNG（JPEG/WebP）：退化为整体字节包含判断
        if b"AIGC" in data:
            findings.append("二进制内嵌 AIGC 标记")
        return findings

    pos = 8
    length = len(data)
    while pos + 8 <= length:
        chunk_len = int.from_bytes(data[pos:pos + 4], "big")
        chunk_type = data[pos + 4:pos + 8]
        body_start = pos + 8
        body_end = body_start + chunk_len
        if body_end > length:
            break
        if chunk_type in PNG_TEXT_CHUNKS:
            body = data[body_start:body_end]
            if b"AIGC" in body or b"ContentProducer" in body or b"ProduceID" in body:
                findings.append(f"PNG {chunk_type.decode()} chunk 含 AIGC 元数据({chunk_len}字节)")
        if chunk_type == b"IEND":
            break
        pos = body_end + 4  # 跳过 CRC
    return findings


def main() -> int:
    parser = argparse.ArgumentParser(description="AIGC 水印门禁")
    parser.add_argument("--staged", action="store_true", help="仅检查已暂存文件")
    parser.add_argument("--quiet", action="store_true", help="通过时不打印统计")
    args = parser.parse_args()

    git = find_git()
    root_proc = subprocess.run([git, "rev-parse", "--show-toplevel"], capture_output=True)  # noqa: S603
    if root_proc.returncode != 0:
        print("[check-aigc] ERROR: 当前目录不是 git 仓库", file=sys.stderr)
        return 2
    repo_root = root_proc.stdout.decode("utf-8", "replace").strip()

    files = [f for f in list_tracked_files(git, args.staged) if not is_excluded(f)]

    violations: list[str] = []
    scanned_text = 0
    scanned_image = 0

    for rel in files:
        full = f"{repo_root}/{rel}"
        ext = "." + rel.rsplit(".", 1)[-1].lower() if "." in rel.rsplit("/", 1)[-1] else ""
        if ext in TEXT_EXTS:
            scanned_text += 1
            for lineno, label, snippet in scan_text(full):
                violations.append(f"{rel}:{lineno}  [{label}]  {snippet}")
        elif ext in IMAGE_EXTS:
            scanned_image += 1
            for note in scan_image_metadata(full):
                violations.append(f"{rel}  [{note}]")

    if violations:
        print("\n[check-aigc] FAILED: 发现 AIGC / AI 生成类水印（DEV-RULES §6.1 禁止）\n", file=sys.stderr)
        for v in violations:
            # 统一 NFC，避免不同编辑器保存形式差异导致日志混乱
            print("  " + unicodedata.normalize("NFC", v), file=sys.stderr)
        print(
            f"\n共 {len(violations)} 处。处置：删除 YAML 头部 AIGC 块与文末注脚；"
            "图片用文本 chunk 无损重建（只删文本 chunk，保留像素数据）。\n"
            "注意：业务字段 is_ai_generated 不受影响，无需删除。",
            file=sys.stderr,
        )
        return 1

    if not args.quiet:
        print(f"[check-aigc] PASS: 文本 {scanned_text} 个 / 图片 {scanned_image} 个，无 AIGC 水印")
    return 0


if __name__ == "__main__":
    sys.exit(main())
