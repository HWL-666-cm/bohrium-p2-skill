# -*- coding: utf-8 -*-
import json, io, urllib.request, time

CH = {
 'challenge-98e5a474': '第一题 科研示意图',
 'challenge-1bd90d8a': '第二题 科研数据图表',
 'challenge-83d4f050': '第三题 生物机制图',
 'challenge-9034312d': '第四题 实验装置与技术路线',
 'graphical-abstract-7030fff2': '第五题 图形摘要',
 'challenge-20870c35': '第六题 学术汇报内容组织',
 'ppt-c7b80f0d': '第七题 论文转PPT',
 'ppt-6ad93034': '第八题 学术PPT生成编辑',
 'ppt-710fbc72': '第九题 学术PPT模板适配',
}

all_rows = {}
for cid, name in CH.items():
    page = 1
    rows = []
    while True:
        url = f'https://play.bohrium.com/api/challenges/{cid}/attempts?limit=100&page={page}'
        try:
            d = json.load(urllib.request.urlopen(url, timeout=25))
        except Exception as e:
            print(name, 'page', page, 'ERR', str(e)[:60])
            break
        a = d['attempts']
        if not a:
            break
        rows.extend(a)
        if len(rows) >= d.get('total', 0):
            break
        page += 1
        time.sleep(0.4)
    all_rows[cid] = rows
    print(f'{name}: 抓 {len(rows)} 条 (total {d.get("total")})')

json.dump(all_rows, io.open('_p2_all_attempts.json', 'w', encoding='utf-8'), ensure_ascii=False)
print('已保存')
