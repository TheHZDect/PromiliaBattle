# -*- coding: utf-8 -*-
"""wiki/equipment/details + wiki/hero/loadout.json -> 战斗/数据/装备.json

来源分工（每个字段只有一个来源）：
- 部位、稀有度、强化/星级上限、主属性的离散强化档：details。
- 主属性是否百分比：details 逐件的 ratio 与它自己的 battleInfo 矛盾，一律以属性表为准。
- 套装效果的数值与条件：loadout（details 只有文本）。
- 词条按星级保存累计等级；阶梯数值只存一份在 数据/全局.json 的 词条。
- 品级倍率：只在 数据/全局.json 存一份；本文件的主属性已按传奇（2.0）折算。
"""
import glob
import os
import re

from common import (ROOT, WIKI, DATA, load, save, rel, find_art,
                    attr_table, conv_attrs, tier_levels)



# 套装效果的乘区归类：规则写在这里可复核，数值仍来自 loadout，不手抄。
ZONE = [
    (re.compile(r'超限伤害提高'), '通用增伤', ['超限']),
    (re.compile(r'超限强度提高'), '超限强度区+常规精通区', ['超限', '全部']),
    (re.compile(r'防御百分比穿透'), '防御区', ['全部']),
    (re.compile(r'受治疗角色'), '通用增伤', ['全部']),
    (re.compile(r'造成的伤害提高'), '通用增伤', ['全部']),
    (re.compile(r'受.(?:火水冰风木地雷光暗)属性伤害提高'), '属性易伤', ['全部']),
    (re.compile(r'(生命|防御)力?提高'), '面板'),
    (re.compile(r'冷却(时间)?(减免|缩减)'), '循环资源', ['全部']),
    (re.compile(r'技能.*伤害提高'), '通用增伤', ['全部']),
    (re.compile(r'(全属性伤害|所有属性伤害)提高'), '属性增伤', ['全部']),
    (re.compile(r'([火水冰风木地雷光暗])属性伤害(增幅|伤害?)提高'), '属性增伤', ['全部']),
    (re.compile(r'攻击力提高'), '攻击', ['全部']),
    (re.compile(r'防御(百分比)?穿透'), '防御区', ['全部']),
    (re.compile(r'暴击率提高'), '暴击区', ['全部']),
    (re.compile(r'暴击伤害提高'), '暴击区', ['全部']),
    (re.compile(r'超限会心率提高'), '超限会心区', ['超限']),
    (re.compile(r'(架势|破韧)') , '削韧', ['全部']),
    (re.compile(r'(能量回复|蓄能)') , '循环资源', ['全部']),
    (re.compile(r'治疗加成'), '生存', ['全部']),
]
TARGET = [(re.compile(r'全队'), '全队'), (re.compile(r'受治疗角色'), '受治疗者'),
          (re.compile(r'自身'), '自身'), (re.compile(r'(目标|敌方)'), '敌方')]


def classify(text):
    """一条效果常同时写两个乘区（星月齐音 4 件：超限强度提高16% + 防御穿透提高8%），
    命中即返回会丢档，故收集全部命中。超限强度本身也是双轨（/100 与 /4000）。"""
    zones, chans = [], []
    for rule in ZONE:
        pat, zone = rule[0], rule[1]
        ch = rule[2] if len(rule) > 2 else []
        if pat.search(text or ''):
            if zone not in zones:
                zones.append(zone)
            for c in ch:
                if c not in chans:
                    chans.append(c)
    obj = next((n for tp, n in TARGET if tp.search(text or '')), None)
    return (zones or ['未归类']), (chans or []), obj


def load_structured():
    d = load(os.path.join(WIKI, 'hero', 'loadout.json'))
    affix = {eid: {r['level']: r for r in rows} for eid, rows in d['entries'].items()}
    sets = {}
    for e in d['equipment']:
        s = e.get('set')
        if s:
            sets[e['id']] = {x['pieces']: x for x in s.get('effects') or []}
    return affix, sets


def fold_affixes(entry_list, names):
    """截至当前星级，同名词条只保留累计最高等级；阶梯数值交给 全局.json:词条。"""
    best = {}
    for e in entry_list:
        nm = e.get('name')
        if not nm:
            continue
        best[nm] = max(best.get(nm, 0), int(e.get('level') or 0))
    out = []
    for nm, lv in sorted(best.items(), key=lambda x: -x[1]):
        if nm not in names:
            raise SystemExit('词条 %s 不在 全局.json:词条 的 23 条里' % nm)
        out.append({'名称': nm, '满星等级': lv})
    return out


def affix_tiers(entries, max_star, names):
    """每个星级档只保留截至该星的累计词条，不复制 progression 原文。"""
    return [{'星': star,
             '词条': fold_affixes([e for e in entries if int(e.get('star') or 0) <= star], names)}
            for star in range(max_star + 1)]


def main():
    global GRADE
    table = attr_table()
    affix, sets = load_structured()
    g = load(os.path.join(DATA, '全局.json'))
    names = g['词条']
    GRADE = float(g['品级倍率']['5']['倍率'])
    items = []
    for f in sorted(glob.glob(os.path.join(WIKI, 'equipment', 'details', '*.json'))):
        d = load(f)
        n = d['numeric']
        rarity = next((t for t in (d.get('tags') or []) if t.endswith('星')), None)

        main_stats = []
        for m in n.get('main', []):
            bid = m.get('battleInfo')
            ratio = bool(table.get(bid, {}).get('百分比'))
            main_stats.append({
                '名称': m.get('name'),
                '百分比': ratio,
                '等级档': [{'Lv': x['level'],
                            '值': round(float(x['value']) / 10000.0 * GRADE, 6)
                                   if ratio else round(float(x['value']) * GRADE, 6)}
                           for x in m.get('levels', [])
                           if x['level'] in tier_levels(n.get('maxLevel') or 0, equipment=True)],
            })

        s = n.get('set')
        suit = None
        if s:
            eff = sets.get(d['id'], {})
            suit = {
                '名称': s.get('name'),
                '效果': [{
                    '件数': x.get('pieces'),
                    '原文': x.get('description'),
                    '乘区': classify(x.get('description') or '')[0],
                    '作用通道': classify(x.get('description') or '')[1],
                    '作用对象': classify(x.get('description') or '')[2],
                    '属性': conv_attrs(eff[x['pieces']].get('attributes'), table)
                            if x.get('pieces') in eff else None,
                    '条件': eff[x['pieces']].get('conditional')
                            if x.get('pieces') in eff else None,
                } for x in s.get('effects', [])],
            }

        items.append({
            'id': d['id'],
            '名称': d['title'],
            '部位': d.get('category'),
            '稀有度': rarity,
            '套装': suit,
            '图标': find_art('equipment', d['id'], '.webp'),
            '等级上限': n.get('maxLevel'),
            '星级上限': n.get('maxStar'),
            '主属性': main_stats,
            '词条档': affix_tiers(n.get('entries', []), n.get('maxStar') or 0, names),
            '_来源': rel(f),
        })

    save(os.path.join(DATA, '装备.json'), {
        '_说明': '装备逐件准备数据。主属性只存离散强化档，已按传奇品级（倍率 2.0）折算；'
                 '词条按星级存累计档，阶梯数值见 数据/全局.json 的 词条。',
        '_生成': '战斗/脚本/build_equipment.py',
        '_来源': ['wiki/equipment/details', 'wiki/hero/loadout.json', '战斗/数据/全局.json'],
        '_条数': len(items),
        '装备': items,
    })
    bad = [x['名称'] for x in items if x['套装']
           for e in x['套装']['效果'] if e['乘区'] == '未归类']
    print('equipment', len(items), 'with set', sum(1 for x in items if x['套装']),
          '| 套装效果未归类件数', len(bad))
    if bad:
        print('  未归类样例:', bad[:6])


if __name__ == '__main__':
    main()
