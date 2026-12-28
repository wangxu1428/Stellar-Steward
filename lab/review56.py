"""Join public algorithm output to the frozen case list in a private evidence folder."""
import argparse
import csv
from decimal import Decimal
import json
from pathlib import Path

ARMS=('原版','规则','GPU策略')
EVENTS=('异常奖励Ⅰ','异常奖励Ⅱ','异常奖励Ⅲ','异常奖励Ⅳ','首次殖民倾向奖励','间谍行动损失')
PROOFS=('队列提前退出','控制权变更','工程船避敌')
HEAD=('历史组','月初','帝国序号','资源','55主账差额','付款与迁移复核后差额','队列候选返还','占领候选返还',
      '避敌候选返还','改造实付','返还情景截底后差额','截底前差额','兼容的事件金额','证据等级',
      '线索','所有权迁入','所有权迁出','增长核对数','月末快照','仍缺的凭据')


def date(t):
    return f'{2200+t//12}.{t%12+1:02d}.01'


def key(x):
    a,t,j,k=x[:4]
    return (ARMS[a],date(t),str(j),('能量','矿物')[k])


def money(n):
    return str(Decimal(n)/100000)


def classify(x):
    if len(x)!=31 or sum(x[19:25])>1:
        raise ValueError('check case shape or ambiguous branch')
    a,t,j,k=x[:4]
    paid=x[9+k]
    amounts=x[6:9] if k==1 else [0,0,0]
    clues=[label for v,label in zip(amounts,PROOFS) if v]
    branch=0
    if paid:
        if x[5] or x[4]!=-paid:
            raise ValueError('partial direct explanation')
        grade='A 实付字段'
        clues.append('星球改造进程付款')
        need=''
    elif sum(x[19:25]):
        index=x[19:25].index(1)
        branch=x[13+index]
        if branch!=x[12]:
            raise ValueError('event mismatch')
        grade='C 分支金额相容'
        clues.append(EVENTS[index])
        need='实际分支与发放时点'+('、退款流水' if sum(amounts) else '')
    elif sum(amounts) and not x[11]:
        grade='B 结构推断'
        need='取消原因与退款流水'
    else:
        grade='未解释'
        need='独立凭据'
    return [*key(x),*map(money,[x[4],x[5],*amounts,paid,x[11],x[12],branch]),
            grade,'、'.join(clues),*x[25:28],date(t+1),need]


def review(source,report,destination):
    with source.open(encoding='utf-8-sig') as f:
        old=list(csv.DictReader(f))
    rows=json.loads(report.read_bytes())['rows']
    mapped={key(x):x for x in rows}
    if len(mapped)!=len(old) or len(mapped)!=len(rows):
        raise ValueError('different cohort size')
    result=[]
    for row in old:
        x=mapped.pop(tuple(row[k] for k in HEAD[:4]))
        if Decimal(row['主账差额'])*100000!=x[4]:
            raise ValueError('old residual changed')
        result.append(classify(x))
    with destination.open('x',encoding='utf-8-sig',newline='') as f:
        writer=csv.writer(f)
        writer.writerow(HEAD)
        writer.writerows(result)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for arg in ('source','report','destination'):
        p.add_argument(arg,type=Path)
    a=p.parse_args()
    review(a.source,a.report,a.destination)
