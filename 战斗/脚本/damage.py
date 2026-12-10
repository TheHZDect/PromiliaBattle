# -*- coding: utf-8 -*-
"""本地期望伤害计算；输入为当场确认后的动作总倍率，不做逐 hit 动画模拟。

公共伤害公式与乘区实现。
"""
import os

from common import DATA, load


class CalcError(ValueError):
    pass


def clamp(value, low=0.0, high=1.0):
    return min(high, max(low, value))


def level_pressure(attacker_level, target_level, enabled=True):
    delta = max(0, target_level - attacker_level)
    if not enabled or delta == 0 or delta > 110:
        return 1.0
    return 0.96 ** delta


def restraint_multiplier(element, target_elements, attacker_bonus=0, target_bonus=0):
    if not element or element == '无' or not target_elements:
        return 1.0
    table = load(os.path.join(DATA, '全局.json'))['克制']['表']
    attack = table.get(element, {})
    advantage = sum(1 for target in target_elements if target in attack.get('克', []))
    disadvantage = sum(1 for target in target_elements if target in attack.get('被克', []))
    coefficient = 0.25 * (advantage - disadvantage)
    if coefficient > 0:
        return 1 + coefficient + attacker_bonus + target_bonus
    return 1 + coefficient if coefficient < 0 else 1.0


def _tags(action, channel):
    tags = action.get('标签')
    if tags is None:
        return {'超限'} if channel == '超限' else set()
    return {tags} if isinstance(tags, str) else set(tags)


ACTION_STATS = {
    '普攻': '普通攻击伤害增幅', '普通攻击': '普通攻击伤害增幅',
    '重击': '重击伤害增幅', '星鸣技': '星鸣技伤害增幅',
    '星决技': '星决技伤害增幅', '跃击': '下落攻击伤害增幅',
}


def _panel_action_bonus(panel, tags):
    return sum(panel.get(ACTION_STATS[tag], 0) for tag in tags if tag in ACTION_STATS)


def expected_damage(action, panel, target=None, buffs=None, attacker_level=100):
    target = target or {}
    buffs = buffs or {}
    channel = {'直伤': '常规', '真伤': '真实'}.get(action.get('通道', '常规'), action.get('通道', '常规'))
    if channel not in ('常规', '超限', '真实'):
        raise CalcError('未知伤害通道：' + channel)
    count = float(action.get('次数', 1))
    if count < 0:
        raise CalcError('动作次数不能为负')
    if channel == '超限':
        marks = action.get('印记数')
        if not isinstance(marks, int) or not 0 <= marks <= 5:
            raise CalcError('超限动作的印记数必须是 0~5 的整数')
        base = max(1.0, marks * 0.4 * panel['攻击'])
    else:
        stat = action.get('主导属性', '攻击')
        multiplier = action.get('倍率')
        if multiplier is None:
            raise CalcError('常规/真实伤害必须提供倍率')
        if stat not in panel:
            raise CalcError('面板缺少主导属性：' + stat)
        base = max(1.0, panel[stat] * multiplier)
    zones = {'基础': base}
    result = base * buffs.get('大世界修正', 1.0)
    zones['大世界修正'] = buffs.get('大世界修正', 1.0)
    element = action.get('元素') or '无'
    if channel != '真实':
        attack_base = 500 + 5 * attacker_level
        effective_defense = max(0.0, (target.get('防御', 0)
                                - buffs.get('防御固定穿透', 0) - panel.get('物理防御固定穿透', 0))
                                * (1 - buffs.get('防御百分比穿透', 0)
                                   - panel.get('防御百分比穿透', 0)))
        defense = attack_base / (attack_base + effective_defense)
        weight = action.get('属性增伤权重', 1.0)
        elemental_bonus = (panel.get(element + '属性伤害增幅', 0)
                           + buffs.get('属性增伤', {}).get(element, 0))
        elemental = max(0.0, 1 + weight * (elemental_bonus
                                           - target.get('属性抗性', {}).get(element, 0)))
        tags = _tags(action, channel)
        action_bonus = (sum(value for key, value in buffs.get('动作增伤', {}).items()
                            if key in tags) + _panel_action_bonus(panel, tags))
        general = max(0.0, 1 + panel.get('伤害增幅', 0) + buffs.get('通用增伤', 0)
                      + action_bonus - target.get('通用减伤', 0))
        pressure = level_pressure(attacker_level, target.get('等级', attacker_level),
                                  target.get('等级压制', False))
        restraint = buffs.get('克制倍率')
        if restraint is None:
            restraint = restraint_multiplier(element, target.get('元素') or [],
                                             panel.get('克制伤害倍率', 0),
                                             target.get('被克制伤害倍率', 0))
        if channel == '常规':
            critical_rate = clamp(panel.get('暴击率', 0) - target.get('抗暴率', 0))
            critical_damage = max(1.0, panel.get('暴击伤害', 1.5) - target.get('暴伤减免', 0))
            critical = 1 + critical_rate * (critical_damage - 1)
            mastery = 1 + panel.get('超限强度', 0) / 4000.0
        else:
            critical = 1 + clamp(panel.get('超限会心率', 0))
            mastery = max(1.0, 1 + panel.get('超限强度', 0) / 100.0)
        for name, value in (('防御', defense), ('属性增伤', elemental), ('通用增伤', general),
                            ('精通', mastery), ('暴击期望', critical),
                            ('等级压制', pressure), ('属性克制', restraint)):
            result *= value
            zones[name] = value
    else:
        mastery = 1 + panel.get('超限强度', 0) / 4000.0
        result *= mastery
        zones['精通'] = mastery
    if channel != '超限':
        part = buffs.get('部位倍率', 1.0)
        result *= part
        zones['部位'] = part
    result = max(1.0, result)
    special = 1.0 if action.get('特殊独立豁免') else buffs.get('特殊独立', 1.0)
    result *= special
    zones['特殊独立'] = special
    if target.get('破韧', False):
        base_break = 1 + target.get('基础破韧易伤', 0.5)
        break_bonus = base_break if channel == '超限' else base_break * (1 + target.get('非超限破韧易伤', 0))
    else:
        break_bonus = 1.0
    result *= break_bonus
    zones['破韧易伤'] = break_bonus
    return {'名称': action.get('名称'), '通道': channel, '元素': element,
            '次数': count, '单次期望': result, '总期望': result * count, '乘区': zones}


def rotation(actions, panel, target=None, buffs=None, attacker_level=100):
    rows = [expected_damage(action, action.get('面板', panel),
                            action.get('目标', target), action.get('增益', buffs), attacker_level)
            for action in actions]
    total = sum(x['总期望'] for x in rows)
    by_channel = {}
    by_element = {}
    for row in rows:
        by_channel[row['通道']] = by_channel.get(row['通道'], 0) + row['总期望']
        by_element[row['元素']] = by_element.get(row['元素'], 0) + row['总期望']
    shares = lambda values: {k: (v / total if total else 0) for k, v in values.items()}
    return {'总期望': total, '动作': rows,
            '通道伤害': by_channel, '元素伤害': by_element,
            '通道占比': shares(by_channel), '元素占比': shares(by_element)}


def compare(baseline, candidate):
    before = baseline['总期望'] if isinstance(baseline, dict) else baseline
    after = candidate['总期望'] if isinstance(candidate, dict) else candidate
    if before == 0:
        raise CalcError('基线总量为 0，不能计算提升率')
    return {'基线': before, '候选': after, '差值': after - before, '提升率': after / before - 1}
