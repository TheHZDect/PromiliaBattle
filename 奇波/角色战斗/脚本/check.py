# -*- coding: utf-8 -*-
"""校验奇波角色战斗数据：奇波.json、因子.json 与标注引用。"""
import os
import sys

from common import ROOT, DATA, OVERLAY, load, tier_levels

ERRORS = []
FLAT_ATTR = {'攻击', '防御', '生命', '破韧值', '超限强度', '重量', '移动速度'}


def err(msg):
    ERRORS.append(msg)


def check_pet():
    d = load(os.path.join(DATA, '奇波.json'))
    rows = d['奇波']
    if len(rows) != 216:
        err('奇波条数 %d != 216' % len(rows))
    fac = load(os.path.join(DATA, '因子.json'))['因子']
    ids = {x['id'] for x in rows}
    if len(ids) != len(rows):
        err('奇波 id 重复')
    for x in rows:
        icon = x.get('图标')
        if icon and not os.path.exists(os.path.join(ROOT, icon)):
            err('%s 奇波图标路径无效: %s' % (x['名称'], icon))
        tiers = x.get('等级档') or []
        if [r['Lv'] for r in tiers] != tier_levels(100):
            err('%s 奇波等级档不完整' % x['名称'])
        if not tiers:
            err('%s 成长为空' % x['名称'])
        for tier in tiers:
            for k, hi in (('暴击率', 1), ('暴击伤害', 10), ('治疗加成', 10), ('受到治疗加成', 10)):
                if k in tier['属性'] and not 0 <= tier['属性'][k] <= hi:
                    err('%s Lv%s %s 不是小数口径' % (x['名称'], tier['Lv'], k))
        seen = {}
        for pulse in x.get('脉动档') or []:
            for k, v in pulse['属性'].items():
                if v < seen.get(k, float('-inf')):
                    err('%s 脉动累计属性 %s 倒退' % (x['名称'], k))
                seen[k] = v
        if not x['技能']:
            err('%s 技能为空' % x['名称'])
        for s in x['技能']:
            if not s['等级']:
                err('%s/%s 无技能等级' % (x['名称'], s['名称']))
            for lv in s['等级']:
                if '伤害' in (lv['描述'] or '') and '%攻击力' in (lv['描述'] or '') and not lv['倍率']:
                    err('%s/%s Lv%s 有伤害文案但未解析' % (x['名称'], s['名称'], lv['Lv']))
        for fid in x['因子']['先天'] + x['因子']['推荐']:
            if fid not in fac:
                err('%s 引用不存在的因子 %s' % (x['名称'], fid))
    return rows


def check_factors():
    d = load(os.path.join(DATA, '因子.json'))
    if len(d['因子']) != 234:
        err('因子应为 234 条，实际 %d' % len(d['因子']))
    for eid, f in d['因子'].items():
        for k, v in (f.get('属性') or {}).items():
            if k in FLAT_ATTR:
                continue
            if abs(v) > 1:
                err('因子 %s 的 %s=%s 疑似未换算为小数' % (eid, k, v))


def check_annotations(pets):
    by_name = {x['名称']: x for x in pets}
    overlay = load(os.path.join(OVERLAY, '增益类奇波分类表.json'))
    for group in overlay['分组']:
        for sub in group['子类']:
            for entry in sub['条目']:
                pet = by_name.get(entry['奇波'])
                if pet is None:
                    err('增益类奇波分类表引用不存在的奇波：%s' % entry['奇波'])
                elif entry['技能'] not in {s['名称'] for s in pet['技能']}:
                    err('增益类奇波分类表引用不存在的技能：%s/%s' % (entry['奇波'], entry['技能']))
    assist = load(os.path.join(OVERLAY, '辅助因子.json'))
    factors = load(os.path.join(DATA, '因子.json'))['因子']
    for fid in list(assist['因子']) + list(assist.get('校准') or {}):
        if fid not in factors:
            err('辅助因子校准引用不存在的因子：%s' % fid)


def check_fresh():
    here = os.path.dirname(os.path.abspath(__file__))
    for fn in sorted(os.listdir(DATA)):
        if not fn.endswith('.json'):
            continue
        path = os.path.join(DATA, fn)
        d = load(path)
        gen = d.get('_生成')
        if not gen:
            err('%s 没有 _生成 声明，无法追溯来源' % fn)
            continue
        src = os.path.join(ROOT, *gen.split('/'))
        if not os.path.exists(src):
            err('%s 声明的生成脚本不存在: %s' % (fn, gen))
            continue
        if os.path.getmtime(src) > os.path.getmtime(path) + 1:
            err('%s 比它的生成脚本 %s 旧，产物未重新生成' % (fn, os.path.basename(gen)))


def main():
    pets = check_pet()
    check_factors()
    check_annotations(pets)
    check_fresh()
    if ERRORS:
        print('FAIL %d' % len(ERRORS))
        for e in ERRORS[:40]:
            print(' -', e)
        sys.exit(1)
    print('OK 奇波 %d / 因子 %d' % (len(pets), len(load(os.path.join(DATA, '因子.json'))['因子'])))


if __name__ == '__main__':
    main()
