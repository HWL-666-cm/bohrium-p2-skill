# -*- coding: utf-8 -*-
import json, io, urllib.request, time
CH = ['challenge-98e5a474','challenge-1bd90d8a','challenge-83d4f050','challenge-9034312d',
      'graphical-abstract-7030fff2','challenge-20870c35','ppt-c7b80f0d','ppt-6ad93034','ppt-710fbc72']
out={}
for cid in CH:
    rows=[]; page=1
    while page<=12:
        try:
            d=json.load(urllib.request.urlopen(f'https://play.bohrium.com/api/challenges/{cid}/attempts?limit=100&page={page}',timeout=25))
        except Exception as e:
            break
        a=d.get('attempts',[])
        if not a: break
        rows.extend(a)
        if len(rows)>=d.get('total',0) or len(a)<100: break
        page+=1
        time.sleep(0.2)
    out[cid]=rows
    print(cid, len(rows), flush=True)
json.dump(out, io.open('_p2_fresh.json','w',encoding='utf-8'), ensure_ascii=False)
print('DONE', flush=True)
