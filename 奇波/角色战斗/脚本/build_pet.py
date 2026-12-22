# -*- coding: utf-8 -*-
"""wiki/pet/details -> 奇波/角色战斗/数据/奇波.json

因子定义与数值不在此文件，见 奇波/角色战斗/数据/因子.json（由 build_factors.py 生成）。

只取战斗相关：petSkills.battle（特技/技能/合击，1~5 级）、离散等级档成长、特性、战斗因子。
对决技能、生态、牧场、掉落、家园工种不收录。因子去重后单独成表，奇波只引用 id。
"""
import glob
import os
from common import (ROOT, WIKI, DATA, OVERLAY, load, save, rel, find_art,
                    parse_multipliers, parse_effect, attribute_tiers, tier_levels)

ATTR_ID = {'1': '攻击', '3': '防御', '5': '生命', '7': '暴击率', '8': '暴击伤害',
           '23': '治疗加成', '24': '受到治疗加成', '229': '超限强度', '230': '破韧值'}


def attr(d, label):
    for a in d.get('attributes', []):
        if a.get('label') == label:
            return a.get('value')
    return None


def pulse_tiers(stages):
    rows = []
    for group in stages:
        for node in group.get('nodes') or []:
            attrs = {}
            for b in node.get('cumulativeBonuses') or []:
                nm = ATTR_ID.get(str(b.get('id')), b.get('name'))
                if not nm:
                    continue
                key = nm + ('%' if b.get('isRatio') and '%' not in nm else '')
                value = float(b.get('value', 0)) / 100.0 if b.get('isRatio') else b.get('value', 0)
                attrs[key] = round(attrs.get(key, 0) + value, 6)
            rows.append({'档': len(rows) + 1, '组': group.get('group'), '节点': node.get('node'),
                         '属性': attrs, '技能等级': node.get('cumulativeSkillLevels') or 0})
    return rows


def main():
    assist = load(os.path.join(OVERLAY, '辅助因子.json'))
    assist_factors = assist['因子']
    no_flash = set(assist['无闪光奇波'])
    rows = []
    for f in sorted(glob.glob(os.path.join(WIKI, 'pet', 'details', '*.json'))):
        d = load(f)
        num = d.get('numeric') or {}
        names = {a['id']: a['name'] for a in num.get('attributes', [])}
        ratio = {a['id']: bool(a.get('isRatio')) for a in num.get('attributes', [])}
        precise = (d.get('petAttributeModel') or {}).get('preciseBaseAttributes') or []
        growth = {}
        for a in precise:
            key = ATTR_ID.get(a['id'], names.get(a['id'], a['id']))
            div = 10000.0 if ratio.get(a['id']) else 1.0
            growth[key] = [round(v / div, 6) for v in a.get('values', [])]
        if not growth:
            growth = {a['name']: [round(v / 10000.0, 6) if a.get('isRatio') else v
                                  for v in a['values']]
                      for a in num.get('attributes', [])}

        skills = []
        for s in (d.get('petSkills') or {}).get('battle') or []:
            levels = []
            variants = s.get('variants') or []
            src = (variants[0].get('levels') if variants else []) or []
            for lv in src:
                desc = lv.get('description') or ''
                levels.append({
                    'Lv': lv.get('level'),
                    '强度值': lv.get('power'),
                    '描述': desc,
                    '倍率': parse_multipliers(desc),
                })
            skills.append({
                '槽位': s.get('slot'),
                '类别': s.get('category'),
                '名称': s.get('title'),
                '冷却秒': s.get('cooldownSeconds'),
                '等级': levels,
            })

        fac = d.get('petFactors') or {}
        ref = {'先天': [], '推荐': []}
        for key, out in (('innate', '先天'), ('recommended', '推荐')):
            for x in fac.get(key, []):
                ref[out].append(x['id'])

        assist_candidates = []
        for x in fac.get('innate', []):
            config = assist_factors.get(x['id'])
            if config:
                assist_candidates.append({'id': x['id'], '分类': config['分类'], '获取': config['获取']})
        if d['id'] not in no_flash:
            for fid in assist['彩虹候选']:
                config = assist_factors[fid]
                assist_candidates.append({'id': fid, '分类': config['分类'], '获取': config['获取']})

        traits = []
        seen = set()
        for t in d.get('petTraits') or []:
            if t.get('id') in seen:
                continue
            seen.add(t.get('id'))
            traits.append({'名称': t.get('title'), '描述': t.get('body'),
                         '效果': parse_effect(t.get('body'))})

        # 源脉按节点保存累计档；消耗材料与解锁条件不属于战斗计算。
        stages = (((d.get('petProgress') or {}).get('pulse') or {}).get('stages') or [])
        vein = pulse_tiers(stages)

        rows.append({
            'id': d['id'],
            '名称': d.get('title'),
            '元素': d.get('category'),
            '战斗定位': [t.get('name') for t in ((d.get('petSkills') or {}).get('tags') or [])],
            '图标': find_art('pet', d['id'], '.webp'),
            '等级档': attribute_tiers(growth, 100),
            '技能': skills,
            '特性': traits,
            '脉动档': vein,
            '因子': ref,
            '辅助因子': {'默认计入': assist['默认计入'], '候选': assist_candidates},
            '_来源': rel(f),
        })

    save(os.path.join(DATA, '奇波.json'), {
        '_说明': '奇波战斗准备层：只保留 battle 技能（不含对决技能）与离散等级档成长、'
                 '逐节点脉动累计档、特性、因子引用。辅助因子仅为候选提示，默认不计入。'
                 '图鉴编号/进化链/阶段/种族/体型属扫图与评级侧，不在此库。',
        '_档位': {'等级': tier_levels(100)},
        '_生成': '奇波/角色战斗/脚本/build_pet.py',
        '_来源': ['wiki/pet/details', '奇波/角色战斗/标注/辅助因子.json（因子定义与数值见 奇波/角色战斗/数据/因子.json）'],
        '_条数': len(rows),
        '奇波': rows,
    })
    print('pets', len(rows))


if __name__ == '__main__':
    main()
