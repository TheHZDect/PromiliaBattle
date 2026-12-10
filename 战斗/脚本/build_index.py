# -*- coding: utf-8 -*-
"""生成 战斗/数据/索引.json：全库扁平索引，供搜索与外部工具消费。"""
import os
from common import DATA, load, save

FILES = [
    ('角色', '角色.json', '角色'),
    ('装备', '装备.json', '装备'),
    ('灵子', '灵子.json', '灵子'),
    ('奇波', '奇波.json', '奇波'),
]


def main():
    rows = []
    for kind, fname, key in FILES:
        path = os.path.join(DATA, fname)
        if not os.path.exists(path):
            continue
        d = load(path)
        items = d[key]
        if isinstance(items, dict):
            items = list(items.values())
        for x in items:
            rec = {
                'key': '%s:%s' % (kind, x['id']),
                '类型': kind,
                'id': x['id'],
                '名称': x.get('名称'),
                '文件': '战斗/数据/' + fname,
                '图标': x.get('图标') or x.get('头像'),
            }
            if x.get('职业'):
                rec['职业'] = x['职业']
            if x.get('立绘'):
                rec['立绘'] = x['立绘']
            rows.append(rec)
    g = load(os.path.join(DATA, '全局.json'))
    for sec, kind in (('词条', '装备词条'), ('因子', '奇波因子'), ('印记', '印记'),
                      ('元素超限', '元素超限'), ('品级倍率', '品级')):
        for key, v in (g.get(sec) or {}).items():
            nm = v.get('名称') or v.get('官方名') or key
            rows.append({'key': '%s:%s' % (kind, key), '类型': kind, 'id': key,
                         '名称': nm, '文件': '战斗/数据/全局.json'})
    rows.sort(key=lambda x: (x['类型'], str(x['id'])))
    save(os.path.join(DATA, '索引.json'), {
        '_说明': '全库扁平索引；key = 类型:id，可直接搜名称/id 定位到数据文件与图标。',
        '_生成': '战斗/脚本/build_index.py',
        '_条数': len(rows),
        '条目': rows,
    })
    print('index', len(rows))


if __name__ == '__main__':
    main()
