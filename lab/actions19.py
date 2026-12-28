"""Private game telemetry. New ship orders are movement/AI events, not invoices."""
from .panel17 import entries


def hooks(tag,rows):
    events=['namespace = ssttrace']
    actions=[]
    for i,(hook,scope,kind) in enumerate((
        ('on_pop_group_resettled','pop_group','move'),
        ('on_claim_system','country','claim'),
        ('on_policy_changed','country','policy'),
        ('on_ship_built','ship','delivery')),1):
        clauses=[]
        for key in entries(tag,rows):
            fields='|'.join('[This.scriptval__sstobs_stock_'+r+']'
                            for r in ('energy','unity','alloys','influence'))
            amount='|[Root.local_pop_amount]' if kind=='move' else ''
            clauses.append(f'''if = {{
                limit = {{ has_country_flag = sstpanel_{key} }}
                log = "SSTTRACE|{key}|[GetDate]|{kind}|{fields}{amount}"
            }}''')
        body='\n'.join(clauses)
        if scope!='country':
            body='if = { limit = { exists = owner } owner = { '+body+' } }'
        events.append(f'''{scope}_event = {{
            id = ssttrace.{i}
            hide_window = yes
            is_triggered_only = yes
            immediate = {{ {body} }}
        }}''')
        actions.append(f'{hook} = {{ events = {{ ssttrace.{i} }} }}')
    return {'events/sst_trace19.txt':'\n'.join(events),
            'common/on_actions/sst_trace19.txt':'\n'.join(actions)}
