"""Choice-order audit for redacted binary scenarios. No labels sent to the model."""
import json
from pathlib import Path
import torch
import torch.nn.functional as F
if __package__:
    from .replay33 import Runner,BASE,save
else:
    from replay33 import Runner,BASE,save


@torch.no_grad()
def run():
    runner=Runner()
    pairs=json.loads(Path('binary.json').read_bytes())
    texts=[]
    for context,choices in pairs:
        if len(choices)!=2:
            raise ValueError('Expected two alternatives')
        for x,y in [choices,choices[::-1]]:
            for task in ('Predict the human player choice.', 'Choose for long-term survival.'):
                texts.append(f'Stellaris. {task} {context}\nA: {x}\nB: {y}\nAnswer with one letter:')
    tok=runner.tok
    tok.padding_side='left'
    batch=tok(texts,padding=True,return_tensors='pt',add_special_tokens=False)
    valid=batch.attention_mask.bool().cuda()
    h=runner.body.embed_tokens(batch.input_ids).cuda()
    pos=(valid.long().cumsum(1)-1).clamp_min(0)
    pe=runner.body.rotary_emb(h,pos)
    mask=(torch.ones((h.shape[1],h.shape[1]),device='cuda',dtype=torch.bool).tril()[None,None,:,:]
          &valid[:,None,None,:])
    def apply(layer,x):
        return layer(x,position_embeddings=pe,attention_mask=mask,position_ids=pos,use_cache=False)
    for layer in runner.body.layers[:-4]:
        h=apply(layer.cuda(),h)
        layer.cpu()
    result={}
    for model in ['base','trained']:
        if model=='base':
            for k,p in runner.params.items():
                if 'lora_B' in k:
                    p.zero_()
        else:
            runner.restore(BASE)
        x=h
        for layer in runner.body.layers[-4:]:
            x=apply(layer,x)
        z=F.linear(runner.body.norm(x[:,-1]).float(),runner.head[:2])
        if not z.isfinite().all():
            raise ArithmeticError('Invalid scores')
        result[model]=(z[:,1]-z[:,0]).view(-1,2,2).cpu().tolist()
    save('order.json',result)


if __name__=='__main__':
    run()
