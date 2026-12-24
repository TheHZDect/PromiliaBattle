# -*- coding: utf-8 -*-
"""wiki/hero/details + wiki/hero/loadout.json -> 战斗/数据/角色.json

来源分工（每个字段只有一个来源）：
- 面板（离散等级档、定弦、好感）来自 loadout.json；details 的 numeric.attributes
  是取整后的整数且缺超限三项，不再使用。
- 技能、临阶、星赐、动作段总破韧倍率与可用的普攻逐段倍率来自 details。
- 技能冷却/能量来自 details 的 cooldownSeconds / energyCost。
- 印记产耗、增益归属等人工判断及外部核验子动作来自 战斗/标注/角色.json。
"""
import glob
import os

from common import (ROOT, WIKI, DATA, OVERLAY, load, save, rel, find_art,
                    skill_icon, parse_multipliers, attr_table, conv_attrs,
                    attribute_tiers, parse_break_info, tier_levels)

ATTR_ID = {'1': '攻击', '3': '防御', '5': '生命', '7': '暴击率', '8': '暴击伤害', '229': '超限强度',
           '230': '破韧值', '231': '超限会心率'}
BASE_IDS = ('1', '3', '5', '7', '8', '229', '230', '231')


def attr_map(d):
    return {a['label']: a['value'] for a in d.get('attributes', [])}


def build_rank(r, table):
    """一阶板子：属性/技能等级为「本板5槽全填满」累计；升阶属性/槽位供部分填槽单独取用。"""
    attrs = {}
    skills = {}
    for src in [conv_attrs(r.get('attributes'), table)] +                [conv_attrs(ru.get('attributes'), table) for ru in r.get('runes', [])]:
        for k, v in src.items():
            attrs[k] = round(attrs.get(k, 0) + v, 6)
    for ru in r.get('runes', []):
        # wiki 的 skill 键是 0 基下标，而本库 技能[].序号 是 1 基；不换算会让消费方
        # 按序号对齐时整体错一位，把加成挂到相邻技能上。
        for idx, n in (ru.get('skill') or {}).items():
            key = str(int(idx) + 1)
            skills[key] = skills.get(key, 0) + int(n)
    slots = []
    for ru in r.get('runes', []):
        ru_skills = {str(int(idx) + 1): int(n) for idx, n in (ru.get('skill') or {}).items()}
        kind = '永耀' if '永耀之星辰' in ru.get('name', '') else ('技能' if ru_skills else '属性')
        slot = {'槽': ru.get('slot'), '类': kind,
                '属性': conv_attrs(ru.get('attributes'), table),
                '材料': {c['name']: c['quantity'] for c in (ru.get('costs') or [])}}
        if ru_skills:
            slot['技能加成'] = ru_skills
        slots.append(slot)
    return {'阶': r['rank'], '开启等级': r.get('levelLimit'),
            '升阶属性': conv_attrs(r.get('attributes'), table),
            '升阶材料': {c['name']: c['quantity'] for c in (r.get('costs') or [])},
            '槽位': slots, '属性': attrs, '技能等级': skills}


def cumulative(rows, keys=('属性',)):
    """逐阶/逐级增量转累计值：消费方要的是「到这个状态一共加了多少」。
    属性与技能等级都要折，否则技能加成会只留最后一阶而静默丢档。"""
    acc = {k: {} for k in keys}
    out = []
    for r in rows:
        for key in keys:
            for k, v in (r.get(key) or {}).items():
                acc[key][k] = round(acc[key].get(k, 0) + v, 6)
        nr = dict(r)
        for key in keys:
            nr[key] = dict(acc[key])
        out.append(nr)
    return out


def build_base(rows, table):
    attrs = {}
    for i in BASE_IDS:
        if i in rows[0]:
            key = table[i]['键']
            attrs[key] = [conv_attrs({i: r[i]}, table)[key] for r in rows]
    return attribute_tiers(attrs, len(rows))


DAMAGE_ELEMENTS = {0: '无', 1: '火', 2: '风', 3: '地', 4: '木',
                   5: '冰', 6: '水', 7: '雷', 8: '光', 9: '暗'}
DAMAGE_BASES = {'ATK': '攻击'}
TEXT_ROUNDING_TOLERANCE = 0.0051


def is_empty_skill(skill):
    texts = [skill.get('body'), skill.get('description')]
    texts.extend(lv.get('description') for lv in skill.get('levels') or [])
    return not any(str(text or '').strip() for text in texts)


def parse_normal_stages(info):
    """把已核验的 normalStage 聚合成普攻逐段倍率，不展开或重复计算原始窗口。"""
    totals = {}
    for group in ((info.get('damageDetails') or {}).get('groups') or []):
        for hit in group.get('hits') or []:
            stage = hit.get('normalStage')
            if stage is None:
                continue
            if not hit.get('confirmed') or group.get('damagePercent') is None:
                raise ValueError('normalStage 必须有已核验倍率与次数')
            basis = group.get('basis')
            element = group.get('damageElementalType')
            if basis not in DAMAGE_BASES or element not in DAMAGE_ELEMENTS:
                raise ValueError('normalStage 含未配置的主导属性或元素：%r / %r' % (basis, element))
            key = (int(stage), basis, element)
            value = float(group['damagePercent']) * hit['count'] / 100.0
            totals[key] = round(totals.get(key, 0) + value, 6)
    stages = {}
    for (stage, basis, element), value in sorted(totals.items()):
        label = '普攻第%d段' % stage
        row = stages.setdefault(stage, {'段': stage, '标签': label, '倍率': []})
        row['倍率'].append({'标签': label, '主导属性': DAMAGE_BASES[basis],
                            '元素': DAMAGE_ELEMENTS[element], '倍率': value})
    return [stages[stage] for stage in sorted(stages)]


def normal_stage_differences(stages, multipliers):
    actual = {}
    expected = {}
    for stage in stages:
        for m in stage['倍率']:
            key = (m['主导属性'], m['元素'])
            actual[key] = round(actual.get(key, 0) + m['倍率'], 6)
    for m in multipliers:
        if m['标签'] == '普攻':
            key = (m['主导属性'], m['元素'])
            expected[key] = round(expected.get(key, 0) + m['倍率'], 6)
    differences = []
    for key in sorted(set(actual) | set(expected)):
        difference = round(expected.get(key, 0) - actual.get(key, 0), 6)
        if abs(difference) > TEXT_ROUNDING_TOLERANCE:
            differences.append({'主导属性': key[0], '元素': key[1], '倍率': difference})
    return differences


def apply_stage_calibration(stages, note, level):
    calibrated = [{k: v for k, v in segment.items() if k != '技能等级'}
                  for segment in (note.get('人工校准') or {}).get('派生段') or []
                  if segment.get('技能等级') == level]
    calibrated_ids = [segment['段'] for segment in calibrated]
    if len(calibrated_ids) != len(set(calibrated_ids)):
        raise ValueError('人工校准的派生段重复：%r' % sorted(calibrated_ids))
    by_stage = {segment['段']: segment for segment in stages}
    for segment in calibrated:
        stage = segment['段']
        current = by_stage.get(stage)
        if current:
            signature = lambda row: sorted((m['主导属性'], m['元素'], m['倍率'])
                                           for m in row['倍率'])
            if signature(current) != signature(segment):
                raise ValueError('原始与人工校准的普攻第%d段倍率不一致' % stage)
            by_stage[stage] = {**current, **segment}
        else:
            by_stage[stage] = segment
    return [by_stage[stage] for stage in sorted(by_stage)]


def build_skill(s, idx, maxlv, note):
    levels = []
    src = s.get('levels') or []
    if src:
        for lv in src:
            desc = lv.get('description') or ''
            multipliers = parse_multipliers(desc)
            row = {'Lv': lv.get('level'), '描述': desc,
                   '倍率': multipliers,
                   '破韧': parse_break_info(lv.get('breakInfo'))}
            stages = apply_stage_calibration(
                parse_normal_stages(lv.get('breakInfo') or {}), note or {}, lv.get('level'))
            if stages:
                differences = normal_stage_differences(stages, multipliers)
                row['派生段'] = stages
                row['派生段完整'] = not differences
                if differences:
                    row['派生段差额'] = differences
                    row['派生段说明'] = ('已核验派生段未覆盖整套普攻或原始次数不完整；'
                                         '差额只表示整套与已抽段之差，不分摊到具体段。')
            levels.append(row)
    else:
        desc = s.get('body') or ''
        levels.append({'Lv': 1, '描述': desc, '倍率': parse_multipliers(desc),
                       '破韧': {'状态': 'unknown', '段': []}})
    first = src[0] if src else {}
    rec = {
        'id': s.get('id'),
        '序号': idx,
        '类别': s.get('kind'),
        '名称': s.get('title') or s.get('name'),
        '图标': skill_icon((s.get('image') or {}).get('url')),
        '等级上限': maxlv,
        '冷却': first.get('cooldownSeconds'),
        '能量': first.get('energyCost'),
        '等级': levels,
    }
    if is_empty_skill(s):
        rec['空占位'] = True
        rec['说明'] = '游戏原始数据中的空占位，非本库漏数；不代表已生效技能。'
    if note:
        rec['标注'] = note
    return rec


def main():
    table = attr_table()
    loadout = load(os.path.join(WIKI, 'hero', 'loadout.json'))
    ov = load(os.path.join(OVERLAY, '角色.json'))['角色']
    heroes = []
    for f in sorted(glob.glob(os.path.join(WIKI, 'hero', 'details', '*.json'))):
        d = load(f)
        am = attr_map(d)
        numeric = d['numeric']
        lh = loadout['heroes'].get(d['id'])
        ovc = ov.get(d['title'], {})
        ov_skills = ovc.get('技能', {})

        maxlv = {x['name']: x.get('maxLevel') for x in numeric.get('skills', [])}
        skills = []
        for i, s in enumerate(d.get('skills', []), 1):
            name = s.get('title') or s.get('name')
            note = ov_skills.get(name)
            skills.append(build_skill(s, i, maxlv.get(s.get('title')), note))

        el = list(dict.fromkeys(x for x in (am.get('主属性'), am.get('副属性')) if x))
        source_name = d['title']
        display_name = '星临者（主角）' if source_name.startswith('星临者（') else source_name
        rec = {
            'id': d['id'],
            '名称': display_name,
            '上游名称': source_name if display_name != source_name else None,
            '稀有度': am.get('稀有度'),
            '元素': el,
            '职业': am.get('职业') or d.get('category'),
            '头像': find_art('hero', d['id'], '_头像.png'),
            '立绘': find_art('hero', d['id'], '.webp'),
            '等级档': build_base(lh['base'], table),
            '临阶': cumulative([build_rank(r, table) for r in numeric.get('ranks', [])],
                            ('属性', '技能等级')),
            '定弦': cumulative([{'阶': g.get('grade'), '名称': g.get('name'),
                                 '机制': g.get('description') or '',
                                 '属性': conv_attrs(g.get('attributes'), table),
                                 '替换技能': g.get('switchSkills') or [],
                                 '效果ID': g.get('effectIds') or []}
                                for g in lh.get('grades') or []]),
            '好感': cumulative([{'Lv': x.get('level'),
                                '属性': conv_attrs(x.get('attributes'), table)}
                               for x in lh.get('favorability') or []]),
            '技能': skills,
            '_来源': {'详情': rel(f), '面板': 'wiki/hero/loadout.json'},
        }

        todo = []
        if any(sk['等级上限'] and sk['等级上限'] > 1 and len(sk['等级']) < sk['等级上限']
               for sk in skills):
            todo.append('部分技能等级条数少于等级上限')
        for name in ov_skills:
            if name not in {sk['名称'] for sk in skills}:
                print('  ! %s 标注技能名对不上 wiki: %s' % (d['title'], name))
        if todo:
            rec['_待补'] = todo
        heroes.append(rec)

    save(os.path.join(DATA, '角色.json'), {
        '_说明': '角色战斗准备层：基础属性只存离散等级档；技能/临阶来自 details，人工判断来自标注层。'
                 '倍率为小数（363% → 3.63），百分比属性同为小数（5% → 0.05）。'
                 '临阶/定弦/好感的「属性」均为累计值；破韧只保留总段倍率与核验状态。'
                 '派生段是整套普攻倍率的逐段拆分，不得与整套倍率重复相加。'
                 '派生段完整=false 时只保留已确认段与整套差额，不反推缺失次数。'
                 '空占位是游戏原始数据本身的状态，不代表已生效技能。',
        '_星赐规则': '临阶=游戏内星赐，每阶为5槽板子。开启等级是升该阶所需人物最低等级（非上限；人物等级可更高）；'
                     '升阶前置为人物等级达标且上一阶5槽全填满。临阶 属性/技能等级 为 1..N 阶全槽填满累计（满12全槽=有效Lv11）；'
                     '只升阶不填槽只拿 升阶属性。部分填槽按 升阶属性+已填槽位 累加或用 skill_bonuses/skill_overrides。'
                     '永耀之星辰·煌在10/11/12板为1/2/3个纯属性槽（无技能加成）；拿满各板技能最低永耀消耗为停10板0颗/停11板1颗/开12板填技能槽3颗。'
                     '完整规则见 全局.json 的 星赐。',
        '_档位': {'等级': tier_levels(100)},
        '_生成': '战斗/脚本/build_hero.py',
        '_来源': ['wiki/hero/details', 'wiki/hero/loadout.json', '战斗/标注/角色.json', '战斗/标注/公共机制.json'],
        '_条数': len(heroes),
        '角色': heroes,
    })
    print('heroes', len(heroes), 'skills', sum(len(h['技能']) for h in heroes))


if __name__ == '__main__':
    main()
