# -*- coding: utf-8 -*-
import json, io, urllib.request, time

CH = {
 'challenge-98e5a474': '第一题 示意图',
 'challenge-1bd90d8a': '第二题 数据图表',
 'challenge-83d4f050': '第三题 机制图',
 'challenge-9034312d': '第四题 装置路线',
 'graphical-abstract-7030fff2': '第五题 图形摘要',
 'challenge-20870c35': '第六题 汇报组织',
 'ppt-c7b80f0d': '第七题 论文转PPT',
 'ppt-6ad93034': '第八题 PPT编辑',
 'ppt-710fbc72': '第九题 模板适配',
}

out = {}
for cid, name in CH.items():
    rows = []
    page = 1
    while page <= 12:
        url = f'https://play.bohrium.com/api/challenges/{cid}/attempts?limit=100&page={page}'
        try:
            d = json.load(urllib.request.urlopen(url, timeout=25))
        except Exception as e:
            print(name, 'page', page, 'ERR', str(e)[:50], flush=True)
            break
        a = d.get('attempts', [])
        if not a:
            break
        rows.extend(a)
        if len(rows) >= d.get('total', 0):
            break
        page += 1
        time.sleep(0.3)
    out[cid] = rows
    print(name, len(rows), '条', flush=True)

json.dump(out, io.open('_p2_attempts_now.json', 'w', encoding='utf-8'), ensure_ascii=False)
print('DONE', flush=True)
