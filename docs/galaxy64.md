# 共享银河实验 64

这一版用离线数值模型研究开局经济、特殊路线与舰队成本。玩家端不载入实验胜者。复现实验需要 Python、PyTorch、获授权的 16 席开局和通过 advisor60 校验的权重。只在独立检出目录运行。保留旧版联赛入口供同条件对照。

```sh
python -m unittest research.test_arsenal64 research.test_attrition64 research.test_split64 research.test_machines64 research.test_burden64
python -m research.run64 search runs/pop --model weights --openings data/opening.xz --rounds 3
python -m research.run64 mixed runs/mixed --model weights --openings data/opening.xz
python -m research.run64 mirror runs/mirror --model weights --openings data/opening.xz
python -m research.run64 pulse runs/pulse --model weights --openings data/opening.xz
python -m research.run64 burden runs/burden --model weights --openings data/opening.xz
python -m research.run64 over runs/over --model weights --openings data/opening.xz
```

每个输出目录只允许一个写入进程。search 每代保存一次，增加累计代数可续跑。签名覆盖主要实现和输入。默认使用 CUDA，可传 `--device cpu`。每代 16 套策略各坐每个位置两次，保留原参谋。搜索仅改变决策参数，神经网络权重冻结。

## 解读对照

- mixed 在 32 个混合开局中逐席替换策略。mirror 将同一个开局复制到整个银河，保留不同的性格和目标，只换受测席的策略。每个开局轮流担任受测席。样本共享种子，不能按独立对局估算精度。
- ECON 在无警报时先均衡发展，2280 年后提高粮食岗位权重，警报下交回原参谋。PIVOT 额外偏好宇宙创生。出局、未决和共同获胜均不计入独胜。结果码 1、2、5 分别对应计分、唯一幸存和特殊胜利。码 3、4、6 单列。
- cause64 交换指定席的单位岗位收支并重建净额，按冻结版规则定位旧偏差。校准版只改新增岗位外推。研究岗矿物与能源副产的边际系数取 0.19 和 0.62。对有难度加成的非蜂巢新增矿工，单位产出向样本中位数收缩一半。样本来自同一开局的不同分支，外推到新版本前需复测。
- pulse 对比两种入侵时间和三种强度。战损按入侵和全部来源分列，五年一步。舰船战力、目标选择、进度货币与时序均有近似。只在同一主体、同一分支且出入账完整、战斗可归因时，用 machines64 计算可比战损。不能从设计模板认定已服役，不能从舰数净变动推断击毁。
- burden 用固定 50 基准容量与难度倍率，比较 20 年无战斗的八种造舰目标与额外维护费假设。目标 0 保留原计划。斜率 100 表示超出 50% 时对估算军舰维护费加收 50%。over 采用规划器动态容量，保留原造舰决策，逐月加收同一斜率的费用。两者都是敏感性测试，未用实机拟合超编公式。普通联赛不自动开启此费用。

## 覆盖边界

依据 4.6.2 的 crisis_levels、technology、ship_sizes、scripted_effects 和相关事件校对门槛。宇宙创生的五段物理课题、两次无限论文应用、机械与生物舰船科技和普通研究共享三科进度。专属研究不单独触发抽取普通卡牌。天灾飞升的三种威慑舰和焚天神兵分别按等级与事件处理。补建会竞争船坞和资源。舰型表的战力权重属于情景假设。配装、论文随机副作用、完整后勤和专属技术的所有修正尚未覆盖。

普通科研仍以三科进度和 12 张抽象卡表示。凝聚力购买传统点数，飞升方向影响资源与岗位分配。未实现完整传统树、物种转化和巨构网络。规模超过 100 的每点使普通科研与传统的基础成本上升 0.2%，各来源的规模减免尚未逐项重建。不得据此评定全游戏最优路线。
