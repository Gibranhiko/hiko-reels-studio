"""Quiet ambience beds with smooth absolute-timeline gain envelopes."""
import numpy as np

def mix_ambiences(specs, asset, decode, n, sr, reference_db):
    result=np.zeros((n,2),dtype=np.float32)
    reports=[]
    t=np.arange(n,dtype=np.float64)/sr
    for spec in specs:
        raw=decode(asset(spec['file']),spec.get('filters','anull'))
        raw=raw[round(spec.get('source_start',0)*sr):].copy()
        rms=max(float(np.sqrt(np.mean(np.square(raw,dtype=np.float64)))),1e-12)
        source_db=20*np.log10(rms)
        target_db=reference_db+spec.get('relative_db',-28)
        raw*=10**((target_db-source_db)/20)
        offset=round(spec['start']*sr)
        if offset<0 or offset>=n: raise ValueError('Ambience outside timeline')
        track=np.zeros_like(result); length=min(len(raw),n-offset)
        track[offset:offset+length]=raw[:length]
        points=spec['envelope']
        if len(points)<2 or any(b[0]<=a[0] for a,b in zip(points,points[1:])):
            raise ValueError('Ambience envelope times must increase')
        env=np.full(n,points[0][1],dtype=np.float32)
        for (a,x),(b,y) in zip(points,points[1:]):
            mask=(t>=a)&(t<=b); phase=(t[mask]-a)/(b-a)
            env[mask]=x+(y-x)*(.5-.5*np.cos(np.pi*phase))
        env[t>points[-1][0]]=points[-1][1]
        track*=env[:,None]; result+=track
        reports.append({'id':spec['id'],'file':spec['file'],'target_relative_db':spec.get('relative_db',-28),
            'start_seconds':spec['start'],'source_used_seconds':length/sr,
            'envelope':points,'peak_dbfs':20*np.log10(max(float(np.max(np.abs(track))),1e-12))})
    return result,reports
