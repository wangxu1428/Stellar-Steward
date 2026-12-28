"""Out-of-time advice checks. No updates to an experiment in flight."""
from .verify24 import predict


def freeze(report):
    """Emit a forecast policy only after the predeclared robust gate passes."""
    robust=report['robust']
    if (report['holdout_months']!=80 or robust['train_months']!=120 or
            robust['validation_months']!=40 or robust['holdout']['ledger_mismatch']):
        raise ValueError('Invalid calibration window or budget')
    accepted=robust['passed_holdout_gate']
    return dict(enabled=accepted,build=report['build'],through=report['last'],
                policy={a:{k:(v if accepted else 'opening') for k,v in table.items()}
                        for a,table in robust['policy'].items()})


def forecast(policy,arm,history):
    """Use with already observed frames only. Never add pulse-to-close debits."""
    if not history or policy['build']!='4.6.2':
        raise ValueError('Missing history or wrong build')
    return {r:(history[-1]['resources'][r]['net'] if method=='opening' or not policy['enabled']
               else predict([f['resources'][r] for f in history[-10:]])[method])
            for r,method in policy['policy'][arm].items()}


def reminders(rows):
    """Try spacing repeated requests. A new destination or different building
    always triggers a fresh recommendation. Keep all opportunities in the audit.
    Outcomes enter the score only after the current display decision is frozen.
    """
    seen={}
    counts={s:dict(checked=0,hidden=0,missed=0,matched=0,unknown=0)
            for s in ('fit','validation','holdout')}
    for row in sorted(rows,key=lambda x:x['month']):
        if not row['choice'].endswith('_build'):
            continue
        i=row['month']
        if not 1<=i<240:
            raise ValueError('Invalid investment month')
        key=row['country'],row['destination'],row['choice']
        previous,displayed=seen.get(key,(-2,-6))
        if previous==i:
            raise ValueError('Duplicate advice')
        hide=previous==i-1 and i-displayed<6
        seen[key]=(i,displayed if hide else i)
        stats=counts['fit' if i<120 else 'validation' if i<160 else 'holdout']
        if 'new_queue' not in row:
            stats['unknown']+=1
            continue
        stats['checked']+=1
        stats['hidden']+=int(hide)
        stats['matched']+=int(bool(row['new_queue']))
        stats['missed']+=int(hide and bool(row['new_queue']))
    # With no positive examples there is no evidence about false negatives.
    enabled=all(x['matched'] and x['hidden'] and not (x['unknown'] or x['missed'])
                for x in counts.values())
    return dict(windows=counts,enabled=enabled)
