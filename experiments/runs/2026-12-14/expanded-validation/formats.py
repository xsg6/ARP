from shared import *
FENCE=re.compile(r'^[ \t]*[~\x60]{3}([a-zA-Z]*)[ \t]*\r?\n(.*?)^[ \t]*[~\x60]{3}[ \t]*(?=\r?$)',re.M|re.S)
def one(item):return len(item['regions'])==1 and bool(item['regions'][0]['original'])
def prefix(item):
    return chr(96)*3+'java\n' if one(item) else '{"'+item['regions'][0]['id']+'": "'
def prompt(item):
    s=fs.repair_prompt(item)
    if one(item):
        return s+'\nOutput only the replacement for the marked region inside one java code fence. Do not echo the enclosing method or surrounding code. Close the fence on its own line.'
    return s+'\nProvide just one JSON object with these exact keys: '+json.dumps([r['id'] for r in item['regions']])+'. Use JSON string values, escape quotes and newlines. No explanation.'
def unique_pairs(items):
    if len(set(k for k,v in items))!=len(items):raise ValueError('duplicate keys')
    return dict(items)
def parse(raw,item):
    fences=list(FENCE.finditer(raw))
    body=raw.strip()
    if len(fences)>1:return None,'ambiguous_fences'
    if fences:
        f=fences[0]
        if f[1].lower() not in ('', 'java' if one(item) else 'json'):return None,'unexpected_language'
        if raw[:f.start()].count(chr(96)*3)+raw[f.end():].count(chr(96)*3)>0:return None,'ambiguous_fences'
        body=f[2]
    if one(item):
        if not fences:return None,'missing_complete_fence'
        vals=[body.strip('\r\n')]
    else:
        if not fences and chr(96)*3 in body:return None,'partial_fence'
        try:
            start=body.index('{')
            val,stop=json.JSONDecoder(object_pairs_hook=unique_pairs).raw_decode(body,start)
            if '{' in body[stop:] or '}' in body[stop:] or '}' in body[:start]:return None,'ambiguous_json'
        except (ValueError,TypeError):return None,'invalid_json'
        keys=[r['id'] for r in item['regions']]
        if not isinstance(val,dict) or set(keys)!=set(val) or any(not isinstance(v,str) for v in val.values()):return None,'invalid_map'
        vals=[val[k].strip('\r\n') for k in keys]
    try:
        for v in vals:v.encode('utf8')
    except UnicodeError:return None,'invalid_unicode'
    if any('\x00' in v or chr(96)*3 in v for v in vals):return None,'invalid_body'
    if all(normalize(v)==normalize(r['original']) for v,r in zip(vals,item['regions'],strict=True)):return None,'no_change'
    return vals,'parsed'
def tests():
    a=dict(regions=[dict(id='1',original='x();')]);b=dict(regions=[*a['regions'],dict(id='2',original='')])
    s=prefix(a)+'y();\n'+chr(96)*3
    assert parse('Here is the code.\n'+s+'\nDone.',a)==(['y();'],'parsed')
    assert parse(s+'\n'+s,a)[0] is None and parse(s[:-1],a)[0] is None
    assert parse('{"1":"a","2":""}',b)[0]==['a','']
    assert parse('{"1":"b","1":"a","2":""}',b)[0] is None
    assert parse('{"1":"a"}',b)[0] is None and parse('{"1":"a","2":2}',b)[0] is None
    assert parse('{"1":"a","2":""} {"1":"b"}',b)[0] is None
    assert parse(prefix(a)+'x();\n'+chr(96)*3,a)[0] is None
def audit():
    tests()
    for m in GEN:
        counts=collections.Counter();rows=[]
        for path in sorted((NEW/m/'draws').glob('*/*.json')):
            bug=path.parent.name;item=view(read(NEW/'roster'/(bug+'.json')))
            for d in read(path):
                old=d['replacements'];new,why=parse(d['raw'],item)
                counts['draws']+=1;counts['old']+=int(old is not None);counts['adapted']+=int(new is not None)
                counts['rescued']+=int(old is None and new is not None)
                counts['rejected_old']+=int(old is not None and new is None)
                counts['conflicting']+=int(old is not None and new is not None and old!=new)
                rows.append(dict(bug=bug,index=d['draw'],original=d['parse'],new=why,raw_sha=digest(d['raw']),replacements=new))
        assert counts['conflicting']==0
        jsonl(X/'audit'/(m+'-parse.jsonl'),rows)
        save(X/'audit'/(m+'-parse.json'),dict(model=m,**counts))
        log('parse_audit',model=m,**counts)
if __name__=='__main__':
    dirs(X,'audit');audit()
