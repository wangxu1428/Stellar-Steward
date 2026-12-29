# 共享银河策略训练环境

每一行是一局，列是同局竞争的帝国。代码仅用于离线研究，正式模组不加载本环境。目标是比较玩家战略建议、发现策略退化和验证账本。当前抽象仍不足以预测真实对战胜率。

## 从合成数据开始

在仓库根目录安装 Python 3.11+、NumPy 和设备对应的 PyTorch。选择新的输出路径。以下为 PowerShell 示例。

```powershell
python -B -m unittest research.test_battle61 research.test_pact61 research.test_deck61 research.test_exchange61 research.test_invasion61 research.test_world61 research.test_league61
python -B -m research.league61 smoke.json --games 2 --turns 4
python -B -m research.compare61 smoke.json
python -B -m research.train60 outputs/example-policy --months 120 --interval 12 --epochs 30
python -B -m research.league61 outputs/rivals.json --model outputs/example-policy --games 16 --adaptive --archetypes
python -B -m research.compare61 outputs/rivals.json
```

GPU 运行可加 `--device cuda`。示例没有外部依赖数据。训练权重只从可信来源读取。自有开局可以使用 [经营环境](training60.md) 的 `--openings` 参数。评价过的开局应和后续训练分离。普通赛制轮换一个席位的经济控制器，其他帝国按相同策略响应。随机数由场景种子、日期、席位和事件类型确定。不同分支行动会改变后续局势。

- 默认每局最长 60 回合，从 2200 到 2500。缩短回合数也会提前积分截止。外部危机在第 41 回合结算，强度为场景参数，和游戏内倍率没有换算证明。
- `--scenarios` 以五组为一个区块，依次开放全部特殊路线、仅天罚、仅宇宙创生、仅巨兽、仅常规。游戏数建议为五的倍数。各组重复使用相同开局、席位与随机流，统计时以独立种子为上限。
- `--adaptive` 允许脚本按当前公开经济、舰队、盟约与合法条件选择目标。首次合法承诺后锁定。未开启时按角色给出初始战略方向。选择器是可审计的启发式策略。
- `--adaptive --archetypes --model ...` 测试外交、择弱进攻、收缩止损、机会主义突袭四类行为。每对仅将目标帝国的经济动作切换为冻结网络。其余的外交、路线、作战和科技决策仍由同一组程序处理。每个回合的局面可以因前期经济差异而分化。该网络只见经营特征和科研目标，有七个可用动作，脚本还能主动选食物和凝聚力。它没有接受三百年多人对局训练。
- 在上述行为对照中加 `--bridge` 可增设混合组。当脚本想使用网络动作空间之外的食物或凝聚力目标时保留脚本选择，其余仍由网络选择。该组仅用于检查行动空间差异。
- 比较器记录独赢、同赢、均输和不确定的成对结果。共享冠军和未解决的危机不算独赢。一个成立的特殊终局可以在外部危机尚存时结束该回合。宇宙创生以首位离场计胜，不模拟离场后的残余帝国。

## 对接训练器

```python
import torch
from research.world61 import Galaxy
from research.train60 import demo
from research.episode61 import stream

env = Galaxy(demo()["second"]["empires"], [7, 13], turns=4,
             profiles={"enabled": True, "bio": [False, True, False, False]})

def actor(x):
    z = torch.zeros_like(x["land"])
    return dict(industry=z, ambition=z, field=z, target=z-1,
                offer=z+1, commit=z+30, invest=z, hunt=z)

for sample in stream(env, actor):
    print(sample["turn"], sample["reward"], sample["valid"])
```

动作均为与环境同设备的 int64 张量，形状为局数乘席位数。industry 依次为均衡、储备、工业、科研、扩军、扩张、恢复、食物、凝聚力，编号 0 至 8。ambition 为 0 常规、1 天罚、2 宇宙创生、3 巨兽。field 为 0 经济、1 科研、2 军事、3 外交。target 为攻击席位，−1 表示不主动出击。offer 是结盟意愿，commit 是对外部危机的舰队投入百分比，invest 和 hunt 分别表示推进特殊计划与狩猎。

训练时只使用 valid 为真的决策。提前出局的帝国获得一次淘汰反馈。终局评价和下一帧只可用作标签。truncated 表示期末危机仍未解决，不能训练成强制失败。内部为保持批处理形状，会继续推进已结束行的背景经济，结束后不可继续采样该行。首次终局的胜者、分数和时间锁定。

## 结算和校准边界

每回合先结算 60 个月的岗位、资源与建造队列。之后按当期科技成果触发抽卡，分配食物和合金市场交易，结算外部危机、盟约、分兵、战争、项目和终局。舰损从舰数、待满足的舰队目标和容量中扣除。按需求比例撮合，买方付手续费，成交量为零时价格不变。系统检查逐月经济账、市场守恒和领土转移。

- 对照本机规则读取的项目包括部分胜利系数、危机等级阈值、巨构造价和工期。可用 `python -B -m research.victory61 milestones.csv --game GAME_ROOT` 读取指定副本。里程碑 CSV 需要 year、empire、economy_power、tech_power、systems、planets、military_power、victory_score。报告分别检验可观测分项和纯军力排序。模拟中的科技与经济实力仍用累计基础科技成本和资源流量估计。
- `python -B -m research.calibration61 timeline.csv` 读取含 regular、date、episode、flag、at_war_with 的历史面板，后者为空格分隔的对手名。剔除整段空白、非对称关系和跨分割的标签，输出五年转移先验及留后误差。通过 `--calibration` 传给联赛。先验只影响部分电脑玩家的出击倾向，不能直接解释为预测整个银河的战争发生率。
- 有意简化的部分包括地图与航程、地面战、条约和联邦、外交情报、完整科技树、觉醒帝国、职业转移和物种特例。当前每回合最多抽一次 12 张抽象科技中的三个备选。领土为有限据点，易主不迁走人口和建筑。现有同盟按互相意愿及信任判定。高信任联盟的得分贡献替代完整联邦规则。
- 测试预设显式假定可用扩展内容与生物舰资格，按每六项传统折算一个飞升槽。路线资格没有完整执行原版条件。危机货币产出、暗物质获取、星系消耗、猎杀难度、人口装载和防守贡献采用代理量。巨构资金分期冻结，工期上取整到战略回合。被攻破可暂停施工。达到最高等级本身不能通关。设定倍率、脚本流派和群体仿真胜率均不可直接用作玩家战绩。
