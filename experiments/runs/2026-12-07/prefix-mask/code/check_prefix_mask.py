"""Check all-masked/duplicate safety and exact unmasked-network equivalence."""
import argparse,json
from pathlib import Path
import torch
from optimization_score_hardneg import Network as Original
from optimization_score_masked import Network as Masked
from prefix_mask import tests

p=argparse.ArgumentParser();p.add_argument('output',type=Path);args=p.parse_args()
tests();torch.manual_seed(57)
original=Original('fusion',3,[2,4]).eval();masked=Masked('fusion',3,[2,4]).eval()
masked.load_state_dict(original.state_dict())
x=torch.randn(2,3);h=torch.randn(2,5,6)
extras=torch.stack([torch.ones(2,5),torch.arange(5).repeat(2,1)],dim=-1)
with torch.inference_mode():
    expected=original(x,h);actual=masked(x,torch.cat([h,extras],dim=-1))
    assert torch.equal(expected,actual),(expected,actual)
    extras[:,:,0]=0
    assert torch.isfinite(masked(x,torch.cat([h,extras],dim=-1))).all()
result=dict(passed=True,duplicate_and_empty_mask_tests=True,all_valid_equal_to_original_bitwise=True,
    scope='Implementation safety/invariance only, no efficacy claim')
args.output.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result))
