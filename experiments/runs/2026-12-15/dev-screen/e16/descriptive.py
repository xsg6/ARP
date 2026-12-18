"""E16. Audit the saved original paired paths. No new order or cost assumptions."""
from prefix import read,D,ROOT,NS,unpack
def describe(g,c):
    case=g+'_'+str(c)
    plan=read(D/'plans.json');starts=plan['starts']
    ev=read(ROOT/'e1'/(g+'_events.json'));cost=read(D/'summary.json')[case]
    data=unpack(read(D/(case+'.json')))
    pairs=unpack(read(D/'pairs.json'))['cells'][case]
    out={}
    for a,b in [('R.win','F.win'),('R.win','R.lex'),('R.win','R.light'),('R.win','R.cheap'),('R.light','F.light')]:
        dif=[];slack=[];replacement=[];tally=[0,0,0]
        for p,d in data.items():
            xs=d['all'][a];ys=d['all'][b]
            for queue,l,r in zip(starts[p]['all'],xs,ys):
                delta=0
                for bug,x,y in zip(queue,l[-1],r[-1]):
                    def view(t):
                        token=t[6]
                        known=token>=0 and ev[bug][token][2]==1
                        return dict(rank=t[4] if token>=0 else 0,id=token,known=known,done=t[4],
                                    first=t[0],hit=t[5],switches=t[7],prep=t[1])
                    left,right=view(x),view(y)
                    record=dict(project=p,start=queue[0],bug=bug,left=left,right=right)
                    if left['known']!=right['known']:
                        delta+=int(left['known'])-int(right['known'])
                        dif.append(record)
                    if x[6]!=y[6] and min(x[6],y[6])>=0:replacement.append(record)
                    if left['known'] and x[7]:slack.append(((c*NS-x[5])/x[7]/NS,record))
                tally[0 if delta>0 else 1 if delta<0 else 2]+=1
        assert sum(tally)==70
        smallest=list(min(slack,key=lambda z:z[0])) if slack else None
        assert (smallest[0] if smallest else None)==cost['all'][a]['known_slack']
        diff=sum((1 if v['left']['known'] else -1)/len(starts[v['project']]['all']) for v in dif)
        k=a+'--'+b
        assert abs(diff-pairs[k]['full'][0])<1e-8
        out[k]=dict(positive_negative_tied=tally,critical=smallest,different_known=dif,
                    replacements=replacement,drop_project=pairs[k]['project'])
    return out
if __name__=='__main__':
    result={g+'_'+str(c):describe(g,c) for g in ('qwen','deepseek') for c in (180,600)}
    p=D/'descriptive.json'
    if p.exists():assert unpack(read(p))==result
    else:
        from prefix import save,pack
        save('descriptive',pack(result))
    print('OK 1400 start-level comparisons and switch margins')
