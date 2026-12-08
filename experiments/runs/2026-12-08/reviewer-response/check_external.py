from common import *
import javalang,six,numpy as np,torch
from transformers import AutoTokenizer
from compass_model import PairModel,contrastive
torch.set_num_threads(2)
checks=[]
source='int f(int a) { /* comment */ return a + 1; }'
tokens=list(javalang.tokenizer.tokenize(source));view=' '.join(x.value for x in tokens)
assert [(type(x).__name__,x.value) for x in tokens]==[(type(x).__name__,x.value) for x in javalang.tokenizer.tokenize(view)]
checks.append('javalang-six-import-and-lexical-equivalence')
tok=AutoTokenizer.from_pretrained(MODELS/'bert-base-uncased',local_files_only=True)
net=PairModel(MODELS/'bert-base-uncased')
array=tok(['int f(){return 1;}','int f(){return 2;}'],max_length=32,padding='max_length',truncation=True,return_tensors='pt')['input_ids']
net.train();value=net(array,array.flip(0));assert value.shape==(2,)
loss=torch.nn.functional.binary_cross_entropy_with_logits(value,torch.tensor([1.,0.]));loss.backward()
assert torch.isfinite(loss);checks.append('real-bert-pair-forward-backward')
net.zero_grad();net.encoder.gradient_checkpointing_enable()
loss=contrastive(net.encoder,array,array);loss.backward();assert torch.isfinite(loss)
checks.append('real-bert-contrastive-forward-backward')
save(ROOT/'external-implementation-check.json',dict(passed=True,checks=checks,six=six.__version__,javalang=javalang.__version__,scope='Synthetic code strings only, real pinned BERT model; no experimental candidates or labels.'))
print(json.dumps(dict(passed=True,checks=checks)))
