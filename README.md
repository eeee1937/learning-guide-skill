# 学习攻略指南（learning-guide skill）

一个 AI Agent Skill。让 AI 以"资深从业者 + 教师"的身份，为任意领域生成一份完整、可执行、新手能看懂的学习攻略。

## 它能产出什么

- **知识全景图**：领域内必须掌握的知识，分为必学、选学、暂缓三档，并标明学习顺序和依赖关系
- **资源清单**：书籍（版本、要读的章节、可跳过的部分）、视频课程（平台 · 讲者/UP 主 · 课程名 · 搜索关键词 · 字幕）、文档、练习题与开源项目
- **技术栈与工具**：每个工具什么时候学、学到什么程度
- **分阶段技术路线**：每个阶段的目标、时长、实践项目、产出物和验收标准
- **欠缺部分补充**：针对书本和视频里跳步、过时、缺少直觉的地方，用"一句话本质 → 生活类比 → 最小例子 → 正式公式 → 常见误解 → 后续用途"的结构讲到零基础能懂
- **AI 交接提示词**：一段完全自包含的提示词，交给任意 AI 模型，都能生成逐周或逐日的详细学习方案

## 防编造原则

书籍、课程和频道必须真实存在；能联网时会逐一核验；不确定的资源会标注 ⚠️，并给出搜索关键词，不编造链接、BV 号、ISBN 或页码。

## 目录结构

```text
learning-guide/
├── SKILL.md                          # 主流程（8 步工作流 + 质量自检）
├── references/
│   ├── output-template.md            # 攻略输出模板
│   ├── resource-rules.md             # 资源选择与核验规则 + 常用渠道清单
│   ├── gap-filling-guide.md          # 欠缺部分补充讲解指南
│   └── handoff-prompt-template.md    # AI 交接提示词模板
└── examples/
    └── example-3d-vision-slam.md     # 示例：3D 视觉/SLAM 方向（考研向）
```

## 安装

将整个仓库放到 Agent 的 skills 目录下，文件夹名为 `learning-guide`：

- **Antigravity（全局）**：`~/.gemini/config/skills/learning-guide/`
- **Antigravity（单个项目）**：`<项目根目录>/.agents/skills/learning-guide/`
- 其他支持 `SKILL.md` 格式的 Agent，按各自的 skills 目录放置即可

```bash
git clone https://github.com/eeee1937/learning-guide-skill.git ~/.gemini/config/skills/learning-guide
```

## 使用

在对话中直接说：

> 用学习攻略指南帮我做一份 **XX 方向**的学习攻略。我目前是 XX 基础，每周能投入 X 小时，目标是 XX。

不使用 Agent 时，也可以直接把 `examples/` 中的交接提示词复制给任意 AI 使用。
