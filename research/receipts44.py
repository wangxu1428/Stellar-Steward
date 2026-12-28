"""Read-only order review. Transport success is not a game outcome."""
from dataclasses import dataclass,field
import json


def _uint(x):
    return type(x) is int and x>=0


def monthly_preview(current,amount,*,price=None):
    """Internal preview only. Never allow a quantity edit to clear an existing limit."""
    if not _uint(current.get('trade_id')) or not _uint(amount):
        raise ValueError('missing order or invalid quantity')
    if current.get('direction') not in ('buy','sell') or not current.get('resource_key'):
        raise ValueError('unknown trading side')
    limit=current.get('price') if price is None else price
    if amount and (not _uint(limit) or not limit):
        raise ValueError('explicit positive price limit required')
    return dict(order=current['trade_id'],side=current['direction'],resource=current['resource_key'],
                quantity=amount,limit=limit if amount else None,review='cancel' if not amount else 'amend',
                settled=False)


@dataclass
class OriginalOrder:
    branch:str
    country:int
    operation:str
    _seen:dict=field(default_factory=dict,init=False)

    def __post_init__(self):
        if not all(type(k) is str and k for k in (self.operation,self.branch)) or not _uint(self.country):
            raise ValueError('incomplete identity')

    def ingest(self,branch,country,sequence,operation,facts):
        """Sequence belongs to the collection journal, not a display date or a retry number."""
        if not _uint(sequence) or not _uint(country) or (branch,country,operation)!=(self.branch,self.country,self.operation):
            raise ValueError('unrelated order')
        if not isinstance(facts,dict) or facts.get('operation_id',operation)!=operation:
            raise ValueError('unrelated receipt')
        raw=json.dumps(facts,sort_keys=True,allow_nan=False)
        if self._seen.setdefault(sequence,raw)!=raw:
            raise ValueError('conflicting evidence')
        return self.review()

    def review(self):
        # Every fact belongs to the original operation. Never sum repeated cumulative receipts.
        timeline=[json.loads(self._seen[i]) for i in sorted(self._seen)]
        def any_true(k):
            return any(v.get(k) is True for v in timeline)
        ambiguous=any(any_true(k) for k in ('response_incomplete','resync_required','history_gap',
                       'queued_delivery_conflict','partial_execution','outcome_unknown','detail_required'))
        for key in ('method','native_order_id','queue_item_id'):
            if len({v[key] for v in timeline if v.get(key) is not None})>1:
                ambiguous=True
        amounts={json.dumps(x['charge_raw'],sort_keys=True) for x in timeline if
                 x.get('charge_confirmed') is True and x.get('charge_raw') is not None}
        if len(amounts)>1 or any(v.get('charge_count',0) not in (0,1,None) for v in timeline):
            ambiguous=True
        paid=any_true('charge_confirmed')
        complete=any_true('completion_confirmed')
        rejected=any(t.get('operation_status') in ('rejected','failed','cancelled') or
                     t.get('operation_phase') in ('rejected','failed','cancelled') for t in timeline)
        if complete and rejected:
            ambiguous=True
        return dict(observations=len(timeline),submitted=any_true('submitted'),queued=any_true('queued'),
                    payment_evidence=paid,charge_raw=json.loads(next(iter(amounts))) if amounts and not ambiguous else None,
                    delivery_evidence=any_true('delivery_confirmed'),completion_evidence=complete,
                    refund_evidence=any_true('refund_confirmed'),review_required=ambiguous or rejected or not complete,
                    retry_automatically=False)
