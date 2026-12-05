# -*- coding: utf-8 -*-
import json,io,urllib.request,time,sys
CH={'challenge-98e5a474':'1','challenge-1bd90d8a':'2','challenge-83d4f050':'3','challenge-9034312d':'4','graphical-abstract-7030fff2':'5','challenge-20870c35':'6','ppt-c7b80f0d':'7','ppt-6ad93034':'8','ppt-710fbc72':'9'}
out={}
try:
    out=json.load(io.open('_p2_live.json',encoding='utf-8'))
except Exception:
    out={}
for cid,name in CH.items():
    rows=out.get(cid,[]); seen={r['id'] for r in rows}; page=1
    while page<=15:
        url=f'https://play.bohrium.com/api/challenges/{cid}/attempts?limit=100&page={page}'
        try:
            d=json.load(urllib.request.urlopen(url,timeout=25))
        except Exception as e:
            time.sleep(2); page+=1; continue
        rs=d.get('attempts',[]); total=d.get('total',0)
        add=[r for r in rs if r['id'] not in seen]
        for r in add: seen.add(r['id'])
        rows+=add
        if len(rs)<100 or len(rows)>=total: break
        page+=1; time.sleep(0.2)
    out[cid]=rows
    json.dump(out,io.open('_p2_live.json','w',encoding='utf-8'),ensure_ascii=False)
    print('第%s题 %d条 (total=%d)'%(name,len(rows),total),flush=True)
print('DONE',flush=True)
