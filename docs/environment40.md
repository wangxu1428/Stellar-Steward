# 4.6.2 环境复核

在仓库根目录使用 Python 3.12 与 NumPy。游戏原文、生成数据库、日志、实验存档、训练输入和模型留在本地。数据库含原版脚本字段，请勿上传至仓库。新建数据库需要空闲文件名。

## 本体结构

```sh
python -B -m research.atlas40 "$GAME" "$OUT/local.sqlite"
```

`files` 以相对路径、类型和 SHA-256 记录来源。脚本范围见 ROOTS。按 `fid,n` 读取 node 可还原非注释词元，parent 指向上一级。标量、无名列表项、重复键和比较符保留顺序。label 仅索引本地化键。component 保留两个 CSV 的行，包含标题和注释。inventory 只登记元数据。脚本词元往返检查无法证明游戏接受语法或执行语义相同。

在 symbol 查看按类型提取的定义。expansion 记录一层显式内联参数生成的名称及模板位置。link 状态表示指定类别内的名称匹配结果。bound 是具体调用点的一层参数代入结果，保留模板原引用。未展开动态作用域、隐式引擎效果、全量宏递归、DLC 生效条件或模组加载顺序。

```sql
SELECT kind, count(DISTINCT name) FROM symbol GROUP BY kind;
SELECT * FROM unresolved ORDER BY status,path,line;
SELECT f.path,n.line,n.k,n.op,n.v FROM node n JOIN files f USING(fid)
WHERE n.k='empire_size_pops_mult' ORDER BY path,line;
```

## 结算验证

1. 用 `python -B -m unittest research.test_atlas40 research.test_settlement40 lab.test_holdout40 lab.test_accept40` 运行本轮回归。
2. 在独立 A100 进程运行 `python -B -m research.oracle40`。标准输出为 JSON。保存为 oracle.json 时追加 sha256 对象，包含本次实际使用的 dynamic28.py 和 oracle40.py 源字节摘要。复核器校验摘要与运行矩阵，不能验证外部回执来源。不要和 GPU 密集任务争抢资源。
3. 实验使用专用离线测试节点。先从已有 win36a 和 win36b 实验档登记预测，再使用同版本、同实验种子的两个新配置运行 lab.window36。每组间隔 63 个月，共跑 84 个月，分别采用 FL 和 LF。保留完整日志，禁止使用玩家档。
4. 以下命令假设环境已具备上述实验资料，以及 def30a 至 def30d 的历史记录。先登记，等两组结束后才评分。将评分 JSON 保存为 settled.json，复核会重新读取原始实验记录。

```sh
python -B -m lab.holdout40 "$PROFILES" "$OUT/plan.json" --register 63
python -B -m lab.holdout40 "$PROFILES" "$OUT/plan.json" --score "$FL" "$LF" > "$OUT/settled.json"
python -B -m lab.accept40 "$OUT" "$GAME" "$PROFILES" "$OUT/local.sqlite" "$FL" "$LF"
```

仿真按 12 个月岗位延迟进行合成压力测试，科技在下一决策窗口生效。旧模型观测不含完整施工队列，短窗口下部分状态不可区分。简单合金与科研目标没有覆盖矿物断供、普通施工成本、真实战争或终局。实验测量的是同一实验档按不同顺序开放岗位容量的净流量差。原仿真的抽象科研单位与物理学研究不能直接互换。复核仅输出证据及其适用范围，不能授予全游戏训练标签。
