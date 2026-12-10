# -*- coding: utf-8 -*-
"""架势/韧性条削减公式。主C只有显式提供破韧动作时才使用本模块。

削韧公式实现。总段倍率可用于决策估算；
若需逐 hit 取整后的精确值，必须提供逐次倍率与次数，不能把总段倍率冒充单段。
"""
from damage import CalcError, level_pressure


def _bounded(value, action):
    low = action.get('单次下限', 0)
    high = action.get('单次上限', 0)
    if low > 0:
        value = max(low, value)
    if high > 0:
        value = min(high, value)
    return value


def _skipped(target, buffs):
    if target.get('破韧', False):
        return '目标已处于架势破坏状态'
    if buffs.get('大世界修正', 1.0) < 1.0:
        return '大世界事件冲突期间跳过常规削韧'
    return None


def regular(action, panel, target=None, buffs=None, attacker_level=100):
    target = target or {}
    buffs = buffs or {}
    skipped = _skipped(target, buffs)
    if skipped:
        return {'名称': action.get('名称'), '通道': '常规', '总期望': 0,
                '结算总量': 0, '跳过原因': skipped}
    multiplier = action.get('削韧倍率')
    if multiplier is None:
        raise CalcError('常规削韧动作缺少已核验削韧倍率：' + str(action.get('名称')))
    if '破韧值' not in panel:
        raise CalcError('面板缺少破韧值')
    base = multiplier * panel['破韧值']
    tags = action.get('标签') or []
    action_bonus = sum(value for key, value in buffs.get('动作削韧增益', {}).items()
                       if key in tags)
    skill = (1 + panel.get('架势条破坏效率', 0) + buffs.get('技能削韧增益', 0)
             + action_bonus)
    target_general = 1 + target.get('架势效率加成', 0)
    target_element = 1 + target.get('属性架势效率加成', {}).get(action.get('元素') or '无', 0)
    pressure = level_pressure(attacker_level, target.get('等级', attacker_level),
                              target.get('等级压制', False))
    raw = base * skill * target_general * target_element * pressure
    bounded = _bounded(raw, action)
    settled = round(bounded)
    count = action.get('次数', 1)
    return {'名称': action.get('名称'), '通道': '常规', '次数': count,
            '单次期望': bounded, '单次结算': settled,
            '总期望': bounded * count, '结算总量': settled * count,
            '乘区': {'基础': base, '技能分类': skill, '受击通用': target_general,
                      '受击元素': target_element, '等级压制': pressure}}


def counter(action, target=None, buffs=None):
    target = target or {}
    buffs = buffs or {}
    skipped = _skipped(target, buffs)
    if skipped:
        return {'名称': action.get('名称'), '通道': '反制', '总期望': 0,
                '结算总量': 0, '跳过原因': skipped}
    maximum = target.get('最大架势')
    ratio = action.get('职业比例', action.get('比例'))
    if maximum is None or ratio is None:
        raise CalcError('反制削韧需要目标最大架势和职业比例')
    base = max(maximum * ratio, 1.0)
    general = 1 + target.get('架势效率加成', 0)
    neutral = 1 + target.get('无属性架势效率加成', 0)
    raw = base * action.get('反制倍率', 1.0) * general * neutral
    bounded = _bounded(raw, action)
    settled = round(bounded)
    count = action.get('次数', 1)
    return {'名称': action.get('名称'), '通道': '反制', '次数': count,
            '单次期望': bounded, '单次结算': settled,
            '总期望': bounded * count, '结算总量': settled * count,
            '乘区': {'基础': base, '受击通用': general, '无属性吸收': neutral,
                      '等级压制': 1.0}}


def rotation(actions, panel, target=None, buffs=None, attacker_level=100, allow_partial=False):
    rows = []
    unknown = []
    for action in actions or []:
        channel = action.get('通道', '常规')
        if channel == '常规' and action.get('削韧倍率') is None:
            if not allow_partial:
                raise CalcError('破韧动作含未核验倍率：' + str(action.get('名称')))
            unknown.append({'名称': action.get('名称'), '状态': action.get('状态', 'pending')})
            continue
        if channel == '反制':
            rows.append(counter(action, action.get('目标', target), action.get('增益', buffs)))
        elif channel == '常规':
            rows.append(regular(action, action.get('面板', panel), action.get('目标', target),
                                action.get('增益', buffs), attacker_level))
        else:
            raise CalcError('未知削韧通道：' + channel)
    return {'总期望': sum(x['总期望'] for x in rows),
            '结算总量': sum(x['结算总量'] for x in rows),
            '完整': not unknown, '未知动作': unknown, '动作': rows}
