"""把已审定的开题报告内容填入项目自带的 Word 模板。"""

import argparse
import json
import re
import unicodedata
from collections import Counter
from pathlib import Path
from xml.sax.saxutils import escape
from zipfile import ZipFile

TEMPLATE = Path(__file__).resolve().parents[1] / "references" / "开题报告" / "开题报告空白模板.docx"
PART = "word/document.xml"
PARAGRAPH = re.compile(r"<w:p(?=[\s>])[^>]*>.*?</w:p>", re.S)
RUN = re.compile(r"<w:r(?=[\s>])[^>]*>.*?</w:r>", re.S)
WORD_TEXT = re.compile(r"<w:t(?=[\s>])[^>]*>.*?</w:t>", re.S)
CITATION = re.compile(r"(\[\d+(?:[-,]\d+)*\])")
WEB_DATE = re.compile(r"(\[\d{4}-\d{2}-\d{2}\]\.)\s*(?=https?://)")


def cover_width(value):
    # 按模板的 16 磅文字估计行宽，最终以 Word 渲染为准。
    return sum(2 if unicodedata.east_asian_width(char) in "WF" else 1 for char in value)


def title_lines(title):
    if isinstance(title, list):
        lines = title
    elif cover_width(title) <= 26:
        lines = [title]
    else:
        cuts = [i for i in range(1, len(title)) if max(map(cover_width, (title[:i], title[i:]))) <= 26]
        if not cuts:
            raise ValueError("题目超出两行填写区，请调整题目长度或选用学校允许的其他封面。")
        end = min(cuts, key=lambda i: abs(cover_width(title[:i]) - cover_width(title[i:])))
        lines = [title[:end].rstrip(), title[end:].lstrip()]
    if not 1 <= len(lines) <= 2 or any(not line.strip() or cover_width(line) > 26 for line in lines):
        raise ValueError("封面题目填写一至两行，每行最多约 13 个全角字。")
    return (lines + [""])[:2]


def text_node(value):
    return f'<w:t xml:space="preserve">{escape(value)}</w:t>'


def no_break_hyphens(value):
    return '<w:noBreakHyphen/>'.join(map(text_node, value.split('-')))


def put_run(run, value):
    return WORD_TEXT.sub(lambda _: text_node(value), run, count=1)


def reference_paragraph(model, entry):
    if '[EB/OL]' not in entry:
        return put_run(model, entry)

    # 仅调整电子题录的对齐方式，保留母版缩进和编号。
    model = re.sub(r'(?=<w:(?:textAlignment\b|rPr>))', '<w:jc w:val="left"/>', model, count=1)
    date = WEB_DATE.search(entry)
    if date is None:
        return put_run(model, entry)

    # 保留西文词边界，用空格隔开题录、完整日期和网址。
    wrap = '<w:wordWrap/>'
    if '<w:wordWrap' in model:
        model = re.sub(r'<w:wordWrap\b[^>]*/>', wrap, model, count=1)
    else:
        model = model.replace('<w:spacing ', wrap + '<w:spacing ', 1)
    nodes = text_node(entry[:date.start()].rstrip() + ' ')
    nodes += no_break_hyphens(date[1]) + text_node(' ' + entry[date.end():])
    return WORD_TEXT.sub(lambda _: nodes, model, count=1)


def cited_numbers(marker):
    for part in marker[1:-1].split(","):
        start, sep, end = part.partition("-")
        yield from range(int(start), int(end if sep else start) + 1)


def numbered_items(group):
    return [f"（{i}）{text}" for i, text in enumerate(group["items"], 1)]


def character_count(text):
    return len(re.sub(r"\s+", "", text))


def validate_lengths(data):
    limits = data.get("length_limits", {})
    if not limits:
        return
    if ("2.1" in limits or "2.2" in limits) and (len(data["groups"]) != 2 or data.get("methods")):
        raise ValueError("当前母版任务与方法为两个小节，验证方法应填写在对应小节内。")
    sections = {"review": [CITATION.sub("", p) for p in data["review"]],
                "review_with_citations": data["review"], "overview": [data["overview"]],
                "references": ["".join(data["references"])]}
    for i, group in enumerate(data["groups"], 1):
        blocks = numbered_items(group)
        if "details_title" in group:
            blocks.append(f"（{len(blocks) + 1}）{group['details_title']}")
            blocks.extend("· " + text for text in group["details"])
        sections[f"2.{i}"] = blocks
    sections["body"] = ["".join(text for key in ("review", "overview")
                                  for text in sections[key])
                        + "".join(f"2.{i} {group['title']}" + "".join(sections[f"2.{i}"])
                                  for i, group in enumerate(data["groups"], 1))
                        + "".join(data.get("methods", []))]
    for section, allowed in limits.items():
        actual = sections[section]
        if len(actual) != len(allowed):
            raise ValueError(f"{section} 实有 {len(actual)} 段，母版预算规定 {len(allowed)} 段。")
        for i, (text, cap) in enumerate(zip(actual, allowed), 1):
            size = character_count(text)
            if size > cap:
                raise ValueError(f"{section} 第 {i} 段实有 {size} 字符，上限 {cap}。")


def validate_references(data):
    refs = data["references"]
    if "reference_counts" in data:
        target = {key: count for key, count in data["reference_counts"].items() if count}
        languages = data.get("reference_languages")
        if languages is None:
            languages = ["zh" if re.search(r"[一-鿿]", entry.split("[", 1)[0]) else "en" for entry in refs]
        elif len(languages) != len(refs):
            raise ValueError("reference_languages 必须与文末参考文献逐条对应。")
        counts = dict(Counter(languages))
        if counts != target:
            raise ValueError(f"参考文献实有 {len(refs)} 条 {counts}，对应母版要求 {sum(target.values())} 条 {target}。")
    seen = list(dict.fromkeys(number for line in data["review"] for marker in CITATION.findall(line)
                              for number in cited_numbers(marker)))
    if seen != list(range(1, len(refs) + 1)):
        raise ValueError("按正文首次引用顺序排列文献，并确保正文编号和文末条目一一对应。")


def fill(template_xml, data):
    first, second = title_lines(data["title"])
    cover = dict(zip(("学院名", "专业", "课题名称第一行", "课题名称第二行", "姓名", "学号", "起迄日期", "地点", "教师", "报告日期"), (
        data["college"], data["major"], first, second, data["student"], data["student_id"], data.get("period", ""),
        data.get("location", ""), data.get("advisor", ""), data.get("cover_date", "年  月  日"),
    )))
    validate_references(data)
    validate_lengths(data)
    refs = data["references"]
    paras = PARAGRAPH.findall(template_xml)
    def find(marker):
        return next(p for p in paras if marker in p)

    model_review = find("〔第一段：背景与实际问题，约292字〕")
    normal, superscript = RUN.findall(model_review)
    model_ref = find("〔按正文首次引用顺序填写，共18条，中文14条、英文4条〕")
    model_heading = find("2.1 功能分组一")
    model_item = find("〔描述设备或用户能做什么〕")
    model_method = find("〔说明验证方法及预期判定条件〕")
    def para(model, text):
        return model.replace(RUN.search(model)[0], put_run(RUN.search(model)[0], text), 1)

    def review_para(text):
        body = "".join(WORD_TEXT.sub(lambda _: no_break_hyphens(piece), superscript, count=1)
                       if CITATION.fullmatch(piece) else put_run(normal, piece)
                       for piece in CITATION.split(text) if piece)
        return model_review.replace(normal + superscript, body, 1)

    features = []
    for i, group in enumerate(data["groups"], 1):
        features.append(para(model_heading, f"2.{i} {group['title']}"))
        items = numbered_items(group)
        features.extend(para(model_item, item) for item in items)
        if "details_title" in group:
            features.append(para(model_item, f"（{len(items) + 1}）{group['details_title']}"))
            features.extend(para(model_method, "· " + text) for text in group["details"])
    methods = data.get("methods", [])
    if methods:
        features.append(para(model_heading, f"2.{len(data['groups']) + 1} 研究方法与验证"))
        features.extend(para(model_method, "· " + method) for method in methods)
    replacements = {
        model_review: "".join(map(review_para, data["review"])),
        model_ref: "".join(reference_paragraph(model_ref, entry) for entry in refs),
        model_heading: "".join(features),
        find("〔用一段说明课题目标及系统组成〕"): para(find("〔用一段说明课题目标及系统组成〕"), data["overview"]),
    }
    for marker in ("第二段：研究方法及案例，约668字", "第三段：技术、管理与课题切入点，约428字", "第四段：方案、范围及验证方向，约206字", "描述设备或用户能做什么", "2.2 功能分组二", "描述后台或其他角色能做什么", "2.3 研究方法与验证", "说明验证方法及预期判定条件"):
        replacements[find(marker)] = ""
    # 克隆段落时移除实例标识，保留字体、编号及段落版式。
    def replace(match):
        p = match[0]
        if p in replacements:
            return re.sub(r'\s+w14:(?:paraId|textId)="[^"]+"', "", replacements[p])
        for marker in re.findall(r"〔([^〕]+)〕", p):
            if marker in cover:
                p = p.replace(f"〔{marker}〕", escape(str(cover[marker])))
        return p

    return PARAGRAPH.sub(replace, template_xml)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="已审定内容的 UTF-8 JSON 文件")
    parser.add_argument("output", type=Path, help="输出 Word 文件路径，使用正式文件名")
    args = parser.parse_args()
    data = json.loads(args.input.read_text(encoding="utf-8-sig"))
    with ZipFile(TEMPLATE) as template:
        try:
            document = fill(template.read(PART).decode("utf-8"), data)
        except ValueError as error:
            parser.error(str(error))
        with ZipFile(args.output, "x") as output:
            for member in template.infolist():
                raw = document.encode("utf-8") if member.filename == PART else template.read(member.filename)
                output.writestr(member, raw)


if __name__ == "__main__":
    main()
