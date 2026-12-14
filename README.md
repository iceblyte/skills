# skills

[![skills.sh](https://skills.sh/b/iceblyte/skills)](https://skills.sh/iceblyte/skills)

Agent Skills 合集，按 [Agent Skills 规范](https://skills.sh/docs/creating-skills) 组织，可用 `npx skills` 一条命令装进 Claude Code、Codex、Cursor、WorkBuddy 等支持该规范的 agent。

## 安装

```bash
# 装全部技能
npx skills add iceblyte/skills

# 只装某一个
npx skills add iceblyte/skills --skill drill-and-distill

# 装到全局（对当前用户所有项目生效）
npx skills add iceblyte/skills --skill drill-and-distill -g

# Windows 上若 symlink 受限，用 copy 方式
npx skills add iceblyte/skills --skill drill-and-distill --copy
```

要求 Node.js ≥ 22.20。安装后技能落在 `.agents/skills/<name>/`（全局为 `~/.agents/skills/`），CLI 会为各 agent 建链接或副本。

## 技能列表

### drill-and-distill — 拷问式复习与知识沉淀

学完一个主题以后，人最容易产生的错觉是"我懂了"。这个技能只做一件事：逼你在没有材料的情况下把东西讲出来，精确指出你讲不下去的位置，把讲通的部分沉淀成下次还能讲的东西。

- **触发**：「考考我」「我学完了帮我验证一下」「帮我复习 XX」「把这次学的沉淀成文档」
- **不用于**：讲解式教学、整理学习笔记、出题库刷题
- **产出**：按盲区组织的可讲述文档 + 本地知识库索引

工作目录结构：

```
<知识库>/
├── INDEX.md                 # 自动生成，不手改
└── <主题>/
    ├── META.md              # 主题元信息，单一真相源
    ├── sources/             # 原始材料，只读
    ├── drill/               # 考点清单 + 每轮答题记录
    ├── 沉淀.md              # 面向讲述的成稿
    └── assets/              # 抽出的原图、生成的图
```

配套脚本（纯本地，无第三方依赖）：

```bash
python3 scripts/build_index.py --root <知识库根> --dry-run
python3 scripts/extract_media.py --help
```

### write-dev-tutorials — 开发教程写作

把真实开发证据（源码、Git 记录、设计文档、测试输出、截图）整理成读者能复现和验证的中文技术文章。先保证事实准确，再优化表达。

- **触发**：「把这次开发过程整理成教程」「写一篇项目教学文章」「记录这个踩坑和修复过程」「总结一下技术经验」「转成 Obsidian 笔记」「润色这篇开发笔记」
- **四种模式**：完整项目教程 / 单阶段开发教程 / 故障复盘 / 经验总结
- **信息分级**：区分「已验证」「可解释」「待确认」，不把推测写成开发者当时的想法，不伪造测试结果和效果数据
- **参考文件**：`references/tutorial-style.md`（教学风格）、`references/article-patterns.md`（结构模板 + 交付检查表）

### thesis-writing — 毕设文档写作与套版

覆盖本科毕业设计从选题到交稿的全流程：选题定标题、任务书、开题报告、中期与答辩材料、正式论文套版。内置可填写的 Word 母版、完整示例和排版脚本；也可以把自己的学校范文蒸馏成可复用的参考（结构、篇幅、引用规则、Word 版式）。

- **触发**：「帮我选题定标题」「生成任务书」「写开题报告」「按我们学校的模板套版」「核对篇幅和引文」「把我的范文蒸馏成参考」
- **内置材料**：任务书/开题报告的可填 docx + 学校空表 + 完整示例、开题篇幅配置 json、两个 Python 填写脚本
- **门槛**：脚本需 Python 3，无第三方依赖；学校模板、日期和签署信息以当届要求为准
- **注意**：内置示例中的姓名、学号、教师、班级均为占位值，套版时替换成本人真实信息

## 仓库结构

```
skills/<skill-name>/
├── SKILL.md          # 必需，YAML frontmatter 含 name + description
├── references/       # 按需加载的长文档
├── assets/           # 模板
└── scripts/          # 可执行脚本
```

## License

MIT
