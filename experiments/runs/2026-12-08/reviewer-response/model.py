import torch
from torch import nn
from common import positions

class Network(nn.Module):
    def __init__(self, source, pooling, k, xdim=2304, widths=(1536,3584), hidden=512, attention=64, dropout=.2):
        super().__init__()
        self.source,self.pooling,self.k=source,pooling,k
        self.widths=tuple(widths);self.indices=[1] if source=='edit_large' else [0,1]
        self.attention=nn.ModuleDict()
        if pooling=='attention':
            self.attention=nn.ModuleDict({str(i):nn.Sequential(nn.Linear(widths[i],attention),nn.Tanh(),nn.Linear(attention,1,bias=False)) for i in self.indices})
        self.head=nn.Sequential(nn.Linear(xdim+sum(widths[i] for i in self.indices),hidden),nn.GELU(),nn.Dropout(dropout),nn.Linear(hidden,1))
    def forward(self,x,h):
        states=h[:,positions(self.k)].split(self.widths,dim=-1);pieces=[x]
        for i in self.indices:
            t=states[i]
            v=t.mean(1) if self.pooling=='mean' else (self.attention[str(i)](t).softmax(1)*t).sum(1)
            pieces.append(v)
        return self.head(torch.cat(pieces,dim=1)).flatten()
