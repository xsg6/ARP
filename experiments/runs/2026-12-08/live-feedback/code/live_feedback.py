"""Bounded semantic demotion using completed observed validation failures only."""
import math
import numpy as np

def semantic_kernel(x,h,widths=(1536,3584)):
    assert x.ndim==2 and x.shape[1]>=768 and h.ndim==3 and h.shape[2]==sum(widths)
    def normal(z):return z/np.maximum(np.linalg.norm(z,axis=-1,keepdims=True),1e-12)
    blocks=[x[:,-768:]];offset=0
    for width in widths:
        blocks.append(h[:,[1,3,5,7,9],offset:offset+width].mean(1));offset+=width
    embedding=normal(np.concatenate([normal(z-z.mean(0)) for z in blocks],axis=1))
    return np.maximum(0,np.clip(embedding@embedding.T,-1,1))**2

class Feedback:
    def __init__(self,ids,kernel):
        self.index={str(s):i for i,s in enumerate(ids)};self.kernel=kernel
        self.failed_compile=[];self.failed_test=[]
    def score(self,candidate,p):
        i=self.index[candidate];penalty=0.
        for failures in (self.failed_compile,self.failed_test):
            if failures:penalty+=float(self.kernel[i,failures].max())
        return p*math.exp(-math.log(2)*penalty)
    def observe(self,candidate,status):
        if status=='compile_failed':self.failed_compile.append(self.index[candidate])
        elif status=='tests_failed':self.failed_test.append(self.index[candidate])
