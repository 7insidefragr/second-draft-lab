# 二稿 · Second Draft Lab

一个给中文短文做盲读的写作实验室。同一道题，先看两篇文章，选出你愿意留下的一篇，再揭晓哪篇经过修改。你的评语能成为下一轮的候选写作规则。

**[读一组真实样稿：照相馆的最后一张证件照 →](examples/reading.md)**

## 先读一组

只需 Python 3.9 或更新版本。离线示例无需账号，也不调用模型。

```sh
git clone https://github.com/7insidefragr/second-draft-lab.git
cd second-draft-lab
python3 lab.py demo
```

## 用自己的题目写

真实生成使用已登录的 [Codex CLI](https://github.com/openai/codex)，需要账号能调用 `gpt-6.2-astra`。默认推理档位为 `xhigh`。先运行 `codex login` 完成登录，然后在项目目录执行：

```sh
python3 lab.py write '虚构短文：夏天结束那天，游泳馆开始给空池刷漆'
python3 lab.py show 1
python3 lab.py vote 1 B --why '池底新刷的浅蓝色比直接说舍不得更有感觉'
```

编号以命令实际输出为准。A、B 每次随机排列，选择也可以填 `tie`。初稿逐字使用上游提示词和 60 篇范例，只传入主题。第二次调用请编辑指出最该留、最该改的地方；第三次调用把便条交给作者写出二稿。原稿保留。投票后揭晓。新手可以直接从这里开始使用。

## 让偏好经过检验

同一个人至少读过两个不同创作题并给出理由后，运行 `propose`。模型从最近最多八条盲读反馈里提议一条规则，记录父版本和反馈编号。提议产生时，日常写作仍使用当前版本。

```sh
python3 lab.py propose
python3 lab.py trial 2 '虚构短文：深夜停运前的最后一班电梯'
python3 lab.py status
python3 lab.py vote 3 A --why '最后那个动作在回应开头'
python3 lab.py report 2
python3 lab.py promote 2
```

以上编号仅作示意。一次 `trial` 用同一题目生成一份初稿和一张编辑便条，再分别用当前规则与候选规则改稿，共四次调用。换至少三个未用于创作的新题，每题独立生成、盲选两次。系统只计每题最早两次，平局计入分母。每题至少胜一次、总胜率至少三分之二，才允许手动启用。题目按标点、空白、大小写归一化去重；近义改写是否真的算新题，需要读者判断。

这是对**提示词和编辑偏好**的小步迭代。六票过线只是继续使用这条规则的理由。它不能证明文学质量全面提高。仓库没有预填胜率，也没有把模型的自评算作读者投票。

## 数据与复现

默认用当前目录的 `.second-draft/lab.sqlite3` 保存原稿、二稿、读者选择、编辑便条、规则版本、模型与提示词摘要；该目录已加入 Git 忽略清单。调用模型时会发送本次题目及所需文字，学习规则时也会发送所选稿件和评语。公开样例使用虚构题目。可用 `python3 lab.py --db /path/to/lab.sqlite3 status` 指定数据库。中途失败不会写入半组读稿，重试会重新生成。

```sh
python3 -m unittest discover -s tests -v
```

代码采用 [MIT 许可](LICENSE)。原版猫 meme 提示词由上游作者提供，版本、校验和来源见 [归属说明](NOTICE.md)。
