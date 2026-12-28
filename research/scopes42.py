"""Evaluate a bounded subset of Stellaris scope expressions on explicit snapshots.

Absence is only meaningful in a populated relation. Missing relations and unknown
predicates raise rather than granting a negated prerequisite. IDs are local to
one immutable observation, never player or game process handles.
"""
from dataclasses import dataclass, field, replace
import re


@dataclass(frozen=True)
class Frame:
    root: str
    path: tuple = ()
    senders: tuple = ()
    targets: tuple = ()

    @property
    def this(self):
        return self.path[-1] if self.path else self.root

    def enter(self,subject):
        if subject is None:
            raise ValueError('missing subject')
        return replace(self,path=self.path+(subject,))

    def event(self,subject):
        # A child event gets a fresh root and inherits named targets.
        return Frame(subject,(),(self.root,)+self.senders,self.targets)

    def save(self,name):
        copy=dict(self.targets)
        copy[name]=self.this
        return replace(self,targets=tuple(copy.items()))

    def resolve(self,key):
        key=key.lower() if not key.startswith('event_target:') else key
        if key=='this':
            return self.this
        if key=='root':
            return self.root
        if key.startswith('event_target:') and key[13:]:
            return dict(self.targets).get(key[13:])
        if re.fullmatch('(?:prev)+',key):
            depth=len(key)//4
            return ((self.root,)+self.path)[-1-depth] if depth<=len(self.path) else None
        if re.fullmatch('(?:from)+',key):
            depth=len(key)//4
            return self.senders[depth-1] if depth<=len(self.senders) else None
        raise ValueError('unsupported scope '+key)


def combine(op,values):
    if op=='AND':
        return all(values)
    if op=='OR':
        return any(values)
    if op in ('NOT','NOR'):
        return not any(values)
    if op=='NAND':
        return not all(values)
    raise ValueError('unsupported connective '+op)


@dataclass(frozen=True)
class Snapshot:
    rows: dict
    links: dict
    groups: dict
    fields: dict=field(default_factory=dict)

    def matches(self,expr,frame,logic='AND'):
        if not isinstance(expr,(tuple,list)):
            raise ValueError('expected trigger block')
        if frame.this not in self.rows:
            raise ValueError('unknown subject '+frame.this)
        # Do not short-circuit past unsupported predicates.
        tests=[self._test(k,v,frame) for k,v in expr]
        return combine(logic,tests)

    def _test(self,key,value,frame):
        subject=frame.this
        if key in ('AND','OR','NOT','NOR','NAND'):
            return self.matches(value,frame,key)
        if key in self.groups:
            subjects=self.groups[key].get(subject)
            if not isinstance(subjects,tuple):
                raise ValueError('missing collection '+key+' on '+subject)
            if not isinstance(value,(list,tuple)):
                raise ValueError('expected collection predicate')
            if not subjects:
                self._validate_empty(value,key)
            return any([self.matches(value,frame.enter(x)) for x in subjects])
        if key in self.links:
            if subject not in self.links[key]:
                raise ValueError('missing relation '+key+' on '+subject)
            dest=self.links[key][subject]
            if dest is None:
                self._validate_empty(value)
                return False
            return self.matches(value,frame.enter(dest))
        if key in ('is_same_value','exists'):
            if not isinstance(value,str):
                raise ValueError('invalid target')
            target=frame.resolve(value)
            if target is not None and target not in self.rows:
                raise ValueError('unobserved target')
            return target is not None if key=='exists' else target==subject
        if isinstance(value,(list,tuple)):
            dest=frame.resolve(key)
            if dest is None:
                self._validate_empty(value)
                return False
            return self.matches(value,frame.enter(dest))
        if key=='always' and value in ('yes','no'):
            return value=='yes'
        row=self.rows[subject]
        if key not in row:
            raise ValueError('unsupported condition '+key+' on '+subject)
        cell=row[key]
        if isinstance(cell,(set,frozenset)):
            return value in cell
        if isinstance(cell,bool):
            if value not in ('yes','no'):
                raise ValueError('invalid boolean '+key)
            return cell==(value=='yes')
        if not isinstance(cell,str):
            raise ValueError('missing predicate value '+key)
        return cell==value

    def _validate_empty(self,expr,group=None):
        if not isinstance(expr,(list,tuple)):
            raise ValueError('expected predicate block')
        for k,v in expr:
            if k in ('AND','OR','NOT','NOR','NAND'):
                self._validate_empty(v,group)
            elif k in self.links or k in self.groups:
                self._validate_empty(v,k)
            elif k in ('is_same_value','exists'):
                Frame('root').resolve(v)
            elif isinstance(v,(list,tuple)):
                Frame('root').resolve(k)
                self._validate_empty(v)
            elif k=='always' and v in ('yes','no'):
                continue
            elif k not in self.fields.get(group,()) and (
                    group in self.fields or not any(k in row for row in self.rows.values())):
                raise ValueError('unsupported predicate in empty domain '+k)
