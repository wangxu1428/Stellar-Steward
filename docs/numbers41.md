# 本体数值复核

本工具读取本机游戏目录，不需要把游戏本体、存档或模型复制到计算卡。生成数据库、网站和探针日志包含本机材料，请只保存在本地。使用 Python 3.12、项目实验环境与两份新的隔离配置。以下命令中的 GAME 为安装目录，NODE 为事先配置好的专用实验节点，KEY 为该节点实验种子的 SHA-256。不要使用玩家档。

## 构建与复核

在仓库根目录运行。起始库文件和输出目录需要使用新路径。不要让探针与玩家游戏并行。先检查安装版本和实验节点是否匹配。

```sh
python -B -m research.atlas40 "$GAME" "$WORK/initial.sqlite"
python -B -m research.numbers41 "$WORK/initial.sqlite"
python -B -m lab.values41 "$NODE" "$KEY" num41a "$WORK/initial.sqlite"
python -B -m lab.values41 "$NODE" "$KEY" num41b "$WORK/initial.sqlite" --literals
python -B -m lab.catalog41 "$GAME" "$OUT" "$NODE/profiles/num41a" "$NODE/profiles/num41b"
python -B -m lab.browse41 "$OUT/catalog.sqlite" "$OUT/browse.html"
```

如果两个剖面已经完成，可以直接重建最后两步。工具会检查安装文件摘要、实验来源、脚本和观测条数。初始库和最终库必须从同一批文件及同一词法器生成。数值用有理数保存，浮点列用来排序。作用域优先使用文件内声明，未定位不补零。引用宏只展开一层显式调用。模板参数和运行时脚本值须结合当前局势判断。

## 查询示例

```sql
SELECT text,name,path,line,k,v,exact,measured,ancestry
FROM cn_numbers WHERE name='tech_galactic_halls';
SELECT * FROM overrides;
SELECT * FROM readback WHERE matched=0;
SELECT name,field,csv_value,ods_value FROM weapon
WHERE status NOT IN ('equal','both_blank');
```

页面仅列词法上同层与外层的显式条件，不解释分支执行、触发优先级、加载顺序或数值的最终含义。名称、颜色、ID 和列表里的数字可能仅是标识。实机读数为隔离配置的脚本值输出，重复写法复用观测。原版最终产出、行为与战斗仍需单独实验。

## 精度实验

research.threshold41.histogram 接收最终 SQLite 连接，返回只有运算符、定点阈值和出现次数的聚合列表。可将此列表编码为 JSON，通过标准输入传给独立 A100 上的 `python -B -m research.threshold41`。比较整数基准与四种浮点格式，在等于阈值以及两侧不同距离取点。该实验只检查数值表示，不能估算真实对局里的决策错误率。
