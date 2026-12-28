# 从 WDRSJ 读取经济快照

本实验适配 [Stellaris AI Player v1.9.1](https://github.com/WDRSJ/stellaris-ai-player/tree/v1.9.1)，固定源码 ff9b7b8929e1221c8e8a4f88be5787a14418eb02，项目构建 M5.6-p0-20261228.1。只用于单人实验。正式模组不加载外部组件，不会接管国家或提交命令。

## 数据来源

- discover 启动独立的官方 stdio MCP 服务，检查工具清单与经济读取的只读标注。工具发现不代表游戏在线。
- replay 使用本机原生游戏的 SSTOBS 日志。Python 把测得的 14 种资源、帝国规模及殖民地数转成响应。测试替身仅代替游戏管道。使用上游正式工具注册、参数校验、表格压缩和 SDK 客户端。测试身份和页号为合成值，不使用任何真实会话标识。
- live 需要已存在的单人观察绑定。只请求 get_session、get_identity 和 get_economy。由调用方在本地指定绑定文件，包含 session_id、player_id、country_id 三个字段。不会自行授权、切换帝国、安装运行库或修改播放集。若会话、日期或版本在读取期间变化，或资源表不完整，则拒绝输出。
- receipts 使用上游 receiptFacts 读取本地留存的订单查询回包。输入为 JSON 数组，每行包含 branch、session、player、country、operation、sequence 及 reply。sequence 是采集序号，同一行重传须保持不变。reply 包含原始查询的 data.operations。分支、身份和原单号必须相符。接受、扣费、交付、完成分别判断。参见 lab/accept44.py 的合成样例。是否真的发生扣费仍需核对游戏账目。

## 在已有的本地开发副本运行

需要 Python 3.10+ 和 Node 20+。按上游版本锁文件构建 mcp-server。服务目录内需有 dist、protocol.json 和 node_modules。运行前核对源码与构建来源。外部依赖、实验日志及本地绑定不提交到公开仓库。

```sh
python -B -m lab.bridge44 "$SERVER" --discover
python -B -m lab.accept44 "$SERVER" "$PROFILE_A" "$PROFILE_B"
python -B -m lab.bridge44 "$SERVER" --profiles "$PROFILE_A" "$PROFILE_B" --strict-stock
python -B -m lab.bridge44 "$SERVER" --receipts "$LOCAL_ORDER_HISTORY"
python -B -m lab.bridge44 "$SERVER" --live-binding "$LOCAL_OBSERVATION_BINDING"
python -B -m lab.bridge44 "$SERVER" --live-binding "$LOCAL_OBSERVATION_BINDING" --verify-save "$SAME_DAY_LAB_COPY"
```

PROFILE 为专用实验档案目录，含 logs/game.log。accept44 严格比对回放前后字段，拒绝重复日志，另测合成回执。它在单独的 stock_gate 字段报告预测差异。启用 --strict-stock 时，预测有误或库存变化不能由月净收入直接解释会返回非零，结果仍保留供排查。

## 单人实机验证

本轮用 [stl 0.1.19](https://github.com/Yidhar/stellaris-launcher/releases/tag/v0.1.19) 专用播放集和 [上游 Launcher 包](https://github.com/WDRSJ/stellaris-ai-player/releases/tag/v1.9.1)。按[安装说明](https://github.com/WDRSJ/stellaris-ai-player/blob/v1.9.1/m56/unified/README.zh-CN.md)安装，用 Setup 的 --check 核验发行文件。启动器会写入文档目录的 dlc_load.json，实验前保留原配置及存档备份。使用实验节点的独立 userdir 和种子副本，不从个人游戏继续。

本次先确认是已暂停的单人实验局，再从名单选择无人控制、可观察的独立 AI。通过上游 observe_empire 建立临时观察，未请求接管。上游此时可能报告 writes_allowed=true，重连时也可能恢复 writer。读取端限制调用方法，重连后重新核对版本和身份。要求原生控制、无代管、无待查订单。结束时在本地用 clear_observation 解除绑定，核对无观察者和写权限关闭。绑定文件不可提交，也不可跨读档复用。

同一份 2200.01.01 种子启动两次，观察五个独立 AI，覆盖蜂巢、独裁、民主、寡头、帝制及两种起源。每个帝国的 27 行原生资源中选取算子使用的 14 行。每行核对库存、收入、支出和净额，另核对规模和殖民地数。共 290 项与 ends18 独立读取同日存档的结果一致。五次解绑后旧绑定均被拒绝。这项验证仅覆盖同日状态。复验时请核对存档来源和输出 SHA-256，同日同编号也可能来自其他分支。

## 预测边界

使用原有 forecast18，只读截止到当前月的观测。原始流量和库存下限分别记录。赤字进度仅在已发生对应局势时才有意义。cover_next_tick 是按该预测覆盖下次月结所缺的数量，不是买入建议。没有交易报价时不生成价格或挂单。限价和数量预览使用内部对象，不可直接作为游戏命令。

两份新开的五个月实验和九份历史干预日志合计 391 帧。5,474 行资源收支经过 MCP 回放与原日志一致。5,320 项次月库存对照中，基线 1,842 项存在误差，将库存下限取零后仍有 1,810 项不一致。101 项库存变动无法用当月净收入直接重建，其中 50 项符合库存下限，18 项基线恰好命中但净收入不能解释余额。包含主动注入和移除资源的实验，不可据此推断正常战役中的预测准确率。

## 单独复算干预账目

将 bridge44 的 --profiles 输出保存为 matrix.json。按同样顺序提供原实验目录。

```sh
python -B -m lab.ledger44 matrix.json "$PROFILE_A" "$PROFILE_B"
```

仅支持这里的实验生成器产生的 ssprobe 固定增减事件。scheduled 记录从开局起的日偏移、事件编号和十万分之一单位的有符号数量。按命令日期依次调整余额，每次扣除后将负余额归零，然后计算下次月结。月初同日调整、条件式数量和不明命令拒绝推断。脚本是预设计划，未单独证明每个事件都触发。

11 组日志中共 70 笔计划调整。101 项异常里，32 项仅符合零下限，18 项同时有计划调整且仅用零下限也可解释，另外 51 项需要计划调整才能对账。采用实测当月收支时 5,320 项均与余额一致。采用上月结束时的预测流量及事先安排的调整时仍有 1,809 项不符。两种计算分别报告，预测误差仍令程序返回非零。
