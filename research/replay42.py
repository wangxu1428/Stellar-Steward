"""Predictions on a labelled synthetic topology, independent of native output."""
from .scopes42 import Frame, Snapshot, combine
from .rules30 import blocks


def scope_predictions():
    c,h,s,t='actor','capital','system','star'
    world=Snapshot({c:{},h:{'has_planet_flag':{'ssx_first'}},s:{},t:{'has_planet_flag':{'ssx_other'}}},
                   {'owner':{h:c,t:None}}, {'any_system_planet':{s:(h,t)}})
    actor=Frame(c).save('ssx_actor')
    cap=actor.enter(h).save('ssx_cap')
    home=cap.enter(s).save('ssx_home')
    star=home.enter(t).save('ssx_star')
    child=cap.event(h)
    grandchild=child.enter(c).event(c)
    # Saving a target in a nested scope does not change the caller's root.
    delayed=Frame(c,targets=star.targets).event(c)
    fresh=Frame(c)
    output={}

    def test(name,frame,text,day=3):
        output[(day,name)]=int(world.matches(blocks(text),frame))

    def same(name,frame,scope,target,day=3):
        test(name,frame,scope+' = { is_same_value = '+target+' }',day)

    capital='event_target:ssx_cap'
    sender='event_target:ssx_actor'
    same('this_cap',cap,'this',capital)
    same('cap_prev',cap,'prev','root')
    test('root_is_cap',cap,'is_same_value = root')
    same('cap_owner',cap,'owner','root')
    test('nested_prev',cap,'owner = { prev = { is_same_value = '+capital+' } }')
    test('scripted',cap,'is_same_value = '+capital+' owner = { is_same_value = root }')
    same('forward_prev',cap,'prev','root')
    test('forward_this',cap,'is_same_value = '+capital)
    test('star_is_cap',star,'is_same_value = '+capital)
    same('star_prev',star,'prev','event_target:ssx_home')
    same('star_prevprev',star,'prevprev',capital)
    same('star_prev3',star,'prevprevprev','root')

    def any_planet(conditions):
        return 'any_system_planet = { '+conditions+' }'

    first='has_planet_flag = ssx_first'
    other='has_planet_flag = ssx_other'
    test('exists_first',home,any_planet(first))
    test('exists_other',home,any_planet(other))
    test('one_witness',home,any_planet(first+' '+other))
    test('two_witnesses',home,any_planet(first)+' '+any_planet(other))
    test('scope_filter',home,any_planet(first+' owner = { is_same_value = root }'))
    test('empty_any',home,any_planet('has_planet_flag = ssx_never'))
    for key,op in [('negated_pair','NOT'),('nor_pair','NOR'),('nand_pair','NAND')]:
        test(key,home,op+' = { always = yes always = no }')
    test('pop_scope',cap,'is_same_value = '+capital)
    test('planet_self',child,'is_same_value = '+capital)
    same('planet_from',child,'from',sender)
    test('planet_root',child,'is_same_value = root')
    test('nested_root',grandchild,'is_same_value = '+sender)
    same('nested_from',grandchild,'from',capital)
    same('nested_fromfrom',grandchild,'fromfrom',sender)
    test('after_cap',actor,'is_same_value = '+sender)
    for op in ('AND','OR','NOT','NOR','NAND'):
        for a in ('yes','no'):
            for b in ('yes','no'):
                output[3,op+'_'+a+'_'+b]=int(combine(op,[a=='yes',b=='yes']))
    test('delayed_target',delayed,'exists = '+capital,5)
    same('delayed_actor',delayed,'from','root',5)
    test('fresh_target',fresh,'exists = '+capital,8)
    test('fresh_flag',fresh.enter(h),first,8)
    return output
