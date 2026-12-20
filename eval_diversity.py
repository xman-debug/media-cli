"""Compare top five on the frozen eval_holdout fixtures."""
from itertools import combinations
import numpy as np
from eval_holdout import section
from eval_loop import search


def fixtures():
    for seed in range(20):
        rng = np.random.default_rng(63000+seed)
        step = 3200+160*(seed%9)
        intro, verse, chorus = [section(rng,step,n) for n in (5,8,8)]
        motif = np.r_[verse,chorus]
        x = np.r_[intro,np.tile(motif,4),section(rng,step,3)]
        yield x.astype("f")[:,None]/32768,len(motif)


def evaluate():
    for x,period in fixtures():
        for gap in (None,0,4000):
            rows = search(x,16000,16000,480000,320,5,gap)
            if gap is None:
                baseline = rows[:1]
            assert baseline==rows[:1]
            distances = [max(a["start_sample"]-b["end_sample"],b["start_sample"]-a["end_sample"])
                         for a,b in combinations(rows,2)]
            assert gap is None or all(d>=gap for d in distances)
            yield gap,len(rows),sum(d<0 for d in distances),int(bool(rows) and
                abs(rows[0]["length"]-period/16000)<=.002)


if __name__=="__main__":
    results = list(evaluate())
    for gap in (None,0,4000):
        print("gap_samples",gap,"rows overlaps hits",np.sum([r[1:] for r in results if r[0]==gap],axis=0))


def compare_starts():
    from pathlib import Path
    import tempfile
    from collections import defaultdict
    export = search.__globals__["export"]
    metrics = defaultdict(list)
    with tempfile.TemporaryDirectory() as tmp:
        for x,_ in fixtures():
            for gap in (0,4000):
                args = (x,16000,16000,480000,320,5,gap)
                base = search(*args)
                expanded = search(*args,alternate=True)
                assert expanded[:len(base)]==base and len(expanded)<=5
                for a,b in combinations(sorted(expanded,key=lambda r:r["start_sample"]),2):
                    assert b["start_sample"]-a["end_sample"]>=gap
                for i,row in enumerate(expanded):
                    result = export(Path(tmp)/"loop.wav",x,16000,row,320)
                    jumps = [result["seam_jump_before"],result["seam_jump_after"]]
                    metrics[gap,"expanded"].append(jumps)
                    metrics[gap,"original" if i<len(base) else "added"].append(jumps)
    for key,values in sorted(metrics.items()):
        print(*key,len(values),"mean / max jump (raw, WAV20ms)",
              np.mean(values,axis=0),np.max(values,axis=0))


if __name__=="__main__":
    compare_starts()
