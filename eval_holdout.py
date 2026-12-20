"""Frozen round 6 evaluation. Never tune loop-finder against these seeds."""
import numpy as np
from eval_loop import detect

def section(rng, step, beats):
    t = np.arange(step)/16000
    lead = rng.choice([0,2,3,5,7,10,12], beats)
    root = rng.integers(0,8, (beats+3)//4)
    track = []
    for i, note in enumerate(lead):
        p = 2*np.pi*110*2**(root[i//4]/12)*t
        carrier = p*2*2**(note/12)
        bell = np.sin(carrier + 3*np.exp(-15*t)*np.sin(2.01*carrier))*np.exp(-6*t)
        bass = np.tanh(2*np.sin(p))*np.exp(-4*t)
        drum = (np.sin(2*np.pi*(52*t-2*np.exp(-45*t))) if i%2==0
                else rng.standard_normal(step)*.45)*np.exp(-24*t)
        track.append(4000*bell+2800*bass+4500*drum)
    return np.concatenate(track)

if __name__ == '__main__':
    hits = false = 0
    for seed in range(20):
        rng = np.random.default_rng(63000+seed)
        step = 3200+160*(seed%9)
        intro, verse, chorus = [section(rng,step,n) for n in (5,8,8)]
        motif = np.r_[verse,chorus]
        positive = np.r_[intro,np.tile(motif,4),section(rng,step,3)]
        negative = section(rng,step,72)
        assert len(positive)==len(negative)
        rows = detect(positive)
        guess = rows[0]['length'] if rows else None
        target = len(motif)/16000
        hits += int(guess is not None and abs(guess-target)<=.002)
        alarm = bool(detect(negative))
        false += alarm
        print(seed,target,guess,alarm)
    print('hits',hits,'/20 false',false,'/20')
