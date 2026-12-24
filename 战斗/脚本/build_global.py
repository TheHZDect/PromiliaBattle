# -*- coding: utf-8 -*-
"""wiki/hero/loadout.json -> 战斗/数据/全局.json

全局常量表：词条档位、品级倍率、印记、元素超限、武器回能、克制与敌人防御。
奇波因子定义在奇波管线（奇波/角色战斗/数据/因子.json），此处不重复保存。
乘区规则与公式不在此文件，见根目录 README.md。
"""
import os
import re
import collections
import json

from common import load, save, ROOT, DATA, OVERLAY, attr_table, conv_attrs

LOADOUT = os.path.join(ROOT, 'wiki', 'hero', 'loadout.json')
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


def main():
    L = load(LOADOUT)
    t = entries_table(L)
    g = grade_table(L)
    mechanics = load(os.path.join(OVERLAY, '公共机制.json'))
    save(os.path.join(ROOT, '战斗', '数据', OUT), {
        '_说明': '全局常量表：装备词条档位与质变、品级倍率、九系印记与元素超限、'
                 '武器回能、克制矩阵、敌人防御系数、星赐规则（含部分填槽与永耀之星辰口径）。',
        '_生成': '战斗/脚本/build_global.py',
        '_来源': ['wiki/hero/loadout.json', '战斗/标注/公共机制.json'],
        '词条': t,
        '品级倍率': g,
        '印记': mechanics['印记'],
        '元素超限': mechanics['超限'],
        '武器回能': mechanics['武器回能'],
        '克制': mechanics['克制'],
        '敌人防御': mechanics['敌人防御'],
        '星赐': mechanics['星赐'],
    })
    zy = sorted(n for n, v in t.items() if v['质变起始级'])
    print('词条 %d | 品级 %d 档 | 印记 %d | 超限 %d | 武器 %d | 克制边 %d | 敌人分级 %d'
          % (len(t), len(g), len(mechanics['印记']), len(mechanics['超限']),
             len(mechanics['武器回能']), mechanics['克制']['边数'],
             len(mechanics['敌人防御']['系数区间'])))
    print('检测到质变跳档的词条:', zy)


if __name__ == '__main__':
    main()
