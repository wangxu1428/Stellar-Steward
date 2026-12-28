# 群星自动测试台

## 连续换月与八项独立实验

以下命令从仓库根目录执行。NATIVE、RULE、LEARNED 是三个相同开局、不同控制器的 4.6.2 十年实验目录。SAVE1 至 SAVE3 是三份终盘存档。GAME 是安装目录。实机文件只在本地读取。最后一条需要 CuPy 和 NVIDIA GPU，只生成合成数据。

~~~sh
python -B -m research.trace23 NATIVE RULE LEARNED --repeats 12
python -B -m lab.wake23 NATIVE RULE LEARNED
python -B -m research.shards23 NATIVE RULE LEARNED
python -B -m research.frozen23 NATIVE RULE LEARNED --repeats 4
python -B -m lab.checkpoint23 NATIVE RULE LEARNED
python -B -m lab.assets23 --game GAME --repeats 9
python -B -m lab.routes23 SAVE1 SAVE2 SAVE3
python -B -m research.check23
~~~

### 选择重算方式

逐月回放用 month23.Monthly.settle。局部事件用继承的 update。船坞参数不变时，同一候选在相对月份 t 的新账本等于旧账本加库存差，再加 t 乘以扣除战争消耗后的净收支差。施工与船期按相对日期计，不能直接把旧计划的第 2 月当作新计划的第 1 月。增援目标只限制候选资格。订单、预付、缺口和选择仍逐项重评。船坞参数变化重建船期和现金流。切换规则、模板、成员或行顺序必须重建缓存。settle 与 update 都要求一个缓存由一个写入者负责。

trace23 同时比较旧全算、旧缓存、只平移、平移加时间维重排、开启计时、重排后全算。每组从首月独立建表，差分校验在计时外完成。TickWindow 可选，按每个时间窗内的实测延迟报告分位数，未在常规换月开启。

GPU 一组 32 个线程处理一个候选的 25 个结算时点。保持有符号 64 位整数及负数向下取整。check23 比较完整数组并轮换执行顺序。若事先知道船坞、建设和增援目标将大面积变化，可对批量独立情景用 warp23.rebuild(planner, raw) 直接返回完整状态。它不修改已有缓存。切勿把该结果当成已发布的新版本。

### 其余六项的边界

- wake23 按完工钩子的实测日期安排派生复核，取消和改期校验世代号。适合每日稀疏触发，按月扫描通常更快。
- shards23 固定顺序发布同月结果，只并行互不反馈的独立面板。frozen23 为六组策略共用只读输入，区分输入内存与完整推演的峰值。
- checkpoint23 仅在独立临时数据库做事务中断、恢复和损坏实验，验证需要源记录。不会迁移或改写正在运行的数据库。
- assets23 只缓存科技目录，按版本、解包层顺序与内容重新核对，未实现压缩包或 replace_path。
- routes23 复用同一快照下的最短路，逐条独立断边。预算耗尽返回待继续，完成后的空路径才表示不可达。图或船厂归属变化后重建。

## 五项决策联动实验

在根目录运行以下命令。最后一条需要同一开局、三个不同控制器的本地 4.6.2 实验目录。日志不会发送至 GPU。

~~~sh
python -B -m unittest research.test_linked22 research.test_propagate22
python -B -m research.check22
python -B -m research.replay22 PATH_NATIVE PATH_RULE PATH_LEARNED
~~~

linked22.Planner 对每个帝国独立枚举 27 种组合。现岗位为不变、采矿或铸造，项目为不建、矿场或铸造厂，增援为零至两艘。按 24 个月的首次资金缺口、目标范围内的增援数和用卖价估算的期末资产依次排序。没有全程可负担的组合时，decision 返回缺口月份和空提案。排名只覆盖枚举的选择。

输入是带行维度的有符号整数数组。stock、net 按矿物、能量、食物、合金、消费品、贸易的顺序，以千分之一单位表示。buy、sell 是前五项的千分位报价，零代表不可用。cap 是每月成交整单位上限。jobs 为可调度组数、矿工和铸造岗位空缺组数，每组 100 人口单位。sites 为矿场和铸造两个项目的可用标记。yard 为并行船位、剩余军容、排队天数、航行天数。demand 是额外的月度合金、能量、消费品支出，不能再次计入既有维护。target 为最多两艘的增援目标。

项目在开局支付并预留独立劳动力，完工后的下次结算才贡献净产出。舰艇按开工扣款、下水后计维护、到达日验收。月单采用固定报价，每种商品先估最低采购量，贸易不足时按固定顺序卖出安全盈余，首期不能借用未来成交收入。未模拟成交冲击、抢单、跨月改价或敌方反应。

propagate22.Board 接收按市场分组的固定成员列表与输入数组。调用 read 获取版本和提案，再将版本传给 apply。变化可以只替换某个帝国的一行输入，也可更新整个组或全部组的报价。多组一起校验后才发布，旧版本、重复范围和非法输入都会拒绝。帝国归属或市场成员变化后重建。市场共享关系必须由调用方提供。没有内生价格反馈。

对照程序保留 4.6.2 日志的库存、收支与买卖报价。在同一开局另用首都岗位和船坞系统做上界检查。十年敏感性试验单独假设可调两组人、两种岗位各一组空缺、各一个候选项目、一个船位、四点军容、14 天排队、65 天航行、每商品最多五单位月单。建造和舰艇参数来自 industry14 的示例。记录到动员或战争模式时增援目标设为二，战争模式另施加 runway18 的中等压力。缺失模式保留为未知。各组日期独立，不将未来库存用作当期输入。结果是条件提案，未直接驱动游戏。

## 固定情景下比较备选方案

运行 `python -B -m research.branch21` 可做八组校验。测试输入为 65,536 行独立开局，每行有 128 个训练冲击和 128 个留出冲击。对照为 fast20 加速路径。校验同时覆盖原样、单行、分块边界和全部替换。输出中的 setup 为每个种子建表一次的耗时，在该种子多行结果中重复标示。

要对同一批随机情景提问，可以用 `Branches(cp, x, seed)` 冻结原始开局，然后反复调用 `evaluate(proposal, seed)`。返回值是变化行数和完整的五组结果。每次和初始开局比，不沿用上一次提案的输出。行号决定冲击归属。换种子、行序、模型版本、设备或调用流时重新建表。仅在行与行之间互不影响时使用。若价格或政策作用于全银河，须先将其影响传递到所有关联行。

只对变化行打包重算。末批不足 1,024 行时复制有效行补齐，保持 CuPy 的浮点求和顺序，只写回有效行。吞吐统计须区分新情景与固定情景复算，重复行不得折算成新吞吐。

资源预测使用 `research.rolling21.RollingBudget(model, resource)`。每个帝国、资源、策略分别建实例。向 push 传连续的整数月份和已验证的当月收支记录。首月仅初始化，开局政策切换仍用 replay19。不能跳过实际发生但预测迟到的月份。修订历史或更换规则时，用相应的连续原始窗口重建。

## 船坞与目标星系的静态距离

`lab.lanes21.read(path)` 只接受实验室 4.6.2 文本存档，返回有向图、普通帝国各自的船坞系统与军用舰队位置，以及缺失位置计数。边长采用百万分之一存档长度单位。通过 reverse 建反向邻接表，再用 screen 批量求最近的船坞系统。相同距离优先系统编号小者。查询结果只在当次调用中共享。图更新须重建邻接表。

`lab.closures21.stress(edges, groups)` 每次切断一对星系间所有双向连接，对照独立多源搜索。结果仅用于实验室几何筛选。没有引入边境权限、FTL 抑制、虫洞或网关、星系内位置和船速，不能写入实际到达日。

## 128 次冲击的固定批次实验

在项目根目录运行。每个开局的 128 个训练样本和 128 个留出样本来自两个独立随机流。对照使用 campaign19 的完整优化组合。一次推演按一次开局冲击计数。

~~~sh
python -B -m research.fast20 --verify --continuous 24
python -B -m research.fast20 --verify --continuous 24 --boost
~~~

常规路径每个线程束处理一列 128 个值，每个线程保留四个值。排序后保留最低 12 项，均值交给相同的 CuPy 归约。相同开局、相同留出动作复用同一列的排序结果。船坞达到保守库存界限时直接采用产能上限，维修成本仅在二进制幂倍数上使用精确乘加。训练不丢弃候选。

可选的 --boost 在独立流中准备下一批冲击，并对循环内固定除数使用两次余数校正。只对有界合成输入做过验证。不要把近似倒数直接当作除法替换。验证先测 512 种动作三元组，再按相反顺序交替计时八组，逐位比较动作、训练分数和留出分数，最后连续运行。不同设备和 CuPy 版本都需重新验证。控制组合与基线实现均保留。

实机回放可对冻结的 replay19 模型使用 research.lazy20.predict。接口与 replay19.predict 相同。按所选规则读取指标，异常输入回到原校验逻辑。训练仍需完整候选特征。

## 18 个月战争推演与精度验收

需要原生 CUDA 设备及兼容的 CuPy。以下入口只使用合成输入，不依赖游戏或模型文件。建议先跑配对验收，再运行单批。两轮消融单独计时，包含被淘汰的实验选项。

```powershell
python -B -m research.campaign19 --verify --rounds 8
python -B -m research.campaign19
python -B -m research.speed19 --phase 1
python -B -m research.speed19 --phase 2
```

每批 65,536 个开局，训练和复验各 128 组冲击。每个开局先对所有合法行为评分。复验只需要三套策略已经选择的行为，重复选择共享同一冲击下的效用。每条冲击路径只计一次，不能再乘以动作数。最终入口保留双精度，用原有顺序汇总，禁止合并浮点乘加。八轮验收按种子交替先后，比较选择、训练均值、训练尾部、复验均值及复验尾部。另计十二轮包含生成和汇总的持续吞吐。

批量打分可用 `python -B -m research.graph19 <war17.npz>` 复测固定形状的 CUDA Graph。每次复制新的输入并验证合法性，固定权重和显存池，模型更新需重建图。另用 `python -B -m research.infer19 --frozen <war17.npz>` 比较低秩合并、投影精度和两次训练的教师复用。不要把已有特征的投影速度与新输入端到端速度混算。

## 五类合成决策训练

训练使用 NumPy 和与本机 CUDA 环境匹配的 CuPy。输出路径须为尚未创建的独立目录。下列命令均在项目根运行。

```powershell
python -B -m research.fit17 --backend cuda --out work/checks/models17
python -B -m research.verify17 --models work/checks/models17 --out work/checks/verify17.json
python -B -m research.techpath17 --out work/checks/timing17
python -B -m research.rank17 --out work/checks/pair17
```

科研、建设、人口、舰船和战争经济使用各自的局势生成器和动作集。模型只接收开局特征和合法性掩码。训练目标为模拟器算出的相对效用，各领域效用单位不同。每次训练保留规则基线、同分布留出、压力留出、重新加载后的权重校验和落后次数。验证脚本分开检查跨设备重建数据和相同数据上的推断。

科研另有两条试验路线。`techpath17` 比较原特征与加入预计耗时和有效产出月份的特征。`rank17` 对合法路线两两比较，交换左右位置后再次打分并投票。`portable17.export` 将训练后的配对权重转成 JSON，`python -B -m research.portable17 pair.json` 可在仅有标准库的 CPU 节点上检查短窗口下的表现，并将逾期科技的解锁收益置零。

模拟最优命中率按所选动作的效用等于该样本全部合法动作的最高效用计算，平分也计入。它并不衡量真实战斗胜率。多国实验另行核验真实月结，当前没有向玩家自动下单，也未把训练权重写入游戏。

## 分开看三种证据

1. [游戏实验室](game-lab.md)在有正版游戏和专用配置的 Windows 节点运行。月初预测先写盘，下一次结算再核对。按危机结束、核心归属与本国存续判断通关。即使面板战力很高，也不代表通关。
2. 云端 L4 执行合成场景。industry14 测岗位、施工、科研和造舰排程，pressure14 测战损、库存、船坞排队和抵达，ledger14 测月单与收支。每批使用新种子。跨设备逐字段比较，前两项另用标量实现抽查，账本用标量实现全量比较。设备结果一致只说明实现相符。
3. 攻略、推荐路线与玩家经验用于提出待测假设。缺失的玩家操作保留为空。相同初始存档的不同策略分支属于同一组，不拆进训练集和独立验证集。保留失败与观测截止样本。

## 本地验证

仓库根目录使用 Python 3.10+ 和 NumPy 运行下列测试。无需申请 GPU。

```sh
python -B -m unittest discover -s lab -t .
python -B -c "from pathlib import Path; import unittest; unittest.main(module=None, argv=['unittest']+['research.'+p.stem for p in sorted(Path('research').glob('test*.py'))])"
python -B -m research.industry14 --count 8192
```

## 云端差分

运行节点需提供已授权的可信适配器目录。nodepool.py 封装 query() 和 call(method, **params)，分别返回活动运行时列表和官方 Colab 桥接的结构化响应。适配器、授权信息和个人配置留在本地。GPU 镜像需提供 NumPy、PyTorch CUDA 和 CuPy。下列命令中的路径均需指向独立目录。

```sh
python -B -m lab.gpu14 --pool ADAPTER --ticket PRIVATE/ticket.json --out PRIVATE/short --batches 6 --count 8192
python -B -m lab.resident14 --pool ADAPTER --ticket PRIVATE/ticket.json --out PRIVATE/day
```

短测只在显式增加 --allocate 且没有活动实例、旧票据时申请一张 L4。此操作会消耗云端额度。已有票据时不加该参数。长测默认不申请新卡。若启用 --replace-once，连续三次查到空池才会尝试一次补卡，旧实例仍在、返回错误或已有补卡票据时都不重复申请。额度及回收规则由云服务决定。

长测首启固定 24 小时窗口，重启沿用原截止时间。heartbeat.json 每 15 秒记录本机存活状态，last_contact 表示云端响应，last_progress 表示最后一次实际入库。每个完成批次在 checks.sqlite 中占一行，按编号、种子、模型、字段数和源码版本校验，失败批次不会记为通过。progress.jsonl 可回查断线。将空文件 STOP 放入该次输出目录会请求远端在当前批次后结束。云端自身也有时限。脚本不删除实例，不会在空闲时制造输入事件。

云端只接收仓库内四个数值模块和测试驱动。工作负载不包含游戏文件、存档或云盘文档。运行任务时保留当前版本源码，变更应用于下一轮。用新的目录开始新的实验。
