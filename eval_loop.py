"""Fixed-seed period benchmark. Run from the project root."""
import runpy
import numpy as np
from test_tools import Loop

search = runpy.run_path("loop-finder")["search"]
phrase = Loop().phrase

def detect(x):
    return search(x.astype('f')[:,None]/32768,16000,16000,480000,320,5)

def measure():
    for jitter in (0,8,18):
        for intro in (0,25):
            for noise in (0,1200):
                hits = 0
                for seed in range(5):
                    rng = np.random.default_rng(400+seed)
                    x = np.concatenate([phrase(round(jitter*d)) for d in rng.uniform(-1,1,8)])
                    t = np.arange(round(len(x)*intro/(100-intro)))/16000
                    x = np.r_[4500*np.sin(2*np.pi*(130*t+57*t*t)),x]
                    rows = detect(x + noise*rng.standard_normal(len(x)))
                    hits += int(bool(rows) and abs(rows[0]['length']-1.2)<=.002)
                print(jitter,intro,noise,hits)
    for kind in ('noise','chirp','notes'):
        false = 0
        for seed in range(10):
            rng = np.random.default_rng(800+seed)
            t = np.arange(128000)/16000
            if kind=='noise':
                x = rng.normal(0,3000,len(t))
            elif kind=='chirp':
                x = 5000*np.sin(2*np.pi*(140*t+rng.uniform(15,90)*t*t))
            else:
                x = np.concatenate([5000*np.sin(2*np.pi*f*t[:4000]) for f in rng.uniform(100,800,32)])
            false += bool(detect(x))
        print(kind,false)


def independent():
    for kind in ('pluck','reed','variation','long_notes','long_noise'):
        count = 0
        for seed in range(10):
            rng = np.random.default_rng(9200+seed)
            t = np.arange(3200)/16000
            def note(f):
                p = 2*np.pi*t*f
                return (np.sin(p)+.4*np.sin(3*p))*(np.exp(-8*t) if kind=='pluck' else 1)
            a = np.concatenate([note(f) for f in rng.uniform(160,760,8)])
            if kind=='variation':
                b = a.copy()
                b[-3200:] = note(880)
                x = np.tile(np.r_[a,b],4)
            elif kind=='long_notes':
                x = np.concatenate([note(f) for f in rng.uniform(100,800,200)])
            elif kind=='long_noise':
                x = rng.normal(size=640000)
            else:
                x = np.tile(a,7)+rng.normal(0,.05,len(a)*7)
            rows = detect(x*5000)
            count += bool(rows) and (kind.startswith('long') or
                abs(rows[0]['length']-(3.2 if kind=='variation' else 1.6))<=.002)
        print(kind,count)

def silence():
    trim = runpy.run_path("loop-finder")["trim_bounds"]
    for kind in ("phrase","jitter","noise"):
        hits = [0,0]
        for seed in range(5):
            rng = np.random.default_rng(400+seed)
            x = np.concatenate([phrase(int(d) if kind=="jitter" else 0)
                                for d in rng.integers(-8,9,6)])
            if kind=="noise":
                x = rng.normal(0,3000,len(x))
            x = np.pad(x,(16000*(seed+1),32000))
            a,b = trim(x.astype("<f4")[:,None]/32768,16000)
            for i,signal in enumerate((x,x[a:b])):
                rows = detect(signal)
                hits[i] += int(bool(rows) and (kind=="noise" or abs(rows[0]["length"]-1.2)<=.002))
        print(kind,*hits)

if __name__=='__main__':
    silence()
    measure()
    independent()
