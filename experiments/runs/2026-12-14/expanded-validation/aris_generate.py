"""ARIS hardware adapter. Delegate prompts, RNG, generation, scoring and writes to frozen scripts."""
from shared import *
import generate
original_packer=generate.contiguous
MiB=2**20

def pack(model,default_memory):
    import torch
    if not torch.cuda.is_available():return 'auto'
    free=[torch.cuda.mem_get_info(i)[0] for i in range(torch.cuda.device_count())]
    extra=int(os.getenv('ARIS_EXTRA','0'))
    for primary,other in [(3000,2200),(2450,1800),(2050,1450)]:
        room={i:max(0,v-((other if i else primary)+extra)*MiB) for i,v in enumerate(free)}
        plan=original_packer(model,room)
        if plan!='auto':
            log('aris_all_gpu',model=model.name,free_mib=[int(v/MiB) for v in free],primary=primary+extra,other=other+extra,layout=collections.Counter(plan.values()))
            return plan
    log('aris_cpu_offload',model=model.name,free_mib=[int(v/MiB) for v in free])
    return 'auto'
if __name__=='__main__':
    generate.contiguous=pack
    generate.main(sys.argv[1],sys.argv[2])
