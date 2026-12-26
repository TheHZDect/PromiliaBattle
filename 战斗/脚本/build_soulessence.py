# -*- coding: utf-8 -*-
"""wiki/soulessence/details -> 战斗/数据/灵子.json

逐枚保留：离散等级档基础属性、突破等级上限、星阶被动（描述/属性/条件）、图标。
details 的 skills[].levels 与 numeric.starSkills 是同一份被动的两种表示，
只保留信息更全的 starSkills。材料消耗不属于战斗计算，丢弃。
"""
import glob
import os

from common import (ROOT, WIKI, DATA, OVERLAY, load, save, rel, find_art,
                    attr_table, conv_attrs, parse_effect, attribute_tiers, tier_levels)


def main():
    table = attr_table()
    ownership_rows = load(os.path.join(OVERLAY, '灵子归属.json'))['条目']
    ownership = {x['灵子']: x for x in ownership_rows}
    items = []
    for f in sorted(glob.glob(os.path.join(WIKI, 'soulessence', 'details', '*.json'))):
        d = load(f)
        n = d['numeric']
        tags = d.get('tags') or []
        rarity = next((t for t in tags if t.endswith('星')), None)
        base = {a['name']: [round(v / 10000.0, 6) if a.get('isRatio') else v
                            for v in a['values']]
                for a in n.get('attributes', [])}
        rec = {
            'id': d['id'],
            '名称': d['title'],
            '稀有度': rarity,
            '职业': n.get('professionName') or d.get('category'),
            '图标': find_art('soulessence', d['id'], '.webp'),
            '等级档': attribute_tiers(base, n.get('maxLevel') or 100),
            '等级上限': n.get('maxLevel'),
            '突破': [{'阶': r['rank'], '等级上限': r.get('levelLimit')}
                     for r in n.get('ranks', [])],
            '星阶': [{'星': x.get('grade'), '等级': x.get('level'),
                      '名称': x.get('name'), '描述': x.get('description'),
                      '效果': parse_effect(x.get('description'), x.get('descriptionRuns')),
                      '属性': conv_attrs(x.get('attributes'), table),
                      '条件': x.get('conditional')}
                     for x in n.get('starSkills', [])],
            '_来源': rel(f),
        }
        meta = ownership.get(d['title'])
        if meta:
            rec['获取分类'] = meta['分类']
            if meta.get('角色'):
                rec['设计对应角色'] = meta['角色']
            if meta.get('备注'):
                rec['备注'] = meta['备注']
        items.append(rec)

    save(os.path.join(DATA, '灵子.json'), {
        '_说明': '灵子逐枚准备数据：离散等级档基础属性、突破上限、星阶被动逐级描述与条件；'
                 '获取分类与设计对应角色来自用户确认，其他同职业角色也可使用。',
        '_档位': {'等级': tier_levels(100)},
        '_生成': '战斗/脚本/build_soulessence.py',
        '_来源': 'wiki/soulessence/details',
        '_条数': len(items),
        '灵子': items,
    })
    print('soulessence', len(items))


if __name__ == '__main__':
    main()
