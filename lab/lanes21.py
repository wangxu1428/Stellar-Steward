"""Read-only laboratory graph for geometric reinforcement screening.

Distances are sums of saved hyperlane lengths, not dates or permission to move.
No gateway or diplomacy assumptions are applied to the raw graph.
"""
from heapq import heappop, heappush
import re
from zipfile import ZipFile
from .order_save16 import _block, _records, _num, _require, _one


def _length(value):
    """Save distances in integer millionths, never round decimal links."""
    _require(re.fullmatch(r'\d+(?:\.\d{1,6})?',value),'length precision')
    whole,_,tail = value.partition('.')
    return int(whole)*10**6+int(tail.ljust(6,'0'))


def nearest(edges, yards, targets):
    """Return (distance, yard system) or None. Input may be a directed graph."""
    remaining = set(targets)
    best = {}
    heap = []
    for source in set(yards):
        best[source] = (0,source)
        heappush(heap,(0,source,source))
    result = dict.fromkeys(remaining)
    while heap and remaining:
        cost,origin,node = heappop(heap)
        if best[node] != (cost,origin):
            continue
        if node in remaining:
            result[node] = cost,origin
            remaining.remove(node)
        for other,length in edges[node]:
            label = cost+length,origin
            if other not in best or label < best[other]:
                best[other] = label
                heappush(heap,(*label,other))
    return result


def reverse(edges):
    rev = {u:[] for u in edges}
    for u,items in edges.items():
        for v,w in items:
            _require(w>0,'positive cost')
            rev[v].append((u,w))
    return rev


def per_fleet(rev, yards, targets):
    """Independent reverse graph search, one per destination, including duplicates."""
    outputs = []
    for target in targets:
        work = [(0,target)]
        visited = set()
        answer = None
        while work:
            distance,node = heappop(work)
            if node in visited:
                continue
            visited.add(node)
            if node in yards:
                answer = distance,node
                break
            for v,length in rev[node]:
                if v not in visited:
                    heappush(work,(distance+length,v))
        outputs.append(answer)
    return outputs


def screen(rev, yards, targets):
    """Use only a per-call cache. Do not carry routes across changes of ownership."""
    found = {}
    result = []
    for target in targets:
        if target in yards:
            result.append((0,target))
        else:
            if target not in found:
                found[target] = per_fleet(rev,yards,(target,))[0]
            result.append(found[target])
    return result


def read(path, *, by_country=False):
    """Parse canonical tab-separated 4.6.2 laboratory saves only."""
    with ZipFile(path) as z:
        info = z.getinfo('gamestate')
        _require(info.file_size < 128*1024**2,'save size')
        t = z.read(info).decode('utf8').replace('\r\n','\n')
    _require('v4.6.2"' in t[:80],'version')
    def records(key):
        return _records(_block(t,key,0),1)
    stars = records('galactic_object')
    edges = {}
    station = {}
    for i,row in stars.items():
        links = []
        if '\t\thyperlane=' in row:
            body = _block(row,'hyperlane',2)
            for part in re.findall(r'^\t{3}\{\n([\s\S]*?)^\t{3}\}$',body,re.M):
                dest = _num(part,'to',4)
                cost = _length(_one(r'^\t{4}length=(\S+)$',part,'length'))
                _require(dest in stars and cost>0 and dest!=i,'link')
                links.append((dest,cost))
            _require(len(links)==body.count('to=') and len(links)==body.count('length='),'lane count')
        edges[i] = links
        for bid in _block(row,'starbases',2).split():
            if bid == '4294967295':
                continue
            _require(int(bid) not in station,'duplicate station')
            station[int(bid)] = i
    bases = _records(_block(_block(t,'starbase_mgr',0),'starbases',1),2)
    ships = records('ships')
    fleets = records('fleet')
    dock_system = {}
    for bid,base in bases.items():
        if not re.search(r'^\t{3}modules=\n\t{3}\{\n[^\n]*\d+=shipyard(?=\s)',base,re.M):
            continue
        fleet = _num(ships[_num(base,'station',3)],'fleet',2)
        _require('ship_class=shipclass_starbase\n' in fleets[fleet],'station fleet')
        dock_system[fleet] = station[bid]
    groups = {}
    missing = 0
    for cid,country in records('country').items():
        if '\t\ttype="default"\n' not in country:
            continue
        owned = _block(_block(country,'fleets_manager',2),'owned_fleets',3)
        ids = [int(x) for x in re.findall(r'^\t{5}fleet=(\d+)$',owned,re.M)]
        _require(len(ids)==owned.count('fleet='),'owned fleets')
        yards = {dock_system[j] for j in ids if j in dock_system}
        goals = []
        for j in ids:
            fleet = fleets[j]
            if '\t\tship_class=shipclass_military\n' not in fleet:
                continue
            move = _block(fleet,'movement_manager',2)
            system = _num(_block(move,'coordinate',3),'origin',4)
            if system in stars:
                goals.append(system)
            else:
                missing += 1
        groups[cid]=(yards,goals)
    _require(stars and groups and any(g for _,g in groups.values()),'empty sample')
    return edges,(groups if by_country else list(groups.values())),missing
