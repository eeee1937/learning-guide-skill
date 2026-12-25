# 资源选择与核验规则

## 一、硬性规则（防止编造）

1. **只推荐你确信真实存在的资源**。不确定时，要么用 `search_web` 核验，要么不写。
2. **不要编造**：URL、BV 号、YouTube 视频 ID、ISBN、页码、具体集数编号。只有核验过才写。
3. 链接只写**稳定的官方入口**，例如 `https://www.hello-algo.com/`、`https://pdos.csail.mit.edu/6.828/`、课程官网、GitHub `作者/仓库名`。不确定的一律改成"平台 + 频道名 + 搜索关键词"。
4. 视频资源的渠道写法必须包含：**平台 · 讲者/机构 · 课程名 · 搜索关键词 · 语言/字幕**。
   - 例：B站 · 搜索"李沐 动手学深度学习 v2" · UP 主"跟李沐学AI" · 中文
5. 书籍写明：书名、作者、**推荐版本**（如第 2 版）、是否有中文译本、译本质量提示。
6. 标注时效：发现资源已过时（比如基于 Python 2、TensorFlow 1.x、OpenCV 2、已停更的框架），要么不推荐，要么标出"仅看第 X 章原理部分"。
7. 付费资源要标出"付费"和大致价格区间，并且尽量给出免费替代。

## 二、选择标准（按优先级）

1. **权威性**：名校公开课、领域经典教材、官方文档、该领域公认的从业者/学者
2. **新手友好度**：有配套代码、作业、字幕、讲义
3. **时效性**：近 5 年内更新，或者是经典且原理不过时的内容
4. **可获得性**：免费、国内可以访问（YouTube/Coursera 资源要注明 B 站是否有搬运）
5. **完整性**：成体系的课程优先于零散短视频

## 三、渠道清单（起点参考，使用前仍需核验是否适用和仍在更新）

### 综合平台
| 平台 | 适合找什么 |
|---|---|
| B站（bilibili） | 中文课程、名校公开课中文字幕搬运、实操教程 |
| YouTube | 名校原版课程、海外学者和工程师的频道 |
| 中国大学MOOC（icourse163）、学堂在线 | 国内高校系统课程，有测验和证书 |
| Coursera / edX | 海外名校结构化课程（可旁听） |
| MIT OpenCourseWare、Stanford Online、CMU/Berkeley 课程主页 | 讲义、作业、Lab |
| GitHub | 配套代码、awesome-xxx 资源合集、开源项目 |
| CS自学指南（csdiy.wiki） | 计算机方向的公开课索引和学习路线 |
| 知乎专栏 / 个人技术博客 | 原理解读、踩坑经验（需要甄别质量） |
| 官方文档 | 工具和框架的第一手资料（永远优先于二手教程） |

### 常见方向的公认资源起点（不完整，按需扩展并核验）
- **数学**：3Blue1Brown（线代/微积分的直觉）；MIT 18.06 Gilbert Strang 线性代数；宋浩（高数/概率，B站，考研向）；张宇/汤家凤/武忠祥（考研数学）
- **算法与数据结构**：Hello 算法（hello-algo.com）；代码随想录；LeetCode/力扣；王道考研数据结构（408）；Princeton Algorithms（Sedgewick，Coursera）
- **计算机系统**：CS:APP《深入理解计算机系统》+ CMU 15-213；南京大学 蒋炎岩《操作系统》；南京大学 袁春风《计算机系统基础》；MIT 6.S081；王道考研 408 四门课
- **编程语言**：The Cherno（C++，YouTube/B站有字幕搬运）；翁恺（C 语言，中国大学MOOC）；CS61A（Python/SICP）；CS50
- **机器学习/深度学习**：吴恩达 Machine Learning / Deep Learning Specialization；李宏毅机器学习；李沐《动手学深度学习》（zh.d2l.ai）；Stanford CS229、CS231n；Andrej Karpathy "Neural Networks: Zero to Hero"；StatQuest（统计/ML 的直觉）；Hugging Face Course
- **3D 视觉/SLAM/机器人**：高翔《视觉SLAM十四讲》（GitHub gaoxiang12/slambook2）；Cyrill Stachniss（波恩大学，摄影测量/SLAM 课程）；《Multiple View Geometry》；《Probabilistic Robotics》；ROS 2 官方文档
- **嵌入式/硬件**：江协科技（STM32，B站）；正点原子、野火（开发板配套教程）
- **Web/后端工程**：MDN Web Docs；The Odin Project；freeCodeCamp；各框架官方文档

## 四、核验流程（可以用 search_web 时）

对每个主资源执行以下检查：
1. 搜索"书名 作者 最新版"，确认版本和中文译本
2. 搜索"课程名 + 年份"，确认最新开课年份和是否有公开视频
3. 搜索"UP 主/频道名 + 课程名"，确认频道存在、内容仍在线
4. 核验结果写入第 5 节"核验"列：✅ 已核验 / ⚠️ 未核验（附搜索关键词）
