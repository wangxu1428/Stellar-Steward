"""Exact month boundaries over linked22's fixed cohort.

Use settle for successive settlements, update for arbitrary sparse events.
An unchanged yard fixes both launch dates even if the target changes.
"""
import numpy as np
if __package__:
    from . import linked22 as link
else:
    import linked22 as link


def _shift(p, prev, data):
    # Every project and all ship payments are already in prev['flow'].
    xp = p.xp
    base = data['stock'] - prev['stock']
    rates = data['net'] - prev['net']
    rates[:, [3, 1, 4]] -= data['demand'] - prev['demand']
    if xp is not np:
        kernel = getattr(p, '_move_kernel', None)
        if kernel is None:
            kernel = xp.ElementwiseKernel(
                'int64 before, raw int64 base, raw int64 rates', 'int64 after',
                '''const int col = i % 6 + 6 * (i / (27 * 25 * 6));
                   after = before + base[col] + rates[col] * ((i / 6) % 25);''',
                'sst_month_delta23')
            p._move_kernel = kernel
        return kernel(prev['flow'], base, rates)
    offset = base[:, None, None, :] + rates[:, None, None, :] * p.clock[..., None]
    return prev['flow'] + offset


def _settlement(p, data):
    """Time-first reductions over contiguous blocks of independent plans."""
    flow = data['flow']
    path = np.ascontiguousarray(np.moveaxis(flow, 2, 0))
    t = np.arange(1, 25, dtype=np.int64)[:, None, None]
    spare = (path[1:, ..., :5] // (t[..., None] * 1000)).min(0)
    cap = data['cap'][:, None, :]
    buy = data['buy'][:, None, :]
    sell = data['sell'][:, None, :]
    purchase = np.where(buy > 0, np.minimum(cap, np.maximum(-spare, 0)), 0)
    bill = (purchase * buy).sum(2)
    future = path[1:, ..., 5] - t * bill
    future[:-1] -= bill
    gap = np.maximum(0, -(future // t).min(0))
    sale = np.zeros_like(purchase)
    for i in (2, 0, 4, 1, 3):
        price = sell[..., i]
        limit = np.minimum(np.maximum(spare[..., i], 0), cap[..., i])
        need = (gap + price - 1) // np.maximum(price, 1)
        use = np.where(price > 0, np.minimum(limit, need), 0)
        sale[..., i] = use
        gap = np.maximum(0, gap - use * price)
    credit = (sale * sell).sum(2)
    data['orders'] = np.concatenate((purchase, sale, bill[..., None], credit[..., None]), 2)
    delta = np.concatenate(((purchase - sale) * 1000, (credit - bill)[..., None]), 2)
    path[1:] += t[..., None] * delta
    minimum = path.min(0)
    fail = (path < 0).any(3)
    fail[:-1] |= path[:-1, ..., 5] < bill
    first = np.where(fail.any(0), fail.argmax(0), 25)
    data['runway'] = np.concatenate((first[..., None], path[-1], minimum), 2)


class Monthly(link.Cache):
    def settle(self, ids, raw, *, packed=True):
        """Publish only after all results succeed. Row order and identity are fixed."""
        if tuple(ids) != self.ids or len(raw['stock']) != len(self.ids):
            raise ValueError("Cohort changed. Rebuild the graph.")
        p = self.planner
        xp = p.xp
        data = p.inputs(raw)
        prev = self._state
        keys = ('jobs', 'sites', 'yard', 'target')
        flags = [(data[k] != prev[k]).any() for k in keys]
        jobs, sites, yard, target = flags if xp is np else xp.stack(flags).tolist()
        n = len(self.ids)
        counts = {k: n for k in link.DEPS}
        for name, changed in (('staff', jobs), ('construction', jobs or sites),
                              ('reinforce', yard or target)):
            if changed:
                data[name] = getattr(p, name)(*(data[k] for k in link.DEPS[name]))
            else:
                counts[name] = 0
                data[name] = prev[name]
        gpu = packed and xp is not np
        if gpu:
            if __package__:
                from . import warp23
            else:
                import warp23
        # Eligibility can change even when dated outflows do not. Only the
        # two start columns feed flow. Compare these after scheduling so a
        # change from one free lane to none still updates admissibility.
        reschedule = yard
        if yard and xp is np:
            reschedule = not np.array_equal(data['reinforce'][:, :, 1:3],
                                            prev['reinforce'][:, :, 1:3])
        if reschedule and gpu:
            data['flow'] = warp23.project_gpu(p, data)
        elif reschedule:
            data['flow'] = p.flow(*(data[k] for k in link.DEPS['flow']))
        else:
            data['flow'] = _shift(p, prev, data)
        if gpu:
            warp23.settle_gpu(p, data)
        elif packed:
            _settlement(p, data)
        else:
            data['orders'] = p.orders(*(data[k] for k in link.DEPS['orders']))
            data['runway'] = p.runway(data['flow'], data['orders'])
        data['choice'] = p.choice(*(data[k] for k in link.DEPS['choice']))
        self._state = data
        self.mode = 'rescheduled' if reschedule else 'shift'
        self.counts = counts
        return counts.copy()
