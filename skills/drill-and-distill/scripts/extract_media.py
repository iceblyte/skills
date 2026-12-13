#!/usr/bin/env python3
"""从主题的 sources/ 中抽取图片，写入主题的 assets/ 目录。

支持 .docx（解包 word/media）、Markdown 图片引用、以及直接放置的图片文件。
PDF 内嵌图不自动抽取，只记降级提示。只读 sources/，只写 assets/，不删除任何文件。

--limit 在写入前生效：达到上限后不再落盘，超出部分只记入报告，不下写。
"""

import argparse
import json
import os
import re
import shutil
import sys
import zipfile

IMAGE_EXT = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".svg"}
MD_IMAGE_RE = re.compile(r"!\[[^\]]*\]\(([^)\s]+)")


def safe_stem(name):
    return re.sub(r"[^\w\-]+", "-", os.path.splitext(os.path.basename(name))[0]).strip("-") or "img"


def extract_docx(path, target_dir, stem, budget):
    items, warnings, skipped = [], [], 0
    try:
        with zipfile.ZipFile(path) as zf:
            media = [n for n in zf.namelist() if n.startswith("word/media/")]
            for idx, name in enumerate(media, 1):
                ext = os.path.splitext(name)[1].lower()
                if ext not in IMAGE_EXT:
                    continue
                if budget[0] <= 0:
                    skipped += 1
                    continue
                out = os.path.join(target_dir, f"{stem}-{idx}{ext}")
                with zf.open(name) as src, open(out, "wb") as fh:
                    shutil.copyfileobj(src, fh)
                budget[0] -= 1
                items.append(out)
    except (zipfile.BadZipFile, OSError) as exc:
        return items, [f"{os.path.basename(path)}：docx 解包失败（{exc}）"], skipped
    if not items and not skipped:
        warnings.append(f"{os.path.basename(path)}：未发现内嵌图片")
    return items, warnings, skipped


def pathlib_read(path):
    with open(path, "r", encoding="utf-8", errors="ignore") as fh:
        return fh.read()


def note_pdf(path):
    """PDF 内嵌图不自动抽取。

    通用做法是调用 pdfimages，但那会把整页截图一起摊出来，质量低、相关性差，
    还要额外引入外部依赖。这里只记一条降级提示，由使用者截图补到 assets/。
    """
    return [], [f"{os.path.basename(path)}：PDF 内嵌图未自动抽取，请截图补到 assets/ 并标注来源"]


def extract_markdown(path, target_dir, stem, budget):
    items, warnings, skipped = [], [], 0
    base = os.path.dirname(path)
    try:
        with open(path, "r", encoding="utf-8", errors="ignore") as fh:
            text = fh.read()
    except OSError as exc:
        return [], [f"{os.path.basename(path)}：读取失败（{exc}）"], 0
    seen = set()
    for idx, ref in enumerate(MD_IMAGE_RE.findall(text), 1):
        if ref.startswith(("http://", "https://", "data:")):
            warnings.append(f"{os.path.basename(path)}：远程图片 {ref[:60]} 未下载")
            continue
        candidate = os.path.normpath(os.path.join(base, ref.replace("\\", "/")))
        if candidate in seen:
            continue
        seen.add(candidate)
        if not os.path.isfile(candidate):
            warnings.append(f"{os.path.basename(path)}：引用的图片不存在（{ref}）")
            continue
        ext = os.path.splitext(candidate)[1].lower()
        if ext not in IMAGE_EXT:
            continue
        if budget[0] <= 0:
            skipped += 1
            continue
        out = os.path.join(target_dir, f"{stem}-{idx}{ext}")
        shutil.copyfile(candidate, out)
        budget[0] -= 1
        items.append(out)
    return items, warnings, skipped


def main():
    parser = argparse.ArgumentParser(description="抽取主题材料中的图片")
    parser.add_argument("--topic", required=True, help="主题目录（含 sources/）")
    parser.add_argument("--out", default=None, help="输出目录，默认 <topic>/assets")
    parser.add_argument("--limit", type=int, default=8, help="最多保留的图片数量，默认 8")
    parser.add_argument("--dry-run", action="store_true", help="只列出将抽取的内容，不落盘")
    args = parser.parse_args()

    topic = os.path.abspath(args.topic)
    sources = os.path.join(topic, "sources")
    if not os.path.isdir(sources):
        print(json.dumps({"error": f"未找到 sources 目录：{sources}"}, ensure_ascii=False))
        sys.exit(1)

    target_dir = os.path.abspath(args.out or os.path.join(topic, "assets"))
    budget = [max(args.limit, 0)]
    if not args.dry_run:
        os.makedirs(target_dir, exist_ok=True)

    kept, warnings, skipped_total, plan = [], [], 0, []
    for root_dir, dirs, files in os.walk(sources):
        dirs[:] = sorted(d for d in dirs if not d.startswith("."))
        for name in sorted(files):
            if name.startswith("."):
                continue
            path = os.path.join(root_dir, name)
            stem = safe_stem(path)
            ext = os.path.splitext(name)[1].lower()

            if args.dry_run:
                if ext == ".docx":
                    with zipfile.ZipFile(path) as zf:
                        count = len([n for n in zf.namelist() if n.startswith("word/media/")])
                    plan.append({"source": os.path.relpath(path, topic), "kind": "docx", "embedded": count})
                elif ext == ".pdf":
                    plan.append({"source": os.path.relpath(path, topic), "kind": "pdf",
                                 "auto_extract": False})
                elif ext in {".md", ".markdown"}:
                    try:
                        text = pathlib_read(path)
                    except OSError:
                        text = ""
                    local = [r for r in MD_IMAGE_RE.findall(text)
                             if not r.startswith(("http://", "https://", "data:"))]
                    plan.append({"source": os.path.relpath(path, topic), "kind": "markdown",
                                 "image_refs": local})
                elif ext in IMAGE_EXT:
                    plan.append({"source": os.path.relpath(path, topic), "kind": "image"})
                continue

            if ext == ".docx":
                items, warn, skipped = extract_docx(path, target_dir, stem, budget)
                kept.extend(os.path.relpath(i, topic) for i in items)
            elif ext == ".pdf":
                _, warn = note_pdf(path)
                skipped = 0
            elif ext in {".md", ".markdown"}:
                items, warn, skipped = extract_markdown(path, target_dir, stem, budget)
                kept.extend(os.path.relpath(i, topic) for i in items)
            elif ext in IMAGE_EXT:
                if budget[0] <= 0:
                    items, warn, skipped = [], [], 1
                else:
                    out = os.path.join(target_dir, f"{stem}{ext}")
                    shutil.copyfile(path, out)
                    budget[0] -= 1
                    items, warn, skipped = [out], [], 0
                    kept.append(os.path.relpath(out, topic))
            else:
                continue
            warnings.extend(warn)
            skipped_total += skipped

    if skipped_total:
        warnings.append(f"达到上限 {args.limit} 张，另有 {skipped_total} 张未落盘，按考点覆盖度自行取舍")

    if args.dry_run:
        print(json.dumps({"topic": topic, "plan": plan, "warnings": warnings}, ensure_ascii=False))
        return

    report = ["# 媒体清单", "",
              f"- 输出目录：{os.path.relpath(target_dir, topic)}",
              f"- 保留：{len(kept)} 张", f"- 上限：{args.limit}", ""]
    if kept:
        report += ["## 已抽取", ""] + [f"- `{p}`" for p in kept] + [""]
    if warnings:
        report += ["## 未抽取与降级", ""] + [f"- ⚠ {w}" for w in warnings] + [""]
    with open(os.path.join(target_dir, "媒体清单.md"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(report))

    print(json.dumps({"topic": topic, "kept": len(kept), "warnings": warnings},
                     ensure_ascii=False))


if __name__ == "__main__":
    main()
