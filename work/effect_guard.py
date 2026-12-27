"""Mirror the observed Stellaris 4.6.2 post-initialization depth boundary."""
from pathlib import Path
import re
from functools import lru_cache


def effect_graph(definitions,events):
    # The generator owns this namespace. Exclude comments, strings and
    # left-hand definitions. Follow calls under all branches, even dead ones.
    call=re.compile(r'\b(sst_joint_calc_[0-9]+)\s*=\s*yes\b')
    def clean(src):return re.sub(r'"[^"]*"|#[^\n]*','',src)
    def body(src,opening):
        depth=0
        for i in range(opening,len(src)):
            if src[i]=='{':depth+=1
            elif src[i]=='}':
                depth-=1
                if depth==0:return src[opening+1:i]
        raise ValueError('Unterminated generated effect')
    def extract(pattern,source):
        found={}
        src=clean(source)
        for match in re.finditer(pattern,src,re.M):
            key=match[1]
            if key in found:raise ValueError('Duplicate '+key)
            found[key]=call.findall(body(src,match.end()-1))
        return found
    graph=extract(r'^(sst_joint_calc_[0-9]+)\s*=\s*\{',definitions)
    pages={}
    src=clean(events)
    for match in re.finditer(r'^(?:carrier|country)_event\s*=\s*\{',src,re.M):
        text=body(src,match.end()-1)
        m=re.search(r'\bid\s*=\s*sstew\.(\d+)\b',text)
        if not m:raise ValueError('Missing event id')
        page=int(m[1])
        if page in pages:raise ValueError('Duplicate page')
        pages[page]=call.findall(text)
    if not graph or not pages:raise ValueError('Empty generated program')
    visiting=set()
    @lru_cache(None)
    def path(key):
        if key not in graph:raise ValueError('Unknown scripted effect '+key)
        if key in visiting:raise ValueError('Cyclic scripted effect '+key)
        visiting.add(key)
        result=(key,)+max((path(k) for k in graph[key]),key=len,default=())
        visiting.remove(key)
        return result
    longest=max((path(k) for k in graph),key=len)
    rows={p:max((path(k) for k in calls),key=len,default=()) for p,calls in pages.items()}
    return dict(depth=len(longest),chain=longest,definitions=len(graph),pages=len(pages),
                at_limit=[p for p,v in rows.items() if len(v)>=5],
                invalid=[p for p,v in rows.items() if len(v)>5])


def verify_program(root):
    root=Path(root)
    result=effect_graph((root/'common/scripted_effects/sst_joint11.txt').read_text('utf8'),
                        (root/'events/sst_steward_events.txt').read_text('utf8'))
    # The failed client rejected a six-call chain. Leave one level of slack.
    if result['depth']>=5:raise ValueError('Unsafe scripted effect chain: '+str(result['chain']))
    return result


def check_examples():
    def event(name):return 'country_event = { id = sstew.701 immediate = { '+name+' = yes } }'
    def fixture(n):
        return '\n'.join('sst_joint_calc_'+str(i)+' = { if = { limit = { always = yes } '+
                   (('sst_joint_calc_'+str(i-1)+' = yes') if i else 'clear_variable = sst_n')+
                   ' } }' for i in range(n))
    assert effect_graph(fixture(6),event('sst_joint_calc_5'))['invalid']==[701]
    assert effect_graph(fixture(4),event('sst_joint_calc_3'))['at_limit']==[]
    for source in (fixture(2).replace('clear_variable = sst_n','sst_joint_calc_1 = yes'),
                   fixture(2).replace('clear_variable = sst_n','sst_joint_calc_100 = yes')):
        try:effect_graph(source,event('sst_joint_calc_1'))
        except ValueError:continue
        raise AssertionError('Unreachable or recursive reference accepted')
    return 4


if __name__=='__main__':
    import sys
    check_examples()
    print(verify_program(sys.argv[1]))
