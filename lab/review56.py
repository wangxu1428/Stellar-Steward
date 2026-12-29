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
    if not isinstance(x, (list, tuple)) or len(x)<4:
        raise ValueError('short case key')
    a,t,j,k=x[:4]
    if any(type(v) is not int for v in (a,t,j,k)):
        raise ValueError('case key must contain integers')
    if not 0<=a<len(ARMS) or t<0 or j<0 or not 0<=k<2:
        raise ValueError('case key out of range')
    return (ARMS[a],date(t),str(j),('能量','矿物')[k])


def money(n):
    return str(Decimal(n)/100000)


def classify(x):
    if not isinstance(x, (list, tuple)) or len(x)!=31:
        raise ValueError('check case shape')
    if sum(x[19:25])>1:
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


def verified(row,proof,markers=None):
    if row[:4]!=proof[:4]:
        raise ValueError('misaligned evidence')
    record=classify(row)
    _,_,_,k=row[:4]
    grant,fee,confirm,paired,eligible=proof[8:13]
    name=''
    if confirm:
        if grant!=row[12] or sum(proof[4:8])!=1 or not row[19+proof[4:8].index(1)]:
            raise ValueError('missing reward witness')
        tier=proof[4:8].index(1)+1
        name=f'aianom_{("energy","mineral")[k]}_lump{tier} 增加 1'
        record[13]='A2 奖励计数'
        record[19]='另缺同月退款流水' if any(row[6:9]) else ''
    elif paired:
        if -fee!=row[12] or k!=0:
            raise ValueError('payment mismatch')
        record[13]='B1 同日计时器与脚本'
        name='信心动摇标记与间谍网惩罚同日起算'
        record[19]='实际支付流水'
    elif row[9+k]:
        record[13]='A1 实付字段'
        name='星球改造付款人及 paid 字段'
    elif eligible:
        record[13]='C 首次殖民备选分支'
        name='首次殖民标记与思潮匹配'
        if markers is not None:
            tag,age,value=markers[tuple(row[:3])]
            if tag!=5+k or value[k]!=row[12] or not row[23] or not 7170<=age<=7200:
                raise ValueError('different colony option or amount')
            record[13]='A3 殖民选项修正'
            record[19]=''
            name=f'第二颗星球，{("亲外","排外")[k]}吸引力修正剩余 {age} 天'
    elif record[13]=='B 结构推断':
        record[13]='B2 退款推断'
        name='未完工退出与资产状态'
    else:
        raise ValueError('unsupported outcome')
    return [*record,name,*map(money,(grant,fee))]


def marked(witness,rewards):
    from hashlib import sha256
    from .colony56 import CHOICES
    doc=witness.read_bytes()
    census=json.loads(doc)
    evidence=json.loads(rewards.read_bytes())
    if tuple(census['names'])!=CHOICES or sha256(doc).hexdigest()!=evidence['source']:
        raise ValueError('unrecognized option archive')
    lookup={tuple(idx):value for idx,value in zip(evidence['indices'],evidence['awards'],strict=True)}
    if len(lookup)!=len(evidence['indices']):
        raise ValueError('duplicate grant')
    return {(a,t,j):(tag,age,lookup[(a,t,j)]) for a,t,j,n,tag,age,hive,organic,owned in census['cases']
            if owned==2 and n==1 and tag in (5,6) and organic and not hive}


def review(source,report,destination,proof=None,witness=None,rewards=None):
    with source.open(encoding='utf-8-sig',newline='') as f:
        reader=csv.DictReader(f)
        if reader.fieldnames is None or any(name not in reader.fieldnames for name in (*HEAD[:4],'主账差额')):
            raise ValueError('missing CSV header')
        old=list(reader)
    try:
        doc=json.loads(report.read_bytes())
        rows=doc['rows']
    except (KeyError,TypeError,json.JSONDecodeError):
        raise ValueError('report must contain rows') from None
    if not isinstance(rows,list):
        raise ValueError('report rows must be an array')
    if (bool(witness)!=bool(rewards)) or (witness and not proof):
        raise ValueError('colony evidence requires counters, markers and payouts')
    markers=marked(witness,rewards) if witness else None
    csv_keys=[]
    for row in old:
        try:
            values=tuple(row[name] for name in HEAD[:4])
            residual=Decimal(row['主账差额'])
            if any(value is None or value=='' for value in values) or not residual.is_finite():
                raise ValueError
            csv_keys.append(values)
        except (KeyError,TypeError,ValueError,ArithmeticError):
            raise ValueError('missing or invalid CSV key or main ledger difference') from None
    csv_key_set=set(csv_keys)
    if len(csv_key_set)!=len(csv_keys):
        raise ValueError('duplicate CSV key')

    mapped={}
    for x in rows:
        if not isinstance(x,(list,tuple)) or len(x)!=31:
            raise ValueError('check case shape')
        k=key(x)
        if k in mapped:
            raise ValueError('duplicate report key')
        mapped[k]=x
    if set(mapped)!=csv_key_set:
        raise ValueError('different cohort keys')

    inspected={}
    if proof:
        try:
            independent=json.loads(proof.read_bytes())['cases']
        except (KeyError,TypeError,json.JSONDecodeError):
            raise ValueError('proof must contain cases') from None
        if not isinstance(independent,list):
            raise ValueError('proof cases must be an array')
        for v in independent:
            if not isinstance(v,(list,tuple)) or len(v)<13:
                raise ValueError('proof case is too short')
            k=key(v)
            if k in inspected:
                raise ValueError('duplicate evidence key')
            inspected[k]=v
        if set(inspected)!=csv_key_set:
            raise ValueError('different evidence keys')
    result=[]
    for row,csv_key in zip(old,csv_keys):
        x=mapped[csv_key]
        try:
            residual=Decimal(row['主账差额'])
        except (TypeError,ValueError,ArithmeticError):
            raise ValueError('invalid old residual') from None
        if not residual.is_finite() or residual*100000!=x[4]:
            raise ValueError('old residual changed')
        result.append(verified(x,inspected[csv_key],markers) if proof else classify(x))
    with destination.open('x',encoding='utf-8-sig',newline='') as f:
        writer=csv.writer(f)
        writer.writerow(HEAD+(('新增独立线索','计数对应奖励','同日计时器对应费用') if proof else ()))
        writer.writerows(result)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for arg in ('source','report','destination'):
        p.add_argument(arg,type=Path)
    p.add_argument('--proof',type=Path)
    p.add_argument('--witness',type=Path)
    p.add_argument('--rewards',type=Path)
    a=p.parse_args()
    review(a.source,a.report,a.destination,a.proof,a.witness,a.rewards)
