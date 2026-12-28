"""Lossless factoring for repeated states within ONE frozen trunk and one rollout.

Accepts NumPy arrays or Torch tensors. Caller supplies a candidate prefix length.
The cache validates the actual prefix values and falls back to separate blocks on
any mismatch. Batches with trainable trunk outputs must not enter this cache.
"""


class FrozenBatch:
    def __init__(self,values,prefix):
        if getattr(values,'requires_grad',False):
            raise ValueError('Trainable activations must retain independent gradients')
        if len(values.shape)!=3 or not len(values) or not 0<=prefix<=values.shape[1]:
            raise ValueError('Expected nonempty batch x sequence x hidden')
        self.torch=hasattr(values,'detach')
        if self.torch:
            import torch
            self.lib=torch
            def same(a,b):
                return torch.equal(a.contiguous().view(torch.uint8),b.contiguous().view(torch.uint8))
            clone=lambda x:x.clone(memory_format=torch.contiguous_format)
        else:
            import numpy as np
            self.lib=np
            def same(a,b):
                return a.tobytes()==b.tobytes()
            clone=lambda x:x.copy()
        # Compare by blocks, bounding the temporary workspace for expanded comparisons.
        for i in range(1,len(values),8):
            if not prefix:
                break
            group=values[i:i+8,:prefix]
            first=self.lib.broadcast_to(values[:1,:prefix],group.shape)
            if not same(first,group):
                prefix=0
                break
        self.prefix=clone(values[:1,:prefix])
        self.suffix=clone(values[:,prefix:])

    @property
    def nbytes(self):
        return self.prefix.nbytes+self.suffix.nbytes

    def gather(self,indices):
        tail=self.suffix[indices]
        if tail.ndim!=3:
            raise ValueError('Expected a batch of row indices')
        if not self.prefix.shape[1]:
            return tail
        head=self.lib.broadcast_to(self.prefix,(len(tail),*self.prefix.shape[1:]))
        if self.torch:
            return self.lib.cat((head,tail),dim=1)
        return self.lib.concatenate((head,tail),axis=1)
