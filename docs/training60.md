# 纯计算帝国经营训练场

这一版支持在既有经济月账上训练战略优先级。一次决策同时改变后续岗位分配目标和允许新开工的项目。既有维护费、岗位容量、支付次序、施工与船坞时钟仍由结算器处理。它可在 CPU 或 CUDA 上离线运行，不加载游戏、模组或玩家存档，不向帝国发指令。

## 从合成样例跑通

在仓库根目录使用 Python 3.11 及以上和匹配设备的 PyTorch、NumPy。云端实测使用 Python 3.13 和 PyTorch 2.14.1。以下命令使用独立的新输出目录。训练输出包含本地权重，应放在忽略目录内。

```bash
python -B -m unittest research.test_industrial56 research.test_env60 research.test_intent60 research.test_metrics60 research.test_policy60 research.test_split60 research.test_advisor60 research.test_traces60
python -B -m research.train60 outputs/run60 --months 36 --interval 12 --copies 2 --epochs 30
python -B -m research.traces60 outputs/run60 outputs/teacher60
python -B -m research.distill60 outputs/run60 outputs/teacher60 outputs/student60
python -B -m research.challenge60 outputs/run60
python -B -m research.traces60 outputs/run60 outputs/review60 --evaluation-only
```

有自有实验数据时，对以上三个程序传入同一份 `--openings DATA/opening-flags.xz`。使用 CUDA 时可加 `--device cuda`。目录名切勿复用。原版六动作权重与新七动作检查点不可混用。权重只从自己信任的目录读取。

## 作为环境调用

```python
import torch
from research.env60 import Economy
from research.train60 import demo, opening
from research.intent60 import ACTIONS

seats = opening(demo())["train"]
env = Economy(seats, ["research"] * len(seats), months=120, interval=12)
x = env.observation()
values = env.counterfactual(follow=1)
obs, reward, done, info = env.step(values.argmax(1), trace=True)
print(ACTIONS, info["month"], info["ledger"].shape)
```

每个批次行是一家独立帝国。新建 Economy 即重置。最长 240 月，最后一个区间可以不足整段。fork 会隔离可变状态。每行能选择均衡、保留储备、强化工业、科研、扩军、扩张或恢复供给。模型看到 68 个当前与开局特征及 3 个战略目标指示位。岗位分配给已有职业，恢复供给选取预计 24 个月内耗尽且有对应岗位的资源，按千分比转移目标份额。不会凭空补库存、跨越职业限制或删除已付订单。

- `step` 接收与环境同设备的 int64 一维动作。返回观测、各行增量分、共享结束标记和诊断。传入 trace 时保存逐月账本，每月都执行守恒、库存边界、岗位和队列检查。失败的账本应丢弃。
- `counterfactual` 对一次决策穷举七个优先级，随后执行相同的均衡策略。它产生监督目标。训练在探索和利用之间采样并迭代生成新局面。
- `advisor60.review` 在当前状态上比较保留原计划、七条固定路线、模型策略和七种首步改动。各分数代表该首步下找到的最佳完整续程。保留原计划保证在相同确定性结算器内可重放。未穷举全部行动序列，真实游戏没有相同保证。
- `traces60` 只把可见状态放在 input，未来收益、备选和风险放在 label。训练与评测使用不同目录、用途标记和分区摘要。仅 complete.json 已生成的训练输出可供蒸馏。评测记录和缺帧记录均拒绝。蒸馏后要比较原模型和针对战略目标的规则，避免只对比恒定均衡策略。

## 验收口径

战略分是情景指标。发展项包含已落成的殖民地、网络、据点、建设、传统和封顶流动储备，科研项取完成科技和部分进度，防务项取新增舰船与基地。目标项权重 1，其他各为 0.2。缺口按持续月数和未满足金额计成本。每步奖励为期末与期初之差，不重复奖励同一笔存量。该指标不能直接解释为胜率。

开局格式继承 production56.inputs。压缩 JSON 中 main 和 second 各含 empires 列表及实验来源。主历史按政体与起源组合分训练和验证，另一历史只作测试。later 和 last 是续局，不能混入训练或算作新增独立开局。随机化库存和固定支出只改训练行，同时修正对应预算。训练先写入 policy.pt 和 seal.json，确定权重、动作表、分区、参考策略后才计算 result.json。置信区间按席位配对，不把月份、目标或反事实分支算作独立样本。同一银河内席位仍有关联。

单独执行 `python -B -m research.calibrate60 DATA` 可读取已有实验导出的 opening-flags.xz、windows.json、second.xz，校验档案摘要，在第 1、12、60、120 月对比资源库存、净流向、规模与殖民地。先从开局产生预测，再读事后标签。不同控制器可能做了不同选择，因此该指标包含策略差异。真实行动完全相同的因果对照仍需另采。

## 使用边界

适合训练工业和财政优先级、科研与扩建权衡、可验证工具调用和多步重规划。这里的聚合岗位、调查速度、可殖民位置、科研进度和舰船数量含近似假设。没有模拟帝国间真实攻防、条约谈判、具体科技抽牌、危机行为等完整规则。每行独立，不共享对手或全银河市场。跨时代或未知起源须先做单独回放，尤其检查动作是否坍缩到单一路线。默认不发布权重，不接管玩家。
