"""Reproducible cloud entry point. Usage: python -m research.verify55 EXPORT NEW_DIR"""
from hashlib import sha256
import json
from pathlib import Path
import sys
import zlib
import numpy as np
import torch
from .cost55 import analyze,inputs
from .forward55 import evaluate


def verify(path):
    gpu=inputs(path,'cuda')
    scores,rows=analyze(gpu,True)
    reference,check=analyze(inputs(path,'cpu'),True)
    if reference!=scores or not np.array_equal(rows,check):
        raise ArithmeticError('settlement disagreement')
    if rows.shape!=(3266,10):
        raise ArithmeticError('missing cases')
    scores['cases_sha']=sha256(rows.tobytes()).hexdigest()
    results=dict(accounting=scores,forward=evaluate(path),device=torch.cuda.get_device_name(),
                 hashes={p.name:sha256(p.read_bytes()).hexdigest() for p in path.iterdir()
                         if p.suffix in ('.xz','.json') and p.is_file()})
    return results,zlib.compress(rows.T.copy().tobytes(),9)


if __name__=='__main__':
    torch.set_num_threads(1)
    torch.cuda.set_per_process_memory_fraction(.025)
    dest=Path(sys.argv[2])
    dest.mkdir(exist_ok=False)
    result,cases=verify(Path(sys.argv[1]))
    (dest/'summary.json').write_text(json.dumps(result,indent=2))
    (dest/'cases.bin').write_bytes(cases)
