# 群星 · 工坊与玩家反馈核查

2026-12-27 UTC 快照。优先处理三件事。托管动作要能解释费用与资格，增援要给出能否按时到场，科技与飞升要列出拿不到收益的原因。

## 样本与限制

通过 Steam Workshop Radar 的公开榜单、详情和评论接口，限定 Stellaris 应用 281990。十个查询各取 24 条，按工坊物品编号去重得 232 个候选，再按覆盖领域、订阅量和近期维护情况定向选择 40 项。榜单可能夹杂推荐位，下表按接口返回的订阅数排序，仅为抽样时点的累计规模。小众和旧版模组有助于发现特殊机制与历史反例。

36 项返回 1,495 条不同编号的公开评论，单项最多取 48 条，最早 2024-05-09，最晚 2026-12-27。其中 702 条日期在 2026-11-01 或之后。另四项的接口和详情页都未返回可读评论，原因未定。评论中包括回复、更新、致谢和反例，不能当作 1,495 个问题、独立用户或满意度调查。

下表选取 30 组工坊案例。日期链接指向采样时所在评论页及原评论编号，新留言可能使分页移动。原始内容以 Steam 为准。模组环境中的个案需要单开、组合和原版作对照。已宣布修复、旧版本和归因有争议的情况都单列，不能推断当前版本仍有同样问题。

## 工坊评论与回归设计

|领域|模组与原评论，UTC|观察或争议|建议怎样验证|
|---|---|---|---|
|经济|[4.5 Better Colony Automation: Automation Overhaul](https://steamcommunity.com/sharedfiles/filedetails/?id=3673829479) · [2026-09-09](https://steamcommunity.com/sharedfiles/filedetails/?id=3673829479&ctp=1#comment_574926533843541225)|城市与发电区划反复拆建，赤字时仍加维护。设置影响未排除。|相同增长与库存下跨月重复建议不得来回切换。赤字项先查维护和锁定设置。|
|经济|[4.5 Better Colony Automation: Automation Overhaul](https://steamcommunity.com/sharedfiles/filedetails/?id=3673829479) · [2026-07-12](https://steamcommunity.com/sharedfiles/filedetails/?id=3673829479&ctp=4#comment_577172807462590859)、[2026-08-01](https://steamcommunity.com/sharedfiles/filedetails/?id=3673829479&ctp=2#comment_583930224335427093)|要塞反复建拆，后续回复称已改升级判断。|用作回归用例，已有建筑与在建队列必须去重。|
|星堡|[Ultimate Automation 4.6](https://steamcommunity.com/sharedfiles/filedetails/?id=2250100617) · [2026-10-19](https://steamcommunity.com/sharedfiles/filedetails/?id=2250100617&ctp=4#comment_563671129707846506)、[2026-10-20](https://steamcommunity.com/sharedfiles/filedetails/?id=2250100617&ctp=4#comment_563671129707961876)|占领后叠加已排队升级，可能超过上限。回复提出此解释。|把接管、升级中和已完成分列，重算未来上限。|
|星堡|[Ultimate Automation 4.6](https://steamcommunity.com/sharedfiles/filedetails/?id=2250100617) · [2026-12-06](https://steamcommunity.com/sharedfiles/filedetails/?id=2250100617&ctp=2#comment_564801369037451771)|与 NSC、ACOT 同用时有高阶升级选择异常的反馈。|碰到扩展等级时重验槽位与模块，未知则只列条件。|
|岗位|[Automate 100% Worker Pops](https://steamcommunity.com/sharedfiles/filedetails/?id=3552752682) · [2026-04-15](https://steamcommunity.com/sharedfiles/filedetails/?id=3552752682&ctp=2#comment_800093196998680669)|格式塔科技与工业岗位没有吃到预期自动化。|普通、蜂巢、机械分表，验证能上岗的人数和投入品。|
|迁移|[! Better Performance & Utilities](https://steamcommunity.com/sharedfiles/filedetails/?id=2475302050) · [2026-10-31](https://steamcommunity.com/sharedfiles/filedetails/?id=2475302050&ctp=3#comment_568175892569796363)|玩家称手动与自动迁移都无效，根因不明。|分别记录政策、合法目的地、住房及实际到岗，不预支产量。|
|占领|[! Better Performance & Utilities](https://steamcommunity.com/sharedfiles/filedetails/?id=2475302050) · [2026-09-22](https://steamcommunity.com/sharedfiles/filedetails/?id=2475302050&ctp=3#comment_568172123492947945)、[2026-09-22](https://steamcommunity.com/sharedfiles/filedetails/?id=2475302050&ctp=3#comment_568172123492951418)|占领任意星堡误触发特殊处置对话，随后有已修复回复。|检查事件归属、目标类型与一次性触发。|
|版本|[! Better Performance & Utilities](https://steamcommunity.com/sharedfiles/filedetails/?id=2475302050) · [2026-11-26](https://steamcommunity.com/sharedfiles/filedetails/?id=2475302050&ctp=2#comment_568178113995985104)|4.6 初期有失效修正导致崩溃的报告，未复现当前状态。|发布前核对修正名和版本漂移，不能把旧帖子推为现版故障。|
|科技|[Tech Tree & Research Planner](https://steamcommunity.com/sharedfiles/filedetails/?id=3818261596) · [2026-12-06](https://steamcommunity.com/sharedfiles/filedetails/?id=3818261596&ctp=1#comment_567053171230309017)、[2026-12-07](https://steamcommunity.com/sharedfiles/filedetails/?id=3818261596&ctp=1#comment_567053171230393940)|扩展前置写法使图解析中断，次日回复称 1.4.6 已兼容。|未知表达式单独标注，不能静默放行或把整条路线清空。|
|界面|[Tech Tree & Research Planner](https://steamcommunity.com/sharedfiles/filedetails/?id=3818261596) · [2026-10-25](https://steamcommunity.com/sharedfiles/filedetails/?id=3818261596&ctp=4#comment_572678840008141752)、[2026-10-25](https://steamcommunity.com/sharedfiles/filedetails/?id=3818261596&ctp=4#comment_572678840008145946)|F4 科技树入口消失，回复提到 UIOD 与暗蓝 UI 修正。|保留法令入口，核验两种加载顺序。|
|科技|[香草科研助手-Vanilla Research Helper](https://steamcommunity.com/sharedfiles/filedetails/?id=2841481791) · [2026-04-11](https://steamcommunity.com/sharedfiles/filedetails/?id=2841481791&ctp=1#comment_802344445710370216)、[2026-06-16](https://steamcommunity.com/sharedfiles/filedetails/?id=2841481791&ctp=1#comment_564785528365582618)|玩家希望屏蔽重复科技，仍看到第一张重复卡。|将首次解锁、可重复与已重复分列，先验证模型能否识别次数。|
|起源|[Plentiful Traditions 4.x](https://steamcommunity.com/sharedfiles/filedetails/?id=1311725711) · [2026-12-17](https://steamcommunity.com/sharedfiles/filedetails/?id=1311725711&ctp=1#comment_591824008842868165)|4.6.2 荒野首月缺生物质，玩家提供开关模组对照。|首月检查特殊资源与文件冲突，普通经济模型不能直接沿用。|
|附庸|[Plentiful Traditions 4.x](https://steamcommunity.com/sharedfiles/filedetails/?id=1311725711) · [2026-09-30](https://steamcommunity.com/sharedfiles/filedetails/?id=1311725711&ctp=5#comment_591816934841994319)、[2026-10-04](https://steamcommunity.com/sharedfiles/filedetails/?id=1311725711&ctp=5#comment_591817300395473458)|协议有额度而地产槽消失，回复建议试新版。|协议、星球可用槽与已占槽分开显示，复测新版。|
|补员|[! Reworked Advanced Ascension](https://steamcommunity.com/sharedfiles/filedetails/?id=1199002146) · [2026-12-25](https://steamcommunity.com/sharedfiles/filedetails/?id=1199002146&ctp=1#comment_358763441346919543)|特定飞升后补舰成为多个单舰队，未自动合并。|下水、在途、已归队分开，未合并不重复预订。|
|生物舰|[NSC3](https://steamcommunity.com/sharedfiles/filedetails/?id=683230077) · [2026-11-28](https://steamcommunity.com/sharedfiles/filedetails/?id=683230077&ctp=2#comment_565926583457587918)、[2026-11-27](https://steamcommunity.com/sharedfiles/filedetails/?id=683230077&ctp=3#comment_565926314183501943)|探索舰上限疑似不随科技提升，回复未确认阻断条件。|用当前舰型的真实上限，未知时暂停增援推荐。|
|战术|[Amazing Space Battles](https://steamcommunity.com/sharedfiles/filedetails/?id=1878473679) · [2026-12-27](https://steamcommunity.com/sharedfiles/filedetails/?id=1878473679&ctp=1#comment_591824723217999881)、[2026-12-27](https://steamcommunity.com/sharedfiles/filedetails/?id=1878473679&ctp=1#comment_591824970797025813)|远程电脑仍可能冲近，回复提出配置问题的可能。|分开比较接敌距离、电脑行为与纸面伤害。|
|战争|[Fleets Win Wars](https://steamcommunity.com/sharedfiles/filedetails/?id=3405506592) · [2026-07-01](https://steamcommunity.com/sharedfiles/filedetails/?id=3405506592&ctp=1#comment_564787031070305412)、[2026-06-22](https://steamcommunity.com/sharedfiles/filedetails/?id=3405506592&ctp=1#comment_568163851455114441)|特定战争结束逻辑被报崩溃，含 4.4 旧反馈。|不接管停战与投降，用观察模式试算战争结果。|
|战争|[Stellar AI](https://steamcommunity.com/sharedfiles/filedetails/?id=3610149307) · [2026-11-12](https://steamcommunity.com/sharedfiles/filedetails/?id=3610149307&ctp=5#comment_574932244729281074)、[2026-11-13](https://steamcommunity.com/sharedfiles/filedetails/?id=3610149307&ctp=5#comment_574932244729419426)|出现少量弱舰队不断进攻的反馈，回复提及夺回行星优先级。|把分批战损与等待集结的机会成本并列。|
|岗位|[Stellar AI](https://steamcommunity.com/sharedfiles/filedetails/?id=3610149307) · [2026-12-10](https://steamcommunity.com/sharedfiles/filedetails/?id=3610149307&ctp=2#comment_574934781721228483)、[2026-12-10](https://steamcommunity.com/sharedfiles/filedetails/?id=3610149307&ctp=2#comment_574934781721246410)|矿工被显示成采气者，新版回复确认修正。|同时核对岗位标识、资源、图标及本地化。|
|交通|[Smarter Hyper Relays: Improved AI (shrimpAI)](https://steamcommunity.com/sharedfiles/filedetails/?id=2815767345) · [2026-10-31](https://steamcommunity.com/sharedfiles/filedetails/?id=2815767345&ctp=1#comment_564797873721698814)、[2026-12-03](https://steamcommunity.com/sharedfiles/filedetails/?id=2815767345&ctp=1#comment_564801048991071447)|废弃中继可能让同星系重复建设，更新说明称已处理。|区分完工、废弃及未接通节点，以抵达时间评估修复。|
|外交|[附庸优化 - Better Subject](https://steamcommunity.com/sharedfiles/filedetails/?id=3490805187) · [2026-01-02](https://steamcommunity.com/sharedfiles/filedetails/?id=3490805187&ctp=1#comment_689745580010915178)、[2025-06-05](https://steamcommunity.com/sharedfiles/filedetails/?id=3490805187&ctp=3#comment_603032266030984062)|未觉醒堕落帝国可进行常规外交，是否符合模组设计待确认。|外交资格随国家类型、觉醒与模组规则变化。|
|情报|[Ethics and Civics Classic 4.6 (Absolute Ethics WIP)](https://steamcommunity.com/sharedfiles/filedetails/?id=1100284147) · [2026-12-27](https://steamcommunity.com/sharedfiles/filedetails/?id=1100284147&ctp=1#comment_613216824214212894)|有玩家报告情报行动列表重复。|按对象和行动标识去重，保留不同有效目标。|
|领袖|[More Events Mod](https://steamcommunity.com/sharedfiles/filedetails/?id=727000451) · [2026-12-17](https://steamcommunity.com/sharedfiles/filedetails/?id=727000451&ctp=2#comment_743820496266609439)、[2026-12-17](https://steamcommunity.com/sharedfiles/filedetails/?id=727000451&ctp=1#comment_743820496266615870)|事件领袖未成为候选人，回复指出存在资格标记。|候选资格先于领袖收益排名。|
|领袖|[! Dark Blue UI Remake](https://steamcommunity.com/sharedfiles/filedetails/?id=2411818376) · [2026-12-07](https://steamcommunity.com/sharedfiles/filedetails/?id=2411818376&ctp=1#comment_568179071588187462)、[2026-12-08](https://steamcommunity.com/sharedfiles/filedetails/?id=2411818376&ctp=1#comment_568179071588250518)|重刷后候选池空，另一方未复现并提到刷新周期。|把等待刷新与永久不可招募分开。|
|界面|[!!!Universal Resource Patch 2.4+](https://steamcommunity.com/sharedfiles/filedetails/?id=1595876588) · [2026-11-10](https://steamcommunity.com/sharedfiles/filedetails/?id=1595876588&ctp=2#comment_568176624311423143)、[2026-11-10](https://steamcommunity.com/sharedfiles/filedetails/?id=1595876588&ctp=2#comment_568176624311425118)|扩展资源栏下方被裁切，调整高度后有人报告恢复。|不同分辨率、缩放和额外资源下逐行检查。|
|游牧|[Full Tiny Outliner](https://steamcommunity.com/sharedfiles/filedetails/?id=2948301103) · [2026-08-05](https://steamcommunity.com/sharedfiles/filedetails/?id=2948301103&ctp=3#comment_583930562168839680)|驿站分组确认框遮挡右侧列表。|无固定星球或无家园时均保留可关闭入口。|
|界面|[More Council Seats](https://steamcommunity.com/sharedfiles/filedetails/?id=3850154957) · [2026-12-09](https://steamcommunity.com/sharedfiles/filedetails/?id=3850154957&ctp=3#comment_562549882736390547)、[2026-12-09](https://steamcommunity.com/sharedfiles/filedetails/?id=3850154957&ctp=2#comment_562549882736395088)|多模组组合下人口或军队窗口错位，尚不能锁定单一原因。|原版、界面模组单开、组合开启三组对比。|
|文明|[More Council Seats](https://steamcommunity.com/sharedfiles/filedetails/?id=3850154957) · [2026-12-25](https://steamcommunity.com/sharedfiles/filedetails/?id=3850154957&ctp=1#comment_743821210433924652)|一例失控机仆创建时崩溃的反馈。|单独核查特殊国民理念和开局资格，不归因为通用故障。|
|考古|[Minor Artifact Quality of Life](https://steamcommunity.com/sharedfiles/filedetails/?id=3629606562) · [2026-06-20](https://steamcommunity.com/sharedfiles/filedetails/?id=3629606562&ctp=1#comment_571541539431443701)、[2026-06-20](https://steamcommunity.com/sharedfiles/filedetails/?id=3629606562&ctp=1#comment_571541539431444004)、[2026-06-21](https://steamcommunity.com/sharedfiles/filedetails/?id=3629606562&ctp=1#comment_571541539431470640)|自动逆向工程的重复结果受到质疑，回复说明调用原版事件。|分离触发频率与奖励池，保留其他模组干扰项。|
|操作|[Automatic Starbase Conformity](https://steamcommunity.com/sharedfiles/filedetails/?id=3850699006) · [2026-12-10](https://steamcommunity.com/sharedfiles/filedetails/?id=3850699006&ctp=1#comment_568179382279116444)、[2026-12-10](https://steamcommunity.com/sharedfiles/filedetails/?id=3850699006&ctp=1#comment_568179382279125143)、[2026-12-11](https://steamcommunity.com/sharedfiles/filedetails/?id=3850699006&ctp=1#comment_568179382279193003)|玩家珍视免拆星堡的便利，也询问何时能看到变化。|异步动作显示范围与预计完成窗口，避免重复操作。|

## 另查的玩家社区

共 27 组，35 个不同链接（同一条工具反馈跨两个主题），含讨论、攻略和版本说明。另见[经济与托管](economy.md)、[舰队与战争](war.md)、[科研与飞升](research.md)。各组可与工坊案例重叠。无法读取的论坛正文未作为证据，部分贴吧案例仅可核对索引中的楼层内容。

## 取样的 40 个模组

|模组|订阅数|更新日期|评论样本数|所取评论日期|
|---|---:|---|---:|---|
|[UI Overhaul Dynamic](https://steamcommunity.com/sharedfiles/filedetails/?id=1623423360)|1,280,986|2026-12-02|—|未返回可读评论|
|[Gigastructural Engineering & More (4.6)](https://steamcommunity.com/sharedfiles/filedetails/?id=1121692237)|581,289|2026-12-23|—|未返回可读评论|
|[Planetary Diversity](https://steamcommunity.com/sharedfiles/filedetails/?id=819148835)|517,235|2026-11-29|—|未返回可读评论|
|[Real Space 4.0](https://steamcommunity.com/sharedfiles/filedetails/?id=937289339)|446,414|2026-12-18|48|2026-11-10 至 2026-12-24|
|[NSC3](https://steamcommunity.com/sharedfiles/filedetails/?id=683230077)|419,606|2026-11-27|48|2026-11-24 至 2026-12-25|
|[More Events Mod](https://steamcommunity.com/sharedfiles/filedetails/?id=727000451)|391,714|2026-11-29|48|2026-11-25 至 2026-12-25|
|[!!!Universal Resource Patch 2.4+](https://steamcommunity.com/sharedfiles/filedetails/?id=1595876588)|364,455|2026-10-29|48|2026-04-22 至 2026-12-26|
|[! Reworked Advanced Ascension](https://steamcommunity.com/sharedfiles/filedetails/?id=1199002146)|322,119|2026-12-13|48|2026-11-03 至 2026-12-25|
|[! Core Framework of Kasako](https://steamcommunity.com/sharedfiles/filedetails/?id=2466607238)|318,389|2026-12-20|48|2026-09-22 至 2026-12-23|
|[! Better Performance & Utilities](https://steamcommunity.com/sharedfiles/filedetails/?id=2475302050)|277,307|2026-12-20|48|2026-08-03 至 2026-12-20|
|[Guilli's Planet Modifiers and Features](https://steamcommunity.com/sharedfiles/filedetails/?id=865040033)|274,678|2026-12-26|48|2026-10-01 至 2026-12-27|
|[! Dark Blue UI Remake](https://steamcommunity.com/sharedfiles/filedetails/?id=2411818376)|264,469|2026-12-20|48|2026-10-28 至 2026-12-19|
|[Amazing Space Battles](https://steamcommunity.com/sharedfiles/filedetails/?id=1878473679)|246,870|2026-11-26|48|2026-11-26 至 2026-12-27|
|[Ethics and Civics Classic 4.6 (Absolute Ethics WIP)](https://steamcommunity.com/sharedfiles/filedetails/?id=1100284147)|208,849|2026-12-22|48|2026-12-16 至 2026-12-27|
|[Plentiful Traditions 4.x](https://steamcommunity.com/sharedfiles/filedetails/?id=1311725711)|190,387|2026-11-29|48|2026-09-24 至 2026-12-17|
|[Guilli's Technologies](https://steamcommunity.com/sharedfiles/filedetails/?id=1793768254)|95,377|2026-12-26|40|2026-04-26 至 2026-12-26|
|[Full Tiny Outliner](https://steamcommunity.com/sharedfiles/filedetails/?id=2948301103)|93,054|2026-11-25|48|2026-06-15 至 2026-12-22|
|[Trait Diversity](https://steamcommunity.com/sharedfiles/filedetails/?id=1928831043)|89,483|2026-11-27|48|2024-11-02 至 2026-12-12|
|[Fleet Transfer Mod](https://steamcommunity.com/sharedfiles/filedetails/?id=2026367756)|42,655|2026-11-26|48|2025-02-11 至 2026-12-05|
|[Fleets Win Wars](https://steamcommunity.com/sharedfiles/filedetails/?id=3405506592)|33,891|2025-01-11|48|2025-03-28 至 2026-12-12|
|[Ultimate Automation 4.6](https://steamcommunity.com/sharedfiles/filedetails/?id=2250100617)|31,486|2026-12-27|48|2026-10-04 至 2026-12-27|
|[香草科研助手-Vanilla Research Helper](https://steamcommunity.com/sharedfiles/filedetails/?id=2841481791)|29,893|2026-03-21|48|2024-05-09 至 2026-11-18|
|[Stellar AI](https://steamcommunity.com/sharedfiles/filedetails/?id=3610149307)|25,814|2026-12-21|48|2026-11-12 至 2026-12-24|
|[Smarter Hyper Relays: Improved AI (shrimpAI)](https://steamcommunity.com/sharedfiles/filedetails/?id=2815767345)|23,540|2026-12-03|48|2025-06-18 至 2026-12-03|
|[杂项优化](https://steamcommunity.com/sharedfiles/filedetails/?id=2813316428)|9,581|2026-11-29|48|2024-11-04 至 2026-10-28|
|[Compact Armadas (Better performance!)](https://steamcommunity.com/sharedfiles/filedetails/?id=3576670054)|7,625|2026-12-03|48|2026-03-22 至 2026-12-19|
|[4.5 Better Colony Automation: Automation Overhaul](https://steamcommunity.com/sharedfiles/filedetails/?id=3673829479)|6,718|2026-11-23|48|2026-06-20 至 2026-11-27|
|[AWACS Galaxy Advisor](https://steamcommunity.com/sharedfiles/filedetails/?id=3811358351)|6,405|2026-11-24|48|2026-10-16 至 2026-12-25|
|[Better AI economies](https://steamcommunity.com/sharedfiles/filedetails/?id=3388385275)|4,075|2024-12-21|48|2025-05-06 至 2026-06-17|
|[优化自动托管](https://steamcommunity.com/sharedfiles/filedetails/?id=3398773232)|3,372|2025-08-26|—|未返回可读评论|
|[More Council Seats](https://steamcommunity.com/sharedfiles/filedetails/?id=3850154957)|2,995|2026-12-03|38|2026-12-04 至 2026-12-25|
|[附庸优化 - Better Subject](https://steamcommunity.com/sharedfiles/filedetails/?id=3490805187)|2,837|2025-05-31|24|2025-06-01 至 2026-10-13|
|[Superstates (4.6 Update)](https://steamcommunity.com/sharedfiles/filedetails/?id=3852995114)|2,504|2026-12-08|11|2026-12-08 至 2026-12-26|
|[Automate 100% Worker Pops](https://steamcommunity.com/sharedfiles/filedetails/?id=3552752682)|2,358|2026-05-05|48|2025-08-21 至 2026-09-25|
|[Automatic Starbase Conformity](https://steamcommunity.com/sharedfiles/filedetails/?id=3850699006)|1,543|2026-12-12|11|2026-12-06 至 2026-12-13|
|[Minor Artifact Quality of Life](https://steamcommunity.com/sharedfiles/filedetails/?id=3629606562)|1,473|2026-06-15|15|2025-12-27 至 2026-09-22|
|[Tech Tree & Research Planner](https://steamcommunity.com/sharedfiles/filedetails/?id=3818261596)|1,284|2026-12-16|48|2026-10-20 至 2026-12-07|
|[Assisted Research Reborn](https://steamcommunity.com/sharedfiles/filedetails/?id=3790606303)|1,249|2026-12-10|36|2026-08-27 至 2026-12-10|
|[Better Tech Automation](https://steamcommunity.com/sharedfiles/filedetails/?id=3394681431)|739|2026-11-24|23|2024-12-30 至 2026-05-06|
|[关系优化](https://steamcommunity.com/sharedfiles/filedetails/?id=3351238631)|322|2024-10-19|1|2025-11-09 至 2025-11-09|

## 公开检索入口

[AI](https://steamcommunity.com/workshop/browse/?appid=281990&browsesort=textsearch&section=readytouseitems&actualsort=textsearch&p=1&numperpage=30&searchtext=AI)、[Automation](https://steamcommunity.com/workshop/browse/?appid=281990&browsesort=textsearch&section=readytouseitems&actualsort=textsearch&p=1&numperpage=30&searchtext=Automation)、[优化](https://steamcommunity.com/workshop/browse/?appid=281990&browsesort=textsearch&section=readytouseitems&actualsort=textsearch&p=1&numperpage=30&searchtext=%E4%BC%98%E5%8C%96)、[Fleet](https://steamcommunity.com/workshop/browse/?appid=281990&browsesort=textsearch&section=readytouseitems&actualsort=textsearch&p=1&numperpage=30&searchtext=Fleet)、[累计订阅第1页](https://steamcommunity.com/workshop/browse/?appid=281990&browsesort=totaluniquesubscribers&section=readytouseitems&actualsort=totaluniquesubscribers&p=1&numperpage=30)、[累计订阅第2页](https://steamcommunity.com/workshop/browse/?appid=281990&browsesort=totaluniquesubscribers&section=readytouseitems&actualsort=totaluniquesubscribers&p=2&numperpage=30)、[30 日趋势](https://steamcommunity.com/workshop/browse/?appid=281990&browsesort=trend&section=readytouseitems&actualsort=trend&p=1&numperpage=30&days=30)、[Performance](https://steamcommunity.com/workshop/browse/?appid=281990&browsesort=textsearch&section=readytouseitems&actualsort=textsearch&p=1&numperpage=30&searchtext=Performance)、[Research](https://steamcommunity.com/workshop/browse/?appid=281990&browsesort=textsearch&section=readytouseitems&actualsort=textsearch&p=1&numperpage=30&searchtext=Research)、[365 日趋势](https://steamcommunity.com/workshop/browse/?appid=281990&browsesort=trend&section=readytouseitems&actualsort=trend&p=1&numperpage=30&days=365)。结果随时间变化。
