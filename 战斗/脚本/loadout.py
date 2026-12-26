# -*- coding: utf-8 -*-
"""从离散分档数据库解析一个明确状态；未配置的档位一律报错。"""
import math
import os

from common import DATA, OVERLAY, ROOT, PROFESSIONS, load

PET_DATA = os.path.join(ROOT, '奇波', '角色战斗', '数据')
PET_OVERLAY = os.path.join(ROOT, '奇波', '角色战斗', '标注')
SOURCES = {
    '角色': ('角色.json', '角色'),
    '装备': ('装备.json', '装备'),
    '灵子': ('灵子.json', '灵子'),
    '奇波': ('奇波.json', '奇波'),
}
SOURCE_DIRS = {'角色': DATA, '装备': DATA, '灵子': DATA, '奇波': PET_DATA}
BASE_ATTRIBUTES = {'攻击', '防御', '生命', '超限强度'}
PERCENT_ALIASES = {'攻击加成': '攻击%', '防御加成': '防御%', '生命加成': '生命%'}
STAT_ALIASES = {'治疗加成%': '治疗加成', '能量回复增幅%': '能量回复增幅',
                '技能冷却减免%': '技能冷却减免'}
PANEL_PERCENT_KEYS = {'攻击%', '防御%', '生命%', '超限强度%', '破韧值%'}


class DataError(ValueError):
    pass


def rows(kind):
    filename, key = SOURCES[kind]
    return load(os.path.join(SOURCE_DIRS[kind], filename))[key]


def find(kind, ref):
    ref = str(ref)
    hits = [x for x in rows(kind)
            if ref in (str(x['id']), x.get('名称'), x.get('上游名称'))]
    if len(hits) != 1:
        raise DataError('%s %r 匹配 %d 条，请使用准确名称或 id' % (kind, ref, len(hits)))
    return hits[0]


def pick(items, key, value, label):
    for item in items:
        if item.get(key) == value:
            return item
    available = [x.get(key) for x in items]
    raise DataError('%s %r 未配置；可用档位：%s' % (label, value, available))


def mapped(mapping, skill):
    if not mapping:
        return 0
    return int(mapping.get(skill['名称'], mapping.get(str(skill['序号']), 0)))


def add_attrs(target, source):
    for key, value in (source or {}).items():
        target[key] = round(target.get(key, 0) + value, 6)
    return target


def naked_panel(growth, rank_attrs, grade_attrs, favor_attrs):
    first = dict(growth)
    percent = {}
    flat = {}
    for attrs in (rank_attrs, grade_attrs):
        for key, value in (attrs or {}).items():
            if key in PANEL_PERCENT_KEYS:
                add_attrs(percent, {key: value})
            elif key in BASE_ATTRIBUTES:
                add_attrs(first, {key: value})
            else:
                add_attrs(flat, {key: value})
    for key, value in (favor_attrs or {}).items():
        add_attrs(percent if key in PANEL_PERCENT_KEYS else flat, {key: value})
    if '生命' in first:
        first['生命'] = math.floor(first['生命'])
    keys = set(first) | set(flat) | {k[:-1] for k in percent}
    panel = {key: round(first.get(key, 0) * (1 + percent.get(key + '%', 0))
                        + flat.get(key, 0), 6)
             for key in keys}
    return {'第一阶基础': first, '局外百分比': percent,
            '局外固定': flat, '面板': panel}


def hero(ref, level=100, rank=None, grade=0, favorability=0,
         skill_bonuses=None, skill_overrides=None):
    source = find('角色', ref)
    level_row = pick(source['等级档'], 'Lv', level, source['名称'] + ' 等级')
    ranks = source.get('临阶') or []
    # 省略 rank 时取人物等级可开启的最高星赐阶（开启等级 ≤ level）
    rank = (max((x['阶'] for x in ranks if (x.get('开启等级') or 1) <= level), default=0)
            if rank is None else rank)
    rank_row = pick(ranks, '阶', rank, source['名称'] + ' 临阶') if rank else {'属性': {}, '技能等级': {}}
    min_level = (rank_row.get('开启等级') or 1) if rank else 1
    if level < min_level:
        raise DataError('%s 星赐/临阶 %s 阶需人物等级≥%s，不能取 Lv%s' %
                        (source['名称'], rank, min_level, level))
    grade_row = pick(source.get('定弦') or [], '阶', grade, source['名称'] + ' 定弦') if grade else {'属性': {}}
    favor_row = (pick(source.get('好感') or [], 'Lv', favorability, source['名称'] + ' 好感')
                 if favorability else {'属性': {}})
    skills = []
    for skill in source['技能']:
        rank_bonus = int((rank_row.get('技能等级') or {}).get(str(skill['序号']), 0))
        extra = mapped(skill_bonuses, skill)
        override = mapped(skill_overrides, skill)
        has_override = bool(skill_overrides) and (skill['名称'] in skill_overrides
                                                  or str(skill['序号']) in skill_overrides)
        effective = override if has_override else 1 + rank_bonus + extra
        maximum = skill.get('等级上限') or 1
        if not 1 <= effective <= maximum:
            raise DataError('%s/%s 有效技能等级 %s 超出 1~%s' %
                            (source['名称'], skill['名称'], effective, maximum))
        level_row_skill = pick(skill['等级'], 'Lv', effective,
                               source['名称'] + '/' + skill['名称'] + ' 技能等级')
        item = {k: v for k, v in skill.items() if k != '等级'}
        item['有效等级'] = effective
        item['等级来源'] = {'基础': 1, '临阶星赐': rank_bonus, '额外': extra,
                            '显式覆盖': override if has_override else None}
        item['数据'] = level_row_skill
        skills.append(item)
    components = naked_panel(level_row['属性'], rank_row.get('属性'),
                             grade_row.get('属性'), favor_row.get('属性'))
    return {
        'id': source['id'], '名称': source['名称'], '职业': source['职业'],
        '状态': {'等级': level, '临阶': rank, '定弦': grade, '好感': favorability},
        '等级成长': level_row['属性'], '临阶': rank_row, '定弦': grade_row, '好感': favor_row,
        '裸装': components, '技能': skills, '_来源': source['_来源'],
    }


def quality_multiplier(quality):
    table = load(os.path.join(DATA, '全局.json'))['品级倍率']
    if str(quality) not in table:
        raise DataError('装备品级 %r 未配置；可用档位：%s' % (quality, sorted(table)))
    return table[str(quality)]['倍率'] / table['5']['倍率']


def equipment(ref, level=None, star=None, quality=5):
    source = find('装备', ref)
    level = source['等级上限'] if level is None else level
    star = source['星级上限'] if star is None else star
    if not 0 <= star <= source['星级上限']:
        raise DataError('%s 星级 %s 超出 0~%s' % (source['名称'], star, source['星级上限']))
    factor = quality_multiplier(quality)
    main = []
    for stat in source['主属性']:
        selected = pick(stat['等级档'], 'Lv', level, source['名称'] + ' 强化等级')
        main.append({'名称': stat['名称'], '百分比': stat['百分比'],
                     '值': round(selected['值'] * factor, 6)})
    affix_row = pick(source['词条档'], '星', star, source['名称'] + ' 星级')
    global_entries = load(os.path.join(DATA, '全局.json'))['词条']
    affixes = []
    for affix in affix_row['词条']:
        definition = global_entries[affix['名称']]
        selected = definition['级'].get(str(affix['满星等级']))
        if selected is None:
            raise DataError('%s 词条 %s 等级 %s 未配置' %
                            (source['名称'], affix['名称'], affix['满星等级']))
        affixes.append({'名称': affix['名称'], '等级': affix['满星等级'],
                        '属性': selected['属性'], '文本': selected['文本'],
                        '附加': selected['附加']})
    return {'id': source['id'], '名称': source['名称'], '部位': source['部位'],
            '稀有度': source['稀有度'], '状态': {'强化': level, '星级': star, '品级': quality},
            '主属性': main, '词条': affixes, '套装': source['套装'], '_来源': source['_来源']}


def soulessence(ref, level=100, rank=None, star=None):
    source = find('灵子', ref)
    ranks = source.get('突破') or []
    rank = max((x['阶'] for x in ranks), default=0) if rank is None else rank
    rank_row = pick(ranks, '阶', rank, source['名称'] + ' 突破') if rank else None
    if rank_row and level > rank_row['等级上限']:
        raise DataError('%s 突破 %s 的等级上限为 %s，不能取 Lv%s' %
                        (source['名称'], rank, rank_row['等级上限'], level))
    level_row = pick(source['等级档'], 'Lv', level, source['名称'] + ' 等级')
    stars = source.get('星阶') or []
    if star is None:
        star = max(x['星'] for x in stars) if source.get('稀有度') == '4星' else 0
    star_row = pick(stars, '星', star, source['名称'] + ' 星阶')
    result = {'id': source['id'], '名称': source['名称'], '职业': source['职业'],
              '状态': {'等级': level, '突破': rank, '星阶': star},
              '基础属性': level_row['属性'], '被动': star_row, '_来源': source['_来源']}
    for key in ('获取分类', '设计对应角色', '备注'):
        if source.get(key) is not None:
            result[key] = source[key]
    return result


def pet(ref, level=100, pulse=None):
    source = find('奇波', ref)
    level_row = pick(source['等级档'], 'Lv', level, source['名称'] + ' 等级')
    pulses = source.get('脉动档') or []
    pulse = len(pulses) if pulse is None else pulse
    pulse_row = pick(pulses, '档', pulse, source['名称'] + ' 脉动') if pulse else {'属性': {}, '技能等级': 0}
    definitions = load(os.path.join(PET_DATA, '因子.json'))['因子']
    refs = source['因子']['先天'] + source['因子']['推荐']
    auxiliary = source.get('辅助因子') or {'默认计入': False, '候选': []}
    candidates = []
    for candidate in auxiliary['候选']:
        definition = definitions[candidate['id']]
        candidates.append({**candidate, '名称': definition['名称'], '描述': definition['描述']})
    return {'id': source['id'], '名称': source['名称'], '元素': source['元素'],
            '状态': {'等级': level, '脉动': pulse}, '成长': level_row['属性'],
            '脉动': pulse_row, '技能': source['技能'], '特性': source['特性'],
            '因子': source['因子'], '因子定义': {key: definitions[key] for key in refs},
            '辅助因子': {'默认计入': auxiliary['默认计入'], '候选': candidates},
            '_来源': source['_来源']}


def professions():
    groups = {name: [] for name in PROFESSIONS}
    for item in rows('角色'):
        if item['职业'] not in groups:
            raise DataError('未知职业：%s' % item['职业'])
        groups[item['职业']].append({'id': item['id'], '名称': item['名称']})
    return groups


def search(text):
    entries = load(os.path.join(DATA, '索引.json'))['条目']
    return [x for x in entries if text in (x['名称'] or '') or text == str(x['id']) or text in x['key']]


def active_sets(items):
    groups = {}
    for item in items:
        suit = item.get('套装')
        if suit:
            groups.setdefault(suit['名称'], {'件数': 0, '效果': suit['效果']})
            groups[suit['名称']]['件数'] += 1
    return [{'名称': name, '件数': data['件数'],
             '效果': [dict(effect, 已激活=data['件数'] >= effect['件数'])
                      for effect in data['效果']]}
            for name, data in groups.items()]


def combat_panel(panel, base=None, percent=None, flat=None):
    base = base or {}
    percent = percent or {}
    flat = flat or {}
    keys = set(panel) | set(base) | set(percent) | set(flat)
    result = {}
    for key in keys:
        value = ((panel.get(key, 0) + base.get(key, 0))
                 * (1 + percent.get(key, 0)) + flat.get(key, 0))
        if key in BASE_ATTRIBUTES or key in {'破韧值', '暴击率', '暴击伤害', '超限会心率'}:
            value = max(0, value)
        result[key] = math.floor(value) if key == '生命' else round(value, 6)
    return result


def build(hero_state, equipment_items=None, soul_state=None, out_of_combat=None, combat=None):
    """组合一个明确配装；条件套装和灵子被动只列出，不自动假定触发。"""
    equipment_items = equipment_items or []
    out_of_combat = out_of_combat or {}
    naked = hero_state['裸装']
    first = dict(naked['第一阶基础'])
    percent = dict(naked['局外百分比'])
    flat = dict(naked['局外固定'])
    slots = set()
    for item in equipment_items:
        if item['部位'] in slots:
            raise DataError('装备部位重复：' + item['部位'])
        if len(slots) >= 5:
            raise DataError('装备槽不能超过 5 个')
        slots.add(item['部位'])
        for stat in item['主属性']:
            key = STAT_ALIASES.get(stat['名称'], stat['名称'])
            if stat['百分比'] and key in BASE_ATTRIBUTES:
                key += '%'
            target = percent if key in PANEL_PERCENT_KEYS else flat
            add_attrs(target, {key: stat['值']})
        for affix in item['词条']:
            for key, value in (affix.get('属性') or {}).items():
                add_attrs(percent if key in PANEL_PERCENT_KEYS else flat, {key: value})
    if soul_state:
        allowed = soul_state.get('职业') in (None, '全职业通用', hero_state['职业'])
        if not allowed:
            raise DataError('%s 不能携带职业限定灵子 %s' % (hero_state['名称'], soul_state['名称']))
        for key, value in soul_state['基础属性'].items():
            key = PERCENT_ALIASES.get(key, key)
            if key in BASE_ATTRIBUTES:
                add_attrs(first, {key: value})
            elif key == '超限强度固定加成':
                add_attrs(flat, {'超限强度': value})
            else:
                add_attrs(percent if key in PANEL_PERCENT_KEYS else flat, {key: value})
    add_attrs(first, out_of_combat.get('基础'))
    add_attrs(flat, out_of_combat.get('固定'))
    for key, value in (out_of_combat.get('百分比') or {}).items():
        if key in BASE_ATTRIBUTES or key == '破韧值':
            key += '%'
        add_attrs(percent, {key: value})
    attrs = naked_panel(first, percent, {}, flat)
    combat = combat or {}
    battle = combat_panel(attrs['面板'], combat.get('基础'),
                          combat.get('百分比'), combat.get('固定'))
    return {'角色': hero_state, '装备': equipment_items, '灵子': soul_state,
            '属性': attrs, '局外面板': attrs['面板'], '战斗面板': battle,
            '套装': active_sets(equipment_items),
            '待确认效果': {'套装': active_sets(equipment_items),
                            '灵子被动': soul_state.get('被动') if soul_state else None}}


def candidates(kind, slot=None, stat=None, profession=None, element=None, rarity=None, buff=None):
    """返回决策候选的紧凑列表；具体档位仍用对应精确查询取得。"""
    if kind not in SOURCES:
        raise DataError('未知候选类型：' + kind)
    buff_rows = {}
    if buff:
        if kind != '奇波':
            raise DataError('增益分类筛选只支持奇波')
        overlay = load(os.path.join(PET_OVERLAY, '增益类奇波分类表.json'))
        for group in overlay['分组']:
            for sub in group['子类']:
                for entry in sub['条目']:
                    buff_rows.setdefault(entry['奇波'], []).append({
                        '分组': group['分组'], '子类': sub['子类'], '技能': entry['技能'],
                        '覆盖': entry.get('覆盖'), '适用': sub.get('适用')})
    result = []
    for item in rows(kind):
        if slot and item.get('部位') != slot:
            continue
        if rarity and item.get('稀有度') != rarity:
            continue
        if element:
            elements = item.get('元素') or []
            if isinstance(elements, str):
                elements = elements.split('、')
            if element not in elements:
                continue
        if profession:
            if kind == '灵子':
                if item.get('职业') not in (profession, '全职业通用'):
                    continue
            elif item.get('职业') != profession:
                continue
        main = item.get('主属性') or []
        if stat and not any(m.get('名称') == stat for m in main):
            continue
        matched_buffs = []
        if buff:
            matched_buffs = [x for x in buff_rows.get(item['名称'], [])
                             if buff in x['分组'] or buff in x['子类']]
            if not matched_buffs:
                continue
        record = {'id': item['id'], '名称': item['名称']}
        for key in ('职业', '部位', '稀有度', '元素', '战斗定位', '获取分类', '设计对应角色'):
            if item.get(key) is not None:
                record[key] = item[key]
        if main:
            record['主属性'] = [m['名称'] for m in main]
        if item.get('套装'):
            record['套装'] = item['套装']['名称']
        if buff:
            record['增益分类'] = matched_buffs
        result.append(record)
    return result
