<p align="center"><img src="assets/masthead.svg" width="1100" alt="二稿 · Second Draft Lab，7insidefragr 的中文写作实验室"></p>

<p align="center"><strong>写一篇，改一篇。并排读过，再决定留哪一篇。</strong></p>

<p align="center">
  <a href="https://github.com/7insidefragr/second-draft-lab/actions/workflows/test.yml"><img src="https://github.com/7insidefragr/second-draft-lab/actions/workflows/test.yml/badge.svg" alt="自动测试结果"></a>
  <a href="docs/usage.md"><img src="https://img.shields.io/badge/Python-3.9%2B-345345?logo=python&amp;logoColor=white" alt="Python 3.9 及以上"></a>
  <a href="docs/rsi.md"><img src="https://img.shields.io/badge/RSI-读者盲评-a24e38" alt="RSI 规则实验"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-685844" alt="MIT 许可"></a>
</p>

<p align="center"><a href="examples/reading.md"><strong>读本期双稿</strong></a>　 · 　<a href="docs/usage.md">开始写作</a>　 · 　<a href="docs/rsi.md">RSI 实验手册</a></p>

---

## 本期双稿　·　先到的人

> “头回来等你，她坐那摞《故事会》，把底下两本坐成了扇子。”亭里的邵姨说，“第二个礼拜，她妈就给提了一把来。”

县城最后一个报刊亭要拆了。来接女儿的父亲，看见她正教人怎么收一把旧折椅。两份稿子分别是 **743 字和 737 字**。编辑只动了结尾前的一处细节，你能读出来吗？

**[进入阅稿室，读完整的 A / B 两稿 →](examples/reading.md)**

## 写你想写的篇幅

**二稿**是 7insidefragr 开发的中文写作与改稿工具。一个作者写初稿，一个编辑留下可核对原句的意见，再把稿子交回作者修订。你来做最后的读者。初稿、改稿和评语都保存在自己的电脑上。

| 想写什么 | 可从这里试起 |
| :--- | :--- |
| 一件小事，一段现场 | **150 字** · 随笔 |
| 一个决定，以及它的后果 | **900 字** · 故事 |
| 一个判断，几层理由 | **1800 字** · 评论 |
| 一个人在几个场景里的变化 | **3000 字** · 人物记述 |

目标可以在 **50–5000 字**间自行指定。生成后统计正文字数，偏离目标超过 20% 时会做一次篇幅校正。

```bash
git clone https://github.com/7insidefragr/second-draft-lab.git
cd second-draft-lab
python3 lab.py demo
```

上面三行就能离线试读。登录 Codex CLI 后，可以开始写自己的题目：

```bash
python3 lab.py write '虚构：车站的钟慢了七分钟，只有卖豆浆的人知道' --length 1200 --form 故事
```

## RSI　·　让一条编辑意见接受下一篇的检验

比如有读者说：“我喜欢他把钥匙又放下的动作，后面那句解释可以删。”这条意见在一个故事里管用，换成一篇评论，删掉解释可能刚好删掉了论据。

二稿把这种偏好当作**候选规则**。你先读两道不同题目并投票；程序据此提出一个修改原则，在三个新题上每题盲读两次。第一轮失利时，下一轮会带着失利原因改写规则，再换题。六票中至少赢四票、每题至少赢一次，规则才进入待启用状态。

```bash
python3 lab.py rsi start --rounds 2 --length 900 --form 故事
python3 lab.py rsi step
python3 lab.py rsi status
```

每次 `step` 只推进一步，等待真人投票时会给出读稿编号。可以随时中断续跑、查每轮依据，或回退已启用的规则。完整操作与调用次数见 **[RSI 实验手册](docs/rsi.md)**。实验改进的是写作规则；是否越来越合你的口味，要看你自己的盲读记录。

---

由 [7insidefragr](https://github.com/7insidefragr) 维护　·　[使用指南](docs/usage.md)　·　[MIT 许可](LICENSE)　·　[版本与来源](NOTICE.md)
