"""Candidate precision by rank and score. Keep eval_holdout seeds untouched."""
from collections import defaultdict
import numpy as np
from eval_loop import detect, phrase
from eval_holdout import section


def cases(base):
    for i in range(20):
        rng = np.random.default_rng(base+i)
        step = 3200+160*(i%9)
        intro, verse, chorus = [section(rng,step,n) for n in (5,8,8)]
        motif = np.r_[verse,chorus]
        yield np.r_[intro,np.tile(motif,4),section(rng,step,3)], len(motif)
        yield section(rng,step,72), None
        for jitter in (0,8,18):
            x = np.concatenate([phrase(round(jitter*d)) for d in rng.uniform(-1,1,8)])
            yield x + (i%2)*1200*rng.standard_normal(len(x)), 19200


def measure(base):
    bins = defaultdict(list)
    for x,target in cases(base):
        for rank,row in enumerate(detect(x),1):
            hit = target is not None and abs(row["end_sample"]-row["start_sample"]-target)<=32
            bins[rank==1,row["score"]>=.995].append(hit)
    return {key:(sum(values),len(values)) for key,values in sorted(bins.items())}


if __name__=="__main__":
    for base in (74000,75000):
        data = measure(base)
        print(base,data)
        for first,expected in ((True,(77,80)),(False,(2,282))):
            hits,total = np.sum([v for (top,_),v in data.items() if top==first],axis=0)
            if base==74000:
                assert (hits,total)==expected
            print("first" if first else "2-5",hits,total,f"{hits/total:.2%}")
