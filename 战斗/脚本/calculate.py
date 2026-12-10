# -*- coding: utf-8 -*-
"""计算当场确认的动作序列，或比较两个控制变量方案。

从文件或 stdin 读取 JSON：
    python 战斗/脚本/calculate.py scenario.json
    python 战斗/脚本/calculate.py - < scenario.json

单方案包含：角色、装备、灵子、局外、战斗、目标、增益、动作、窗口秒。
未提供目标时使用标准首领木桩：防御1150、最大架势20000，等级跟随攻击方且不启用等级压制。
比较方案包含：{"基线": {单方案}, "候选": {单方案}}。
本脚本不推轴；动作必须是 Skill 与用户当场确认后的输入。
"""
import json
import sys

import damage
import loadout
import poise
import support


def build_state(spec):
    if '面板' in spec and '角色' not in spec:
        combat = spec.get('战斗') or {}
        battle = loadout.combat_panel(spec['面板'], combat.get('基础'),
                                      combat.get('百分比'), combat.get('固定'))
        return None, spec['面板'], battle, []
    hs = spec.get('角色') or {}
    hero = loadout.hero(hs.get('名称') or hs.get('id'), hs.get('等级', 100),
                        hs.get('临阶'), hs.get('定弦', 0), hs.get('好感', 0),
                        hs.get('技能额外'), hs.get('技能覆盖'))
    items = [loadout.equipment(x.get('名称') or x.get('id'), x.get('强化'),
                               x.get('星级'), x.get('品级', 5))
             for x in spec.get('装备') or []]
    ss = spec.get('灵子')
    soul = (loadout.soulessence(ss.get('名称') or ss.get('id'), ss.get('等级', 100),
                                ss.get('突破'), ss.get('星阶')) if ss else None)
    built = loadout.build(hero, items, soul, spec.get('局外'), spec.get('战斗'))
    return built, built['局外面板'], built['战斗面板'], built['套装']


def standard_target(attacker_level, overrides=None):
    """标准首领木桩：固定Lv100首领代表防御/架势，等级跟随攻击方且默认不压制。"""
    target = {'模板': '标准首领木桩', '等级': attacker_level, '防御': 1150,
              '最大架势': 20000, '属性抗性': {}, '破韧': False, '等级压制': False}
    target.update(overrides or {})
    return target


def run(spec):
    built, initial, battle, sets = build_state(spec)
    level = (spec.get('角色') or {}).get('等级', spec.get('攻击方等级', 100))
    battle, buffs, target, effect_details = support.apply_effects(
        spec.get('辅助效果'), battle, spec.get('增益'), standard_target(level, spec.get('目标')))
    result = damage.rotation(spec.get('动作') or [], battle, target, buffs, level)
    healing = [support.expected_healing(action, action.get('面板', battle),
                                        action.get('目标', target), action.get('增益', buffs))
               for action in spec.get('治疗动作') or []]
    if healing:
        result['治疗'] = {'总期望': sum(x['总期望'] for x in healing), '动作': healing}
    if '印记事件' in spec:
        result['印记'] = support.imprint_ledger(spec.get('印记事件'), spec.get('初始印记'))
    result['辅助效果明细'] = effect_details
    poise_result = None
    if '破韧动作' in spec:
        poise_result = poise.rotation(spec.get('破韧动作'), battle, target, buffs, level,
                                      spec.get('允许部分破韧', False))
    window = spec.get('窗口秒')
    if window is not None:
        if window <= 0:
            raise damage.CalcError('窗口秒必须大于 0')
        result['DPS'] = result['总期望'] / window
        if poise_result is not None:
            poise_result['每秒破韧'] = poise_result['总期望'] / window
    output = {'状态': built['角色']['状态'] if built else spec.get('状态'),
              '局外面板': initial, '战斗面板': battle, '套装': sets, '目标': target, '伤害': result}
    if poise_result is not None:
        output['破韧'] = poise_result
    return output


def main():
    if len(sys.argv) != 2:
        print(__doc__)
        return
    try:
        text = sys.stdin.read() if sys.argv[1] == '-' else open(sys.argv[1], encoding='utf-8').read()
        spec = json.loads(text)
        if '基线' in spec or '候选' in spec:
            if not {'基线', '候选'} <= set(spec):
                raise damage.CalcError('比较输入必须同时提供基线与候选')
            baseline = run(spec['基线'])
            candidate = run(spec['候选'])
            metric = spec.get('指标', '伤害')
            if metric == '破韧':
                comparison = damage.compare(baseline['破韧'], candidate['破韧'])
            elif metric == '治疗':
                comparison = damage.compare(baseline['伤害']['治疗'], candidate['伤害']['治疗'])
            elif metric == '伤害':
                comparison = damage.compare(baseline['伤害'], candidate['伤害'])
            else:
                raise damage.CalcError('比较指标必须是伤害、治疗或破韧')
            result = {'基线': baseline, '候选': candidate, '比较': comparison}
        else:
            result = run(spec)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print('ERROR:', exc, file=sys.stderr)
        raise SystemExit(2)
    print(json.dumps(result, ensure_ascii=False, indent=1))


if __name__ == '__main__':
    main()
