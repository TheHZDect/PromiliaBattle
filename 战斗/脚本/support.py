# -*- coding: utf-8 -*-
"""赋予/增幅等辅助效果的统一输入、印记账本与治疗公式。"""
import copy

import loadout
from damage import CalcError

ELEMENTS = set('火水冰风木地雷光暗')
PANEL_LAYERS = {'战斗基础': '基础', '战斗百分比': '百分比', '战斗固定': '固定'}


def _add(mapping, key, value):
    mapping[key] = mapping.get(key, 0) + value


def apply_effects(effects, panel, buffs=None, target=None):
    """应用已确认生效的效果；覆盖率用于明确的平均模型，精确窗口应分动作给效果。"""
    buffs = copy.deepcopy(buffs or {})
    target = copy.deepcopy(target or {})
    combat = {'基础': {}, '百分比': {}, '固定': {}}
    target_defense_percent = 0
    details = []
    for effect in effects or []:
        if not effect.get('生效', True):
            continue
        if '数值' not in effect:
            raise CalcError('辅助效果缺少数值：' + str(effect.get('名称')))
        value = effect['数值'] * effect.get('层数', 1) * effect.get('覆盖率', 1)
        if not 0 <= effect.get('覆盖率', 1) <= 1 or effect.get('层数', 1) < 0:
            raise CalcError('效果覆盖率必须在 0~1，层数不能为负')
        layer = effect.get('层')
        destination = effect.get('目标', '攻击方')
        stat = effect.get('属性')
        if layer in PANEL_LAYERS:
            if destination in ('敌方', '目标') or not stat:
                raise CalcError('面板效果必须作用于攻击方并指定属性')
            _add(combat[PANEL_LAYERS[layer]], stat, value)
        elif destination not in ('敌方', '目标'):
            if layer in ('属性增伤', '动作增伤'):
                if not stat:
                    raise CalcError(layer + '必须指定属性/标签')
                _add(buffs.setdefault(layer, {}), stat, value)
            elif layer in ('通用增伤', '防御固定穿透', '防御百分比穿透', '技能削韧增益'):
                _add(buffs, layer, value)
            else:
                raise CalcError('未知攻击方效果层：' + str(layer))
        else:
            if layer in ('属性抗性', '属性架势效率加成'):
                if not stat:
                    raise CalcError(layer + '必须指定元素')
                _add(target.setdefault(layer, {}), stat, value)
            elif layer in ('通用减伤', '基础破韧易伤', '非超限破韧易伤',
                            '防御固定', '抗暴率', '暴伤减免',
                            '架势效率加成', '无属性架势效率加成'):
                _add(target, layer, value)
            elif layer == '防御百分比':
                target_defense_percent += value
            else:
                raise CalcError('未知敌方效果层：' + str(layer))
        details.append({'名称': effect.get('名称'), '层': layer, '目标': destination,
                        '属性': stat, '有效数值': value, '触发': effect.get('触发'),
                        '持续秒': effect.get('持续秒'), '层数': effect.get('层数', 1),
                        '覆盖率': effect.get('覆盖率', 1), '来源': effect.get('来源')})
    if target_defense_percent:
        target['防御'] = max(0, target.get('防御', 0) * (1 + target_defense_percent))
    if target.get('防御固定'):
        target['防御'] = max(0, target.get('防御', 0) + target.pop('防御固定'))
    final_panel = loadout.combat_panel(panel, combat['基础'], combat['百分比'], combat['固定'])
    return final_panel, buffs, target, details


def imprint_ledger(events, initial=None, cap=5):
    raw = initial or {}
    if set(raw) - ELEMENTS or any(not isinstance(value, int) for value in raw.values()):
        raise CalcError('初始印记必须使用九系元素和整数枚数')
    pool = {element: raw.get(element, 0) for element in ELEMENTS}
    produced = {element: 0 for element in ELEMENTS}
    consumed = {element: 0 for element in ELEMENTS}
    overflow = {element: 0 for element in ELEMENTS}
    if any(value < 0 or value > cap for value in pool.values()):
        raise CalcError('初始印记必须在 0~%s 枚' % cap)
    details = []
    for event in events or []:
        changes = event.get('变化')
        if changes is None:
            changes = {event.get('元素'): event.get('数量', 0)}
        applied = {}
        for element, amount in changes.items():
            if element not in ELEMENTS or not isinstance(amount, int):
                raise CalcError('印记变化必须使用九系元素和整数枚数')
            before = pool[element]
            after = before + amount
            if after < 0:
                raise CalcError('%s 印记不足：%s，动作 %s' %
                                (element, pool[element], event.get('动作')))
            pool[element] = min(cap, after)
            overflow[element] += max(0, after - cap)
            produced[element] += max(0, amount)
            consumed[element] += max(0, -amount)
            applied[element] = {'变化': amount, '之前': before, '之后': pool[element]}
        details.append({'动作': event.get('动作'), '变化': applied})
    return {'最终': pool, '产生': produced, '消耗': consumed, '溢出': overflow, '明细': details}


def expected_healing(action, panel, target=None, buffs=None):
    """max(1, 基础治疗) × (1 + 治疗加成 + 受治疗加成) × 特殊独立。"""
    target = target or {}
    buffs = buffs or {}
    base = action.get('基础治疗')
    if base is None:
        stat = action.get('主导属性', '攻击')
        if stat not in panel or action.get('倍率') is None:
            raise CalcError('治疗动作需要基础治疗，或主导属性与倍率')
        base = panel[stat] * action['倍率']
    base = max(1.0, base)
    bonus = 1 + panel.get('治疗加成', 0) + buffs.get('治疗加成', 0) \
        + target.get('受到治疗加成', 0) + buffs.get('受治疗加成', 0)
    special = 1.0 if action.get('特殊独立豁免') else buffs.get('特殊独立', 1.0)
    value = base * bonus * special
    count = action.get('次数', 1)
    if count < 0:
        raise CalcError('治疗次数不能为负')
    return {'名称': action.get('名称'), '次数': count, '单次期望': value,
            '总期望': value * count, '基础': base, '治疗区': bonus, '特殊独立': special}
