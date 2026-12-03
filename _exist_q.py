# -*- coding: utf-8 -*-
import json, urllib.request, time
CH = {
 'challenge-98e5a474':'1 示意图','challenge-1bd90d8a':'2 数据图表','challenge-83d4f050':'3 机制图',
 'challenge-9034312d':'4 装置路线','graphical-abstract-7030fff2':'5 图形摘要',
 'challenge-20870c35':'6 汇报组织','ppt-c7b80f0d':'7 论文转PPT',
 'ppt-6ad93034':'8 PPT生成编辑','ppt-710fbc72':'9 PPT模板适配',
}
for cid,label in CH.items():
    best=0; cnt=0; scores=[]
    page=1
    while page<=15:
        try:
            d=json.load(urllib.request.urlopen(f'https://play.bohrium.com/api/challenges/{cid}/attempts?limit=100&page={page}',timeout=25))
        except Exception as e:
            break
        a=d.get('attempts',[])
        if not a: break
        for r in a:
            if str(r.get('authorId')).lower()=='exist':
                st=(r.get('scoringState') or {}).get('state')
                s=r.get('score')
                if s is not None and st=='final':
                    cnt+=1; scores.append(round(s,2)); best=max(best,s)
        if len(a)<100: break
        page+=1
    print(f'{label:12s} | 最高{best:6.2f} | 有效{cnt}次 | {sorted(scores,reverse=True)}', flush=True)
