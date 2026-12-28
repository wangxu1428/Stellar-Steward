"""Command-line interface for the private test lab. No implicit network I/O."""
from __future__ import annotations
import argparse
import json
from pathlib import Path

from . import audit, program, runner
from .queueing import Queue


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    subs=parser.add_subparsers(dest='action',required=True)
    for key in ('init','import','run','submit','work','status','recover','retry','audit','compare'):
        cmd=subs.add_parser(key)
        if key in ('init','import','run','work'):cmd.add_argument('node',type=Path)
        if key in ('submit','work','status','recover','retry'):cmd.add_argument('queue',type=Path)
        if key=='import':cmd.add_argument('source',type=Path)
        if key in ('run','submit'):
            cmd.add_argument('template',choices=sorted(program.TEMPLATES))
            cmd.add_argument('baseline')
            cmd.add_argument('--months',type=int,required=True)
            cmd.add_argument('--controller',choices=program._CONTROLLERS,default='passive')
            cmd.add_argument('--random',choices=('fresh','saved'),default='saved')
            cmd.add_argument('--replicate',type=int,default=0)
        if key in ('run','work'):
            cmd.add_argument('--steward',type=Path,help='Local trusted advisor build folder')
            cmd.add_argument('--timeout',type=int,default=10800)
        if key=='run':
            cmd.add_argument('--tag')
            cmd.add_argument('--orders-from',help='Prior orders run tag, for same-opening forecast comparison')
        if key=='work':
            cmd.add_argument('worker')
            cmd.add_argument('--limit',type=int,default=1)
        if key in ('status','retry'):cmd.add_argument('job')
        if key in ('audit','compare'):cmd.add_argument('profile',type=Path)
        if key=='compare':cmd.add_argument('second',type=Path)
    args=parser.parse_args(argv)
    k=args.action
    if hasattr(args,'queue'):queue=Queue(args.queue,program.validators())
    if hasattr(args,'timeout') and args.timeout<=0:parser.error('Use a positive timeout')
    if k in ('run','submit'):
        params={k:getattr(args,k) for k in program._REQUIRED}
        program.check_job(args.template,params)
    if k=='init':data={'sha256':runner.initialize(args.node)}
    elif k=='import':data={'baseline':runner.install_seed(args.node,args.source)}
    elif k=='submit':data={'job':queue.submit(args.template,params)}
    elif k=='run':
        data=runner.execute(args.node,args.template,params,steward=args.steward,tag=args.tag,total=args.timeout,
                            orders_from=args.orders_from)
    elif k=='work':
        if args.limit<=0:parser.error('Use a positive job limit')
        for _ in range(args.limit):
            r=runner.work_once(args.node,queue,args.worker,steward=args.steward,total=args.timeout)
            if r is None:break
            print(json.dumps({'job':r['job'],'run_id':r['result']['run_id']},ensure_ascii=False),flush=True)
        return
    elif k=='status':data={'state':queue.status(args.job),'result':queue.result(args.job)}
    elif k=='retry':
        queue.requeue(args.job)
        data=queue.status(args.job)
    elif k=='recover':data={'held':queue.recover()}
    elif k=='audit':data=audit.audit(args.profile,fixtures=False)
    elif k=='compare':data=audit.compare(args.profile,args.second)
    print(json.dumps(data,ensure_ascii=False,allow_nan=False,indent=2))


if __name__=='__main__':
    main()
