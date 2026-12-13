#!/usr/bin/env python3
"""扫描知识库根目录下各主题的 META.md，生成 INDEX.md。

只读取 META.md 的 YAML 头信息，只写入 INDEX.md，不修改任何其它文件。
"""

import argparse
import datetime
import json
import os
import sys

LEVEL_RANK = {"认得": 1, "会说": 2, "能战": 3}
LEVEL_ORDER = {1: "认得", 2: "会说", 3: "能战"}
STALE_DAYS = 30


def parse_front_matter(text):
    lines = text.replace("\r\n", "\n").split("\n")
    if not lines or lines[0].strip() != "---":
        return {}
    data = {}
    current_list = None
    for raw in lines[1:]:
        if raw.strip() == "---":
            break
        if not raw.strip():
            continue
        stripped = raw.strip()
        if stripped.startswith("- ") and current_list is not None:
            data[current_list].append(stripped[2:].strip())
            continue
        if ":" in raw:
            key, _, value = raw.partition(":")
            key = key.strip()
            value = value.strip()
            if value:
                data[key] = value
                current_list = None
            else:
                data[key] = []
                current_list = key
    return data


def parse_date(value):
    if not value:
        return None
    for fmt in ("%Y-%m-%d", "%Y/%m/%d"):
        try:
            return datetime.datetime.strptime(value.strip(), fmt).date()
        except ValueError:
            continue
    return None


def collect(root):
    topics = []
    try:
        entries = sorted(os.scandir(root), key=lambda e: e.name)
    except OSError as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False))
        sys.exit(1)

    for entry in entries:
        if not entry.is_dir() or entry.name.startswith("."):
            continue
        meta_path = os.path.join(entry.path, "META.md")
        if not os.path.isfile(meta_path):
            continue
        try:
            with open(meta_path, "r", encoding="utf-8") as fh:
                data = parse_front_matter(fh.read())
        except OSError:
            data = {}
        topics.append({
            "dir": entry.name,
            "topic": data.get("topic") or entry.name,
            "mode": data.get("mode") or "knowledge",
            "level": data.get("level") if data.get("level") in LEVEL_RANK else "认得",
            "rounds": data.get("rounds") or "0",
            "last_review": data.get("last_review") or "",
            "self_rating": data.get("self_rating") or "",
            "conflict": data.get("conflict") or "",
            "weak_points": data.get("weak_points") if isinstance(data.get("weak_points"), list) else [],
        })
    return topics


def decorate(topics, today):
    for item in topics:
        reviewed = parse_date(item["last_review"])
        item["reviewed_date"] = reviewed
        item["days_since"] = (today - reviewed).days if reviewed else None
        if reviewed is None:
            item["status"] = "未复习"
        elif item["level"] == "认得":
            item["status"] = "高风险"
        elif item["days_since"] is not None and item["days_since"] > STALE_DAYS:
            item["status"] = f"待复习（{item['days_since']} 天）"
        else:
            item["status"] = "正常"
        item["weak_count"] = len(item["weak_points"])
    return topics


def render(topics, today):
    out = ["# 知识库索引", "",
           "> 本文件由 `scripts/build_index.py` 生成，手改会在下次生成时丢失。",
           f"> 生成时间：{today.isoformat()}", ""]

    if not topics:
        out += ["尚无主题。在根目录下新建一个含 `META.md` 的文件夹，或让 Drill and Distill 直接建档。", ""]
        return "\n".join(out)

    out += ["| 主题 | 模式 | 掌握度 | 上次复习 | 轮次 | 盲区 | 状态 |",
            "|---|---|---|---|---|---|---|"]
    for t in sorted(topics, key=lambda x: (LEVEL_RANK[x["level"]], -(x["days_since"] or 10 ** 6))):
        out.append("| {topic} | {mode} | {level} | {last} | {rounds} | {weak} | {status} |".format(
            topic=t["topic"], mode=t["mode"], level=t["level"],
            last=t["last_review"] or "—", rounds=t["rounds"],
            weak=t["weak_count"] or "—", status=t["status"]))

    risky = [t for t in topics if t["level"] != "能战" or t["status"].startswith("待复习")]
    risky.sort(key=lambda x: (LEVEL_RANK[x["level"]], -(x["days_since"] or 0)))
    out += ["", "## 优先复习", ""]
    if not risky:
        out.append("全部主题已达能战且未超期。")
    else:
        for idx, t in enumerate(risky[:3], 1):
            reason = t["status"] if t["status"] != "正常" else "停在" + t["level"]
            head = t["weak_points"][0] if t["weak_points"] else "无记录盲区"
            out.append(f"{idx}. **{t['topic']}** — {reason}；最近盲区：{head}")

    conflicts = [t for t in topics if t["conflict"]]
    if conflicts:
        out += ["", "## 自评冲突", ""]
        for t in conflicts:
            out.append(f"- {t['topic']}：{t['conflict']}")

    out.append("")
    return "\n".join(out)


def main():
    parser = argparse.ArgumentParser(description="生成知识库索引")
    parser.add_argument("--root", default=os.getcwd(), help="知识库根目录，默认当前目录")
    parser.add_argument("--output", default=None, help="索引输出路径，默认 <root>/INDEX.md")
    parser.add_argument("--dry-run", action="store_true", help="只输出结果，不写文件")
    args = parser.parse_args()

    root = os.path.abspath(args.root)
    if not os.path.isdir(root):
        print(json.dumps({"error": f"目录不存在：{root}"}, ensure_ascii=False))
        sys.exit(1)

    today = datetime.date.today()
    topics = decorate(collect(root), today)
    content = render(topics, today)

    result = {"root": root, "topics": len(topics),
              "names": [t["topic"] for t in topics]}
    if args.dry_run:
        result["content"] = content
    else:
        output = os.path.abspath(args.output or os.path.join(root, "INDEX.md"))
        with open(output, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(content)
        result["output"] = output
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
