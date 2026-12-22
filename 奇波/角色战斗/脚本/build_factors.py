# -*- coding: utf-8 -*-
"""wiki/pet/attribute-model.json + wiki/pet/details + 标注/辅助因子.json -> 奇波/角色战斗/数据/因子.json

只生成角色战斗口径的 234 条奇波因子定义与数值；对决口径的因子数据在 奇波/奇波对战。
"""
import glob
import os
import re

from common import ROOT, WIKI, DATA, OVERLAY, load, save, attr_table, conv_attrs

PMODEL = os.path.join(WIKI, 'pet', 'attribute-model.json')
ASSIST = os.path.join(OVERLAY, '辅助因子.json')
OUT = os.path.join(DATA, '因子.json')

ALIAS = {
    '攻击%': ['攻击力', '攻击'], '生命%': ['生命值上限', '生命值', '生命'],
    '防御%': ['防御力', '防御'], '暴击率': ['暴击率'], '暴击伤害': ['暴击伤害'],
    '超限会心率': ['超限会心率'], '能量回复增幅': ['能量回复', '能量'],
    '防御百分比穿透': ['防御穿透', '穿透'],
}
PCTWORD = re.compile(r'([\d.]+)\s*%')


def conflicts(desc, attrs):
    """维基文案有过时的，数值字段可信度更高。只在属性名邻接的百分数对不上时才判冲突。"""
    hits = []
    for nm, v in (attrs or {}).items():
        if nm not in ALIAS:
            continue
        pct = round(v * 100, 4)
        for word in ALIAS[nm]:
            m = re.search(word + r'[^0-9%]{0,6}?(降低|下降|减少|提高|增加)([\d.]+)\s*%', desc or '')
            if m:
                sign = -1.0 if m.group(1) in ('降低', '下降', '减少') else 1.0
                shown = sign * float(m.group(2))
                if abs(shown - pct) > 0.01:
                    hits.append({'属性': nm, '数值字段': pct, '文案': shown, '邻接词': word})
                break
    return hits or None


def factor_types(root):
    """从 pet details 的 petFactors 取 类型 码：attribute-model 里没有这一维。"""
    out = {}
    for f in glob.glob(os.path.join(root, 'wiki', 'pet', 'details', '*.json')):
        d = load(f)
        for key in ('innate', 'recommended'):
            for x in (d.get('petFactors') or {}).get(key, []):
                if x.get('id'):
                    out.setdefault(x['id'], x.get('type'))
    return out


def factor_table(P, types=None, calibrated=None):
    names = attr_table()
    calibrated = calibrated or {}
    out = {}
    for f in P.get('factors') or []:
        rec = {'名称': f.get('name'), '稀有度': f.get('rarity'),
               '描述': (calibrated.get(f['id'], {}).get('描述') or f.get('description') or '').strip(),
               '属性': conv_attrs(f.get('attributes'), names) or None,
               '静态': f.get('static'), '方向': '负面' if (f.get('gradeScore') or 0) < 0 else '正面'}
        if types and f['id'] in types:
            rec['类型'] = types[f['id']]
        cf = conflicts(rec['描述'], rec['属性'])
        if cf:
            rec['与文本冲突'] = cf
        out[f['id']] = rec
    unknown = sorted(set(calibrated) - set(out))
    if unknown:
        raise SystemExit('辅助因子校准引用不存在的 id: %s' % unknown)
    return out


def main():
    P = load(PMODEL)
    calibrations = load(ASSIST)['校准']
    fc = factor_table(P, factor_types(ROOT), calibrations)
    pets_path = os.path.join(DATA, '奇波.json')
    if os.path.exists(pets_path):
        pets = load(pets_path)['奇波']
        refs = {i for p in pets for i in p['因子']['先天'] + p['因子']['推荐']}
        missing = sorted(refs - set(fc))
        if missing:
            raise SystemExit('因子唯一来源缺 %d 条被奇波引用的 id: %s' % (len(missing), missing[:8]))
    save(OUT, {
        '_说明': '奇波因子定义与数值（角色战斗口径）：全量 234 条因子及辅助因子人工校准。',
        '_生成': '奇波/角色战斗/脚本/build_factors.py',
        '_来源': ['wiki/pet/attribute-model.json', 'wiki/pet/details',
                  '奇波/角色战斗/标注/辅助因子.json'],
        '因子': fc,
    })
    print('因子 %d（带数值 %d）' % (len(fc), sum(1 for v in fc.values() if v['属性'])))


if __name__ == '__main__':
    main()
