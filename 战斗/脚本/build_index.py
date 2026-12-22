# -*- coding: utf-8 -*-
"""生成 战斗/数据/索引.json：全库扁平索引，供搜索与外部工具消费。"""
import os
from common import ROOT, DATA, load, save

PET_DATA = os.path.join(ROOT, '奇波', '角色战斗', '数据')
PET_FACTOR_FILE = os.path.join(PET_DATA, '因子.json')
FILES = [
    ('角色', '角色.json', '角色', DATA),
    ('装备', '装备.json', '装备', DATA),
    ('灵子', '灵子.json', '灵子', DATA),
    ('奇波', '奇波.json', '奇波', PET_DATA),
]


def rel(path):
    return os.path.relpath(path, ROOT).replace('\\', '/')


def main():
    rows = []
    for kind, fname, key, folder in FILES:
        path = os.path.join(folder, fname)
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
                '文件': rel(path),
                '图标': x.get('图标') or x.get('头像'),
            }
            if x.get('职业'):
                rec['职业'] = x['职业']
            if x.get('立绘'):
                rec['立绘'] = x['立绘']
            rows.append(rec)
    g = load(os.path.join(DATA, '全局.json'))
    for sec, kind in (('词条', '装备词条'), ('印记', '印记'),
                      ('元素超限', '元素超限'), ('品级倍率', '品级')):
        for key, v in (g.get(sec) or {}).items():
            nm = v.get('名称') or v.get('官方名') or key
            rows.append({'key': '%s:%s' % (kind, key), '类型': kind, 'id': key,
                         '名称': nm, '文件': '战斗/数据/全局.json'})
    if os.path.exists(PET_FACTOR_FILE):
        for key, v in (load(PET_FACTOR_FILE).get('因子') or {}).items():
            rows.append({'key': '奇波因子:%s' % key, '类型': '奇波因子', 'id': key,
                         '名称': v.get('名称') or key,
                         '文件': rel(PET_FACTOR_FILE)})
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
