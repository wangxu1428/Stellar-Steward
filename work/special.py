# Specialized designations. Do not impose a workforce test on a wilderness conversion.
extra_designs=' '.join('has_designation = col_'+s for s in ['resort','pleasure','penal','slave'])
for spec_id in ['penal','resort','slave','wilderness']:
    path='colony_automation/00_'+spec_id+'_automation.txt'
    original=db(path)
    out=[]
    for selector in re.findall(r'(?m)^(\w+)\s*=\s*\{',original):
        item=bracket(original,selector)
        names=re.findall(r'has_designation\s*=\s*(\w+)',bracket(item,'available'))
        assertion='OR = { '+' '.join('has_designation = '+s for s in names)+' }'
        if spec_id=='wilderness':
            extra_designs+=' has_designation = '+names[0]
            # These worlds use biomass rather than a regular labor pool.
            player='has_building_construction = no'
            if names[0]=='col_wilderness_forge':player+=' owner = { sst_forge_input = no }'
        else:player='sst_construction = yes'
        selector_gate='exists = owner '+switch15_gate(spec_id)+assertion+' OR = { sst_managed = no AND = { '+player+' } }'
        d=bracket(item,'prio_districts').split()
        z=bracket(item,'prio_zones').split()
        choices=re.findall(r'building\s*=\s*(building_\w+)',bracket(item,'buildings'))
        assert names and choices
        if spec_id=='wilderness':selector_gate=wild_war(names[0],selector_gate,assertion,d,z,choices,out)
        lines=[selector+' = {','    category = "planet_automation_designation_construction"','    available = { '+selector_gate+' }']
        for tag,fields in [('prio_districts',d),('prio_zones',z)]:
            if fields:lines.append('    '+tag+' = { '+' '.join(fields)+' }')
        lines.append('    buildings = {')
        for i,k in enumerate(choices):
            cond='';n=choices[:i+1].count(k);cap=''
            if k=='building_overseer_homes':cap=' planet_limit = '+str(n)
            if k=='building_cradle_of_rebirth' and n==1:cap=' planet_limit = 1'
            if k in ('building_luxury_residence','building_commercial_zone','building_precinct_house','building_state_academy','building_slave_processing'):
                m=k.replace('building_','').replace('state_academy','precinct_house')
                cond='owner = { '+m+'_upkeep_affordable = yes }'
                if k=='building_luxury_residence' or k=='building_commercial_zone' or spec_id=='penal':
                    capn=[2,3,5,8][n-1] if k=='building_luxury_residence' else n
                    cond+=' num_buildings = { type = '+k+' value < '+str(capn)+' }'
            if k in ('building_production_center','building_psi_corps'):
                cond='owner = { has_psionic_ascension = yes }'
                if spec_id=='resort':
                    cond='has_designation = col_pleasure owner = { psi_corps_upkeep_affordable = yes } num_buildings = { type = building_psi_corps value < 1 }'
            if cond:cond=' available = { '+cond+' }'
            lines.append(f'        {i+1} = {{ building = {k}{cap}{cond} }}')
        out.append('\n'.join(lines+['    }','}']))
    emit('common/'+path,'\n\n'.join(out))
