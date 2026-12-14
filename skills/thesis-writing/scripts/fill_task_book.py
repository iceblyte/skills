"""用已审定的 JSON 内容填写技能内置的四栏任务书。"""

import argparse
import json
import re
from pathlib import Path
from xml.sax.saxutils import escape
from zipfile import ZipFile

from fill_opening_report import PARAGRAPH, PART, WORD_TEXT, reference_paragraph

TEMPLATE = Path(__file__).resolve().parents[1] / "references" / "任务书" / "任务书空白模板.docx"
ITEM = "〔填写角色在相应条件下执行的操作及结果。〕"


def set_text(paragraph, value):
    lines = value if isinstance(value, list) else [value]
    nodes = '<w:br/>'.join(f'<w:t xml:space="preserve">{escape(line)}</w:t>' for line in lines)
    return WORD_TEXT.sub(lambda _: nodes, paragraph, count=1)


def fill(template_xml, data):
    groups, metrics, schedule = (data[field] for field in ("groups", "metrics", "schedule"))
    if (len(groups), len(metrics), len(schedule)) != (3, 3, 7):
        raise ValueError("内置任务书模板使用三个任务分组、三项指标和七个进度阶段。")
    title = data["title"]
    if isinstance(title, list) and not 1 <= len(title) <= 2:
        raise ValueError("题目断行应为一至两行。")

    fields = dict(zip(
        ("〔姓名〕", "〔学院〕", "〔专业〕", "〔班级〕", "〔课题名称〕", "〔写课题对象、要解决的问题和系统工作范围。〕"),
        (data["student"], data["college"], data["major"], data["class_name"], title, data["overview"]),
    ))
    fields["〔教师〕"] = data.get("advisor", "")
    for index, group in enumerate(groups, 1):
        fields[f"1.{index} 〔角色或功能模块 {index}〕"] = f"1.{index} {group['title']}"
    fields.update(zip(("〔可运行系统与源代码〕", "〔验收对象、条件及方式〕", "〔设计、测试和论文等交付物〕"), metrics))
    items = iter(group["items"] for group in groups)
    periods = iter(step.get("period", "") for step in schedule)
    work = iter(step["work"] for step in schedule)

    def duplicate(paragraph, values, fill_paragraph=set_text):
        # 移除克隆段落的实例标识，保留编号和版式。
        model = re.sub(r'\s+w14:(?:paraId|textId)="[^"]+"', "", paragraph)
        return "".join(fill_paragraph(model, value) for value in values)

    def replace(match):
        paragraph = match[0]
        if ITEM in paragraph:
            return duplicate(paragraph, next(items))
        if "〔填入已核实的主要参考文献，一篇一段。〕" in paragraph:
            return duplicate(paragraph, data["references"], reference_paragraph)
        if "〔日期区间〕" in paragraph:
            return set_text(paragraph, next(periods))
        if "〔阶段工作和对应成果〕" in paragraph:
            return set_text(paragraph, next(work))
        if "填表时间：" in paragraph and data.get("cover_date"):
            # 日期可能与标签同一个文字节点，也可能单独成段内文字。
            nodes = WORD_TEXT.findall(paragraph)
            first = next(node for node in nodes if "填表时间：" in node)
            replacement = set_text(first, "填表时间：" + data["cover_date"])
            paragraph = paragraph.replace(first, replacement, 1)
            for node in nodes[nodes.index(first) + 1:]:
                paragraph = paragraph.replace(node, "", 1)
            return paragraph
        for marker, value in fields.items():
            if marker in paragraph:
                return set_text(paragraph, value)
        # 页末填写说明保持完整，避免只剩一行挤到下一页。
        if "说明：毕业设计" in paragraph:
            return paragraph.replace("<w:pPr>", "<w:pPr><w:keepLines/>", 1)
        return paragraph

    return PARAGRAPH.sub(replace, template_xml)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="已审定内容的 UTF-8 JSON 文件")
    parser.add_argument("output", type=Path, help="新建的 Word 文件路径")
    args = parser.parse_args()
    data = json.loads(args.input.read_text(encoding="utf-8-sig"))
    with ZipFile(TEMPLATE) as source:
        try:
            document = fill(source.read(PART).decode("utf-8"), data)
        except (KeyError, ValueError) as error:
            parser.error(str(error))
        with ZipFile(args.output, "x") as result:
            for member in source.infolist():
                result.writestr(member, document.encode("utf-8") if member.filename == PART else source.read(member.filename))


if __name__ == "__main__":
    main()
