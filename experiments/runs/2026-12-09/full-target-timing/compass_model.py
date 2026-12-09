import torch
from torch import nn
from transformers import AutoModel

class PairModel(nn.Module):
    def __init__(self,path):
        super().__init__()
        self.encoder=AutoModel.from_pretrained(path,local_files_only=True)
        self.dropout=nn.Dropout(.5)
        self.fc=nn.Linear(self.encoder.config.hidden_size*5+2,1)
    def forward(self,a,b):
        x=self.encoder(input_ids=a,attention_mask=a.ne(0)).pooler_output
        y=self.encoder(input_ids=b,attention_mask=b.ne(0)).pooler_output
        z=torch.cat([x,y,x+y,x-y,x*y,torch.cosine_similarity(x,y).unsqueeze(1),torch.pairwise_distance(x,y).unsqueeze(1)],dim=1)
        return self.fc(self.dropout(z)).flatten()

def contrastive(encoder,a,b):
    pieces=[]
    # Gradient checkpointing permits a fixed eight-example contrastive batch with small forward chunks.
    for tokens in (a,b):
        values=[]
        for start in range(0,len(tokens),2):
            x=tokens[start:start+2];values.append(encoder(input_ids=x,attention_mask=x.ne(0)).pooler_output)
        pieces.append(torch.cat(values))
    z=torch.nn.functional.normalize(torch.cat(pieces),dim=-1)
    logits=z@z.T/.5
    logits=logits.masked_fill(torch.eye(len(z),device=z.device,dtype=torch.bool),float('-inf'))
    target=(torch.arange(len(z),device=z.device)+len(a))%len(z)
    return torch.nn.functional.cross_entropy(logits,target)
