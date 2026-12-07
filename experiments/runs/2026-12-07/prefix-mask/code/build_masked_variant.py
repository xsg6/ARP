"""Generate an auditable matched-training variant from the frozen hard-negative scorer."""
from pathlib import Path

base=Path(__file__).resolve().parent
source=(base/'optimization_score_hardneg.py').read_text()
def replace(old,new):
    global source
    assert source.count(old)==1,(old,source.count(old))
    source=source.replace(old,new)
replace("MODES=('edit','last','fusion3','fusion5','fusion10')","MODES=('fusion5','fusion10')\nfrom prefix_mask import extras,valid_mask")
replace("    def forward(self,x,h):\n        blocks=[self.edit_norm(x)]",
        "    def forward(self,x,h):\n        mask=valid_mask(h[:,:,-2]>0,h[:,:,-1])\n        h=h[:,:,:-2]\n        blocks=[self.edit_norm(x)]")
replace("(self.attention[i](t).softmax(1)*t).sum(1)","(self.attention[i](t).masked_fill(~mask[:,:,None],-torch.inf).softmax(1)*t).sum(1)")
replace("    rows=original+refs","    rows=original+refs\n    added,mask_seconds=extras(rows,args.previous.parent/'full-suite-combined/candidate-spool',args.previous.parent.parent/'models',args.output)\n    h=np.concatenate((h,added),axis=-1)")
replace("name='hard-'+mode","name='masked-'+mode")
replace("architecture='Per-block parameter-free LayerNorm, hidden64, attention16, dropout0.1'",
        "architecture='Matched hidden64/attention16/dropout0.1; metadata header and duplicate-position attention mask; all-masked fallback last'")
replace("edit_dim=x.shape[1],epochs=12,density_indexes=density,parameter_count=",
        "edit_dim=x.shape[1],epochs=12,density_indexes=density,representation='existing_prefixes_header_duplicate_mask_v1',parameter_count=")
replace("'score_seconds','feature_seconds']","'score_seconds','feature_seconds','mask_preprocessing_seconds']")
replace("feature_seconds=extraction+oof_seconds[i]))","feature_seconds=extraction+oof_seconds[i]+mask_seconds[i],mask_preprocessing_seconds=mask_seconds[i]))")
(base/'optimization_score_masked.py').write_text(source)
print(str(base/'optimization_score_masked.py'))
