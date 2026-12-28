# 用真实《群星》检验智能托管

## 月度战备与就业重评

在已经配置并有基线的私有测试节点运行。每个标签必须未使用。三组分别运行十年，保留原始存档和逐月日志。

```powershell
python -B -m lab run $node campaign $sha --months 120 --controller native --tag ga19n --timeout 960
python -B -m lab run $node campaign $sha --months 120 --controller rule18 --tag ga19r --timeout 960
python -B -m lab run $node campaign $sha --months 120 --controller gpu18 --tag ga19g --timeout 960
python -B -m lab.paired18 --node $node --native ga19n --rule18 ga19r --gpu18 ga19g --separate-close --output work/checks/joint14/paired19
python -B -m lab.actions19 --node $node --separate-close --output work/checks/joint14/paired19
```

两种干预复用已有开局经济策略，每月按库存、净流量、战争状态等决定是否启用额外的 AI 预算权重，并请求游戏重评岗位。预算标记不能证明每笔支出，重评和空岗变化也不能证明指定人口换岗。迁移事件数量与迁移人数分开统计，空字段保持未知。独立的预测回放默认拒绝迟到记录。显式使用 `evaluate_profile(..., on_time_only=True)` 会排除迟到国月并报告数量。实验不会向订阅版写入决策。

## 三组十年经济政策实验

使用下文配置好的 4.6.2 隔离节点和已登记的开局。输出目录必须是新目录。默认只复核完成的实验。显式提供开局散列才会启动三个新游戏。每次开新实验都换前缀，程序保留失败现场。

```powershell
python -B -m lab.tournament18 $node trial01 work/checks/trial01 --launch-baseline $sha
python -B -m lab.tournament18 $node trial01 work/checks/trial01-replay
```

默认需要 1 月 1 日月结库存与 1 月 2 日自动存档库存一致。有跨日变动时，可以加 `--separate-close` 单独输出这两次观察。库存比较固定采用 1 日的读数，差额逐项记录在 `post_pulse_changes`，保留为未核销项。开局、月净额、游戏版本和面板的验证仍然必须通过。

三组都从 2200.01.01 读取同一开局，使用同一游戏程序、存档随机种子和基础 AI。原版保持不干预。规则组用 24 个月库存缓冲判断能否转军事经济或复杂子个体生产。学习组使用 NVIDIA L4 上拟合的十年动员收益系数，本地推理只读取开局状态。两组共用游戏政策合法性和冷却检查。已选目标政策的国家保持原样。只处理能唯一辨认的帝国和受支持的开局政策。只在开局尝试一次，日后的建设、迁移和交战仍由游戏 AI 执行。

报告保留 120 次月结和 2210.01.02 终档的交叉验证。locked 仅证明政策进入冷却，期末另读实际选项。累计月净额和库存变动分列，后者还包含直接支付等项目。每个国家都在同一个银河内，彼此会产生影响。查看 divergence 中相同行动的首次分歧月后再解释差距。同种子不足以证明十年执行确定。

residuals 保存封存预测误差与匿名反例。blend 是离线资源选择实验。projection 的终点复算使用当期内阁和议程。runway 以固定历史活动为条件，加计每月合金和能量支出，最多观察 24 个月。staffing 给出有限岗位空缺上界，任职资格与搬迁许可仍需单独核验。以上结果不自动改变订阅版。

这套工具运行在订阅包之外。它只处理自备的、可丢弃的单机非铁人副本。实验事件会提前启动危机，切换托管，甚至导致灭国。请勿在日常玩家目录、联机、铁人或云存档中试用。

## 问题与判据

在 4.6.2 大将难度、无难度缩放、标准科技与传统费用下，用 2200 年新档发育 50 年。2250.01.01 触发单一 25 倍肃正。此后允许正常生产、战争和补员。记录首次接战、各国参战、四枢纽、终星、危机结束和最后一击归属。**不设战力门槛。** 战力只是读数。对手先灭了玩家也算一次失败。没有有效终局证据则保持未判定。详细判据见[危机实验](contingency.md)。

设置中的资源丰度 2 和人口增长上限 5 是本机 4.6.2 的默认内部数值。资源丰度为档位。历史档带有游戏随机状态，实验将输入副本的 SHA-256 当作开局标识。不能由此认定两局整个随机序列完全同步。建议相同开局下交换顺序、重复对照并保留所有失败样本，再跨开局重复。

## 一个工作节点

每个节点需要合法可运行的本地游戏、可用图形会话、Python 3.11 以上版本。按本机登录和授权独立运行，单节点同时只运行一局。程序不登录平台、不托管账号、不下载游戏、不上传档案。Windows 已有实验环境用独立的 `node/bin/stellaris.exe` 和该版本依赖及游戏数据。Linux 分支预留 `node/bin/stellaris` 和既有显示服务的入口，须单独验证。使用简短 ASCII 路径。

1. 准备自己控制的专用节点目录 `node`，里面只有该节点独有的游戏目录 `bin`。**不要将 `bin` 指向日常安装路径**。工作进程会临时在这里建立指向当次目录的 `userdir.txt`。禁止把账号、原版数据、私有策略镜像、个人日志和存档纳入项目仓库。
2. 在隔离环境中准备单机非铁人开局，关闭云存档，另存为一次性本地基线，退出该实例。主游戏目录、存档、模组播放集均不参与队列。工作节点的基线库和进程日志也不要放进共享队列。
3. 在项目根运行以下命令。Windows 示例中的目录只作示例。每个节点仅初始化一次。导入命令返回哈希，原档不修改。程序在复制前后核对版本、人数、设置与哈希。

```powershell
$node = 'D:\SST-Lab'
python -B -m lab init $node
$key = (python -B -m lab import $node 'D:\SST-Seeds\ga25.sav' | ConvertFrom-Json).baseline
python -B -m lab run $node smoke $key --months 2 --tag smoke01
python -B -m lab run $node steady $key --months 3 --tag human01
python -B -m lab run $node steady $key --months 3 --controller native --tag auto01
python -B -m lab compare "$node\profiles\human01" "$node\profiles\auto01"
```

每次 `--tag` 唯一。省略时自动创建。只允许选择已登记的本地基线和固定实验类型，不接收可执行文本。默认600个月到达2250年的换算为30天/月、12月/年。时间窗口从输入日期所在月的月初计。月中读档的首个短周期只留档，不计月差。预算模板 `steady`、`market`、`labor`、`construction`、`reinforcement`、`joint` 对应预先布置的情景，标签本身不执行交易、调岗、建造或造舰。准备不同起始条件的实验需要分别记录基线。

## 对照与策略

| 控制器 | 真实操作和限制 |
|---|---|
| `passive` | 只记录原玩家，自身无托管命令。用于检查读档、采样和经济基准。 |
| `native` | 对同一原玩家使用原生自动托管命令。要以逐月资源与在研、建造和舰队变化检查实际行为。 |
| `advisor` | 带 `--steward <本机生成的 stellar_steward 目录>` 加载玩家包，不执行托管命令。检查装载和脚本错误。 |
| `reference` | 原生托管，加载与策略组相同的预算与科技倾向文件，保持专用标记关闭。 |
| `steward` | 开启原玩家的实验预算、经济计划与科技选取权重。所有费用、抽卡和建造由引擎处理。不能从标记存在推出 AI 确实执行了这些建议。 |
| `shields`、`barrage`、`energy` | 在策略组基础上每组只测试一种装备或学说偏好。仅在前提、政策合法性和冷却允许后切换，记录尝试、跳过以及回读结果。 |

在私有测试模组中，程序从节点自己的原始科技文件生成同相对路径的局部镜像，只给既有 AI 权重追加标记条件。启动前核对移除新增段后原字节完全一致。经济方案采用附加预算和子计划。**测试策略不是玩家包的自动代打功能。** 任何游戏中实际获得的难度修正、对手异常、玩家目录串写或脚本异常都需要复核。整体 `certified` 保持关闭。即使危机字段 `challenge_won` 为真，仍需独立审核无加成、路线实际执行和外援情况。

```powershell
python -B -m lab run $node contingency $key --months 720 --controller reference --tag cmp01
python -B -m lab run $node contingency $key --months 720 --controller steward --tag cmp02
python -B -m lab audit "$node\profiles\cmp02"
python -B -m lab compare "$node\profiles\cmp01" "$node\profiles\cmp02"
```

720 个月覆盖开局至 2260 年，仅是 2250 后十年的观察窗口。尚未结束时延长到 900、1200 个月或更久再独立跑，最长 2400 月。超时可调整 `--timeout` 秒数。不同长度、提前灭亡、重抽随机流、不同基线或月份不齐的两局，不能拼成完整配对结果。仅有统一的开局哈希也不足以说明差异全由策略导致。

## 自动采集与差分

### 多国对照与经济探针

仅供隔离测试节点使用。以下两种模板运行 2 至 12 个月，支持 `passive` 和 `native`。

```powershell
python -B -m lab run $node panel $key --months 12 --controller native --tag galaxy01
python -B -m lab run $node sensors $key --months 12 --controller native --tag probes01
```

`panel` 根据初始存档的政体、起源、殖民地数、国民理念和思潮选择可以唯一识别的常规国家。仅为这些国家加实验标记，保留各国的原生控制关系。每次收到完整月报后按国家分别封存预测，回读时重新验证国家、历法、预测程序和结果，并以独立的原玩家月报交叉核对。相邻两期总收入或支出同向变化时，趋势预测沿用较小的变化。比较 `failed`、`corrected`、`fixed` 和 `worse`，分开记录原始超差、修正后超差、改善与新增超差。日志读取时下一帧已在同一缓冲区的条数记入 `late`。同一银河中的多个国家共享环境，无法代替独立开局。此处检验月结，不能用于证明训练策略改变了游戏结果。

`sensors` 额外记录月初、月末的国家收支分类、人口、劳动力、稳定度和殖民地生产与维护。分类项可能嵌套，不应相加作总额。后续重跑能检验假设，无法恢复旧日志没有记录的数据。

### 逐日核对订单与重复实验

如第一局保留了匹配的年末自动存档，工具会额外检查玩家采矿站、轨道天体、矿藏的双向引用、完工事件和开局与年末的议会特质。符合条件时，`with_production` 单独报告新采矿站第一次结算的产出修正。仅估算矿物矿藏及太空矿工修正，后续月份恢复用已观测的净额。多矿藏同日完工、月初完工或无法确认的项目不估算。缺少年末档时仍保留支出预测。

独立节点可用同一存档做最长 12 个月的受控实验。以下命令沿用前文的节点和基线变量，每次使用新的运行名。

```powershell
python -B -m lab run $node orders $key --months 12 --controller native --tag trace01
python -B -m lab run $node orders $key --months 12 --controller native --tag trace02 --orders-from trace01
python -B -m lab audit "$node/profiles/trace02"
```

第一局保留月初脉冲、每日库存、行动和完工记录。第二局启动前，工具从第一局提取有证据的一次性费用并锁定计划。每月同时记录原预测与扣减计划费用后的预测，结果见 `order_forecast`。每次复核都需要保留原实验目录、同版本实验程序和游戏数据。该方法只用于同一开局与控制器的重复实验，不推断任意文明未来会下相同订单。

开工指令、施工计数增加和同日价格吻合时记录站点支出。工程船和地块障碍采用费用、基础工期、完工事件和数量变化交叉推断。其他修正、加速、退款和同日多单可能阻止匹配。月初以当天脉冲库存为起点，避免把月收入抵消成支出。只接纳能被这些规则解释的付款。不得把事后读到的月末净额输入当月预测。

单局报告中的 `economy.stock_gaps` 按时间展示前 12 项无法解释的库存变化。数值为库存实际变化减去期末净额。完整计数见 `signals.unexplained_stock_delta`。仅凭差额无法判定具体操作。

对照报告的 `failed` 统计两组差值预测超差的次数。`calibration.failed_by_run` 按命令参数顺序分别统计两组在共同月份的预测超差次数。`masked_rows` 记录差值合格但至少有一组单独超差的项目数，`first_masked` 给出首例。检查差值看 `difference_ok`，检查逐组预测看 `predictions_ok`，没有完整月份时两者均为假。

- 进入游戏后验证隔离日志、版本、原玩家标记。按开局、接管次日、年度和终点检查难度状态。舰队单独统计自有机动军舰。船坞报告为基础槽位，未减去正在使用和被占领的槽位。
- 保留开局和每月快照，覆盖 14 项资源的库存、净额、收入、支出以及 11 种资源的报价探针。报价本身不保证有资格成交，更不意味着不涨价。
- 启动前固定规则哈希与实验日程。每次完整快照自动生成下一期预测并写入只追加的 `forecasts.jsonl`。若下一帧已同批进入系统缓冲，另计 `late_buffered`。即使没有积压，也无法证明游戏内部没有先运行下一帧。
- 基准预测为期初净额，实际值是下次库存减本次库存。绝对误差不超过 0.05 或相对误差不超过 0.1% 视为吻合。月底净额仅用于诊断。报告分别统计流量恒等式异常、与次月净额吻合、以及仍无法解释的库存差。调仓、交易、费用、封顶、损失等要用额外事件或对照验证。
- 每个超差条件保留只含必要数值的私有回归样本。将能稳定复现并经隐私检查的小样本纳入公开测试。保留首次失败，即使下次模拟通过也不覆盖。若原玩家被消灭，最后一个尚未结算的预测不计入误差。
- 采集异常时，节点只结束自己创建的子进程。失败任务置于搁置状态。标记文件或进程锁异常遗留应先核对原工作进程与隔离目录归属，避免进程交叉写入。未经确认不重新分派。

## 多节点

仅在已授权且具备各自运行条件的节点上使用。队列需要可靠的共享存储、同步时钟、同卷原子硬链接和一致的文件可见性。普通云盘同步目录不满足要求。共享队列只含允许字段、状态和精简回执，工作节点需分别导入相同基线。节点与队列必须位于可信访问范围内。

```powershell
$q = 'D:\SST-Queue'
$id = (python -B -m lab submit $q contingency $key --months 720 --controller steward --replicate 1 | ConvertFrom-Json).job
python -B -m lab work $node $q node01 --limit 1
python -B -m lab status $q $id
```

过期任务用 `recover` 检查并搁置。确认旧子进程不再运行才可 `retry`。同一参数重复提交会返回原任务号。更换 replicate 只改任务标识，变更开局必须另换基线。用 `python -B research/batch_replay.py` 可测试多个工人共同消费匿名结算反例，不需要 Steam，也不会运行游戏。
