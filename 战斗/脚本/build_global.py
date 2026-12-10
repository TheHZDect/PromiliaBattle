# -*- coding: utf-8 -*-
"""wiki/hero/loadout.json + wiki/pet/attribute-model.json -> 战斗/数据/全局.json

全局常量表：词条档位、品级倍率、奇波因子。数值为主，另保留词条与因子的效果原文（
该效果只存在于文本，结构化会丢信息）。乘区规则与公式不在此文件，见根目录 README.md。
"""
import os
import re
import collections
import json

from common import load, save, ROOT, DATA, OVERLAY, attr_table, conv_attrs

LOADOUT = os.path.join(ROOT, 'wiki', 'hero', 'loadout.json')
PMODEL = os.path.join(ROOT, 'wiki', 'pet', 'attribute-model.json')
ASSIST = os.path.join(ROOT, '战斗', '标注', '辅助因子.json')
OUT = '全局.json'

CHANNEL = [
    (re.compile(r'普攻与重击伤害提高'), '普攻/重击'),
    (re.compile(r'星鸣技与星决技伤害提高'), '星鸣/星决'),
    (re.compile(r'^(?!.*超限).*(造成的伤害提高|全伤害提高)'), '全部'),
    (re.compile(r'超限伤害提高'), '超限'),
]


# 属性 id -> 键名 只认 common.attr_table 这一套：百分比且与固定值同名的属性带 % 后缀，
# 否则 +10% 和 +40 会塌成同一个键（攻击/防御/生命/超限强度 都有这个问题）。
def conv(raw, table):
    return conv_attrs(raw, table)


def channel_of(desc, own_attrs):
    hits = [ch for pat, ch in CHANNEL if pat.search(desc or '')]
    if own_attrs:
        return '属性'
    return hits[0] if hits else '条件触发'


SEG = re.compile(r'[。；;]')
PCT = re.compile(r'([\d.]+)\s*%')
STACK = re.compile(r'(?:可叠加|至多(?:可)?叠加|下降)(\d+)')
DUR = re.compile(r'持续([\d.]+)秒')
OWN = re.compile(r'^(?:携带者)?(?:施放|触发|造成|受到|生命|低于|移动)')


TARGET = [
    (re.compile(r'(超限会心率)\s*提高'), '超限会心'),
    (re.compile(r'(全属性伤害)\s*提高'), '全部'),
    (re.compile(r'(造成的伤害|全伤害)\s*提高'), '全部'),
    (re.compile(r'(超限伤害)\s*提高'), '超限'),
    (re.compile(r'(暴击率|暴击伤害)\s*提高'), '暴击'),
    (re.compile(r'(攻击力|防御力|生命值?上限|生命值)\s*提高'), '面板'),
]


def effect_channel(seg):
    for pat, ch in TARGET:
        if pat.search(seg):
            return ch
    return '条件触发'


def parse_extra(seg):
    pcts = re.findall(r'([\d.]+)\s*%', seg)
    # 效果值取段内最后一个百分数：生息的「生命低于20% 时生成 10% 护盾」里 20% 是阈值不是效果
    pct = pcts[-1] if pcts else None
    st = STACK.search(seg)
    du = DUR.search(seg)
    ch = ('超限' if '超限伤害' in seg else '普攻/重击' if '普攻与重击伤害' in seg
          else '星鸣/星决' if '星鸣技与星决技' in seg else '全部' if '造成的伤害提高' in seg
          else '条件触发')
    cd = re.search(r'冷却\s*([\d.]+)\s*秒', seg)
    return {'原文': seg.strip(),
            '数值': float(pct) / 100 if pct else None,
            '效果目标': effect_channel(seg),
            '叠层': int(st.group(1)) if st else None,
            '持续秒': float(du.group(1)) if du else None,
            '冷却秒': float(cd.group(1)) if cd else None,
            '携带者条件': bool(OWN.search(seg))}


def entries_table(L):
    names = attr_table()
    used = {e['id'] for x in L['equipment'] for e in x.get('entries') or []}
    by_name = collections.defaultdict(dict)
    for eid, rows in L['entries'].items():
        if eid not in used:
            continue
        for r in rows:
            nm = r['name']
            lv = int(r['level'])
            vals = conv(r.get('attributes'), names)
            cur = by_name[nm].get(lv)
            text = (r.get('description') or '').strip()
            segs = [x.strip() for x in SEG.split(text) if x.strip()]
            rec = {'属性': vals, '文本': text, '基础': segs[0] if segs else '',
                   '附加': [parse_extra(x) for x in segs[1:]],
                   '条件': bool(r.get('conditional'))}
            if cur is None or sum(abs(v) for v in vals.values()) > sum(abs(v) for v in cur['属性'].values()):
                by_name[nm][lv] = rec
    table = {}
    for nm, levels in by_name.items():
        top = max(levels)
        lvs = {str(k): levels[k] for k in sorted(levels)}
        for k in lvs:
            lvs[k]['作用通道'] = channel_of(lvs[k]['基础'], lvs[k]['属性'])
        jumped = None
        for k in sorted(levels):
            if k >= 2 and len(levels[k]['文本']) > len(levels[k - 1]['文本']) + 20:
                jumped = k
                break
        table[nm] = {'档位上限': top, '级': lvs,
                     '质变起始级': jumped if jumped and jumped <= 12 else None,
                    }
    return table


def grade_table(L):
    tables = {json.dumps(x['quality'], sort_keys=True) for x in L['equipment'] if x.get('quality')}
    if len(tables) != 1:
        raise SystemExit('品级倍率表在源里出现 %d 种分叉，不能默认取首件' % len(tables))
    q = json.loads(tables.pop())
    return {str(g['grade']): {'名称': g['name'], '倍率': g['multiplier']} for g in q}


ALIAS = {
    '攻击%': ['攻击力', '攻击'], '生命%': ['生命值上限', '生命值', '生命'],
    '防御%': ['防御力', '防御'], '暴击率': ['暴击率'], '暴击伤害': ['暴击伤害'],
    '超限会心率': ['超限会心率'], '能量回复增幅': ['能量回复', '能量'],
    '防御百分比穿透': ['防御穿透', '穿透'],
}
PCTWORD = re.compile(r'([\d.]+)\s*%')


def conflicts(desc, attrs):
    """维基文案有过时的，数值字段可信度更高。只在属性名邻接的百分数对不上时才判冲突——
    早先按整段任意百分数匹配会把「生命4%、攻击1%」错配成两条冲突。"""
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
    import glob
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
               '属性': conv(f.get('attributes'), names) or None,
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
    L = load(LOADOUT)
    P = load(PMODEL)
    t = entries_table(L)
    g = grade_table(L)
    fc = factor_table(P, factor_types(ROOT), load(ASSIST)['校准'])
    pets = load(os.path.join(DATA, '奇波.json'))['奇波']
    refs = {i for p in pets for i in p['因子']['先天'] + p['因子']['推荐']}
    missing = sorted(refs - set(fc))
    if missing:
        raise SystemExit('因子唯一来源缺 %d 条被奇波引用的 id: %s' % (len(missing), missing[:8]))
    mechanics = load(os.path.join(OVERLAY, '公共机制.json'))
    save(os.path.join(ROOT, '战斗', '数据', OUT), {
        '_说明': '全局常量表：装备词条档位与质变、品级倍率、奇波因子、九系印记与元素超限、'
                 '武器回能、克制矩阵、敌人防御系数。乘区规则见根目录 README.md，此处只有数值。',
        '_生成': '战斗/脚本/build_global.py',
        '_来源': ['wiki/hero/loadout.json', 'wiki/pet/attribute-model.json', 'wiki/pet/details',
                  '战斗/标注/辅助因子.json', '战斗/标注/公共机制.json'],
        '词条': t,
        '品级倍率': g,
        '因子': fc,
        '印记': mechanics['印记'],
        '元素超限': mechanics['超限'],
        '武器回能': mechanics['武器回能'],
        '克制': mechanics['克制'],
        '敌人防御': mechanics['敌人防御'],
    })
    zy = sorted(n for n, v in t.items() if v['质变起始级'])
    print('词条 %d | 品级 %d 档 | 因子 %d（带数值 %d）| 印记 %d | 超限 %d | 武器 %d | 克制边 %d | 敌人分级 %d'
          % (len(t), len(g), len(fc), sum(1 for v in fc.values() if v['属性']),
             len(mechanics['印记']), len(mechanics['超限']), len(mechanics['武器回能']),
             mechanics['克制']['边数'], len(mechanics['敌人防御']['系数区间'])))
    print('检测到质变跳档的词条:', zy)


if __name__ == '__main__':
    main()
