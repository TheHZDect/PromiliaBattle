# -*- coding: utf-8 -*-
"""战斗数据库构建的公共函数。"""
import glob
import json
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
WIKI = os.path.join(ROOT, 'wiki')
DATA = os.path.join(ROOT, '战斗', '数据')
OVERLAY = os.path.join(ROOT, '战斗', '标注')

ELEMENTS = '火水冰风木地雷光暗'
PROFESSIONS = ('猛攻', '爆发', '赋予', '增幅', '破坏')
LEVEL_TIERS = (1, 10, 20, 30, 40, 50, 60, 70, 80, 90, 100)
EQUIPMENT_TIERS = (0, 5, 10)


def load(path):
    with open(path, encoding='utf-8') as f:
        return json.load(f)


def save(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
        f.write('\n')
    print('written', os.path.relpath(path, ROOT))


def rel(path):
    return os.path.relpath(path, ROOT).replace('\\', '/')


def find_art(module, id_, *suffixes):
    """按 id 前缀查找可选本地图片；不存在时返回 None。"""
    base = os.path.join(WIKI, module, 'art')
    for suf in suffixes or ('',):
        hits = sorted(glob.glob(os.path.join(base, '%s_*%s' % (id_, suf))))
        if hits:
            return rel(hits[0])
    return None


def skill_icon(url):
    if not url:
        return None
    name = os.path.basename(url)
    p = os.path.join(WIKI, 'hero', 'skill_icons', name)
    return rel(p) if os.path.exists(p) else None


_RX_DMG = re.compile(r'([0-9]+(?:\.[0-9]+)?)%(攻击力|防御力|生命值上限|生命上限|生命值)(?:的)?[^，。0-9]{0,8}?'
                     r'([' + ELEMENTS + r'无]?)(?:属性)?(?:真实|物理)?伤害')
_RX_SECTION = re.compile(r'【([^】]{1,12})】')
_RX_BREAK = re.compile(r'破韧性?倍率\s*([\d.]+)%')

ATTRIBUTE_ALIASES = {
    '攻击力': '攻击', '防御力': '防御',
    '生命值上限': '生命', '生命上限': '生命', '生命值': '生命',
}


def split_sections(text):
    """把技能正文按【标签】切段；无标签归入「主段」。"""
    text = text or ''
    parts = _RX_SECTION.split(text)
    if len(parts) == 1:
        return [('主段', text)]
    out = [('主段', parts[0])]
    for i in range(1, len(parts), 2):
        out.append((parts[i], parts[i + 1]))
    return [(k, v) for k, v in out if v.strip()]


def parse_multipliers(text):
    """提取技能总段倍率；主导属性与元素显式分开，数值为小数倍率。"""
    out = []
    for tag, seg in split_sections(text):
        for m in _RX_DMG.finditer(seg):
            out.append({
                '标签': tag,
                '主导属性': ATTRIBUTE_ALIASES[m.group(2)],
                '元素': m.group(3) or None,
                '倍率': round(float(m.group(1)) / 100.0, 6),
                '原文': m.group(0),
            })
    return out


def tier_levels(max_level=100, equipment=False):
    """返回实际存储的离散档；包含上限，不在档位之间插值。"""
    tiers = EQUIPMENT_TIERS if equipment else LEVEL_TIERS
    out = [lv for lv in tiers if lv <= max_level]
    if max_level is not None and max_level not in out:
        out.append(max_level)
    return sorted(set(out))


def attribute_tiers(attributes, max_level=100):
    """{属性: 逐级数组} -> [{Lv, 属性}]，只保留决策档。"""
    return [{'Lv': lv,
             '属性': {name: values[lv - 1] for name, values in attributes.items()}}
            for lv in tier_levels(max_level)]


def parse_break_info(info):
    """只保留动作段的总破韧倍率与核验状态，不展开逐 hit 原始窗口。"""
    if not info:
        return {'状态': 'unknown', '段': []}
    rows = []
    for seg in ((info.get('damageDetails') or {}).get('segments') or []):
        match = _RX_BREAK.search(seg.get('result') or '')
        verified = seg.get('status') == 'verified' and match is not None
        rows.append({
            '标签': seg.get('label'),
            '说明': seg.get('description'),
            '状态': seg.get('status') or 'unknown',
            '倍率': round(float(match.group(1)) / 100.0, 6) if verified else None,
        })
    return {'状态': info.get('status') or 'unknown', '段': rows}


def attr_table():
    """wiki/hero/loadout.json 的属性表：id -> {名称, 百分比, 键}。

    百分比判定只认这张表。装备 details 逐件给的 ratio 与它自己的 battleInfo 互相矛盾
    （同一个 battleInfo=2001 既有 False 也有 True），不能作为判定依据。
    「键」：同名属性既有固定值又有百分比时（攻击/防御/生命/超限强度等），
    百分比那条加 % 后缀，避免 +10% 和 +40 混成同一个键。
    """
    d = load(os.path.join(WIKI, 'hero', 'loadout.json'))
    table = {a['id']: {'名称': a['name'], '百分比': bool(a.get('ratio'))}
             for a in d['attributes']}
    flags = {}
    for t in table.values():
        flags.setdefault(t['名称'], set()).add(t['百分比'])
    for t in table.values():
        t['键'] = (t['名称'] + '%'
                   if t['百分比'] and len(flags[t['名称']]) > 1 else t['名称'])
    return table


def conv_attrs(attrs, table):
    """{属性id: 原始值} -> {键: 值}；百分比属性按万分比转小数。"""
    out = {}
    for k, v in (attrs or {}).items():
        t = table.get(k)
        out[t['键'] if t else k] = (
            round(float(v) / 10000.0, 6) if (t and t['百分比']) else v)
    return out


def pct_to_ratio(v):
    """'363%' -> 3.63；'12.5%' -> 0.125；'30' -> 30。"""
    if isinstance(v, (int, float)):
        return v
    s = str(v).strip()
    if s.endswith('%'):
        return round(float(s[:-1]) / 100.0, 6)
    try:
        return float(s)
    except ValueError:
        return v


_EFFECT_TARGET = [
    (re.compile(r'(超限会心率)\s*(?:提高|增加)'), '超限会心'),
    (re.compile(r'(暴击伤害)\s*(?:提高|增加)'), '暴击'),
    (re.compile(r'(暴击率)\s*(?:提高|增加)'), '暴击'),
    (re.compile(r'([火水冰风木地雷光暗])属性[^，。；]{0,4}伤害\s*(?:提高|增幅)'), '属性增伤'),
    (re.compile(r'(受到的?[^，。；]{0,6}伤害)\s*提高'), '易伤'),
    (re.compile(r'(普攻|重击|星鸣技|星决技)[^，。；]{0,4}伤害\s*提高'), '动作分类'),
    (re.compile(r'超限伤害\s*提高'), '超限'),
    (re.compile(r'(造成的伤害|全伤害|所有伤害|伤害)\s*提高'), '通用增伤'),
    (re.compile(r'(攻击力)\s*(?:提高|增加)'), '面板'),
    (re.compile(r'(防御力?)\s*(?:提高|增加)'), '面板'),
    (re.compile(r'(生命值?上限|生命值)\s*(?:提高|增加)'), '面板'),
    (re.compile(r'(超限强度)\s*提高'), '超限强度'),
    (re.compile(r'(防御百分比穿透|防御穿透)'), '防御区'),
    (re.compile(r'(架势[^，。；]{0,6}效率|破韧效率)\s*提高'), '削韧'),
    (re.compile(r'(能量回复|蓄能[^，。；]{0,6}恢复速度|星决蓄能)'), '循环资源'),
    (re.compile(r'(冷却)(?:时间)?\s*(?:减免|缩减|减少)'), '循环资源'),
    (re.compile(r'(移动速度)\s*提高'), '机动'),
    (re.compile(r'(治疗量|受治疗效果)\s*提高'), '治疗'),
]
_NEG = re.compile(r'(降低|下降|减少)')
_STACK = re.compile(r'(?:可?最多?(?:叠加|累计)|叠满|至多叠加|下降)\s*(\d+)\s*层')
_DUR = re.compile(r'持续\s*(?:约\s*)?([\d.]+)\s*秒')
_CD = re.compile(r'冷却(?:时间)?\s*(?:为|约|是)?\s*([\d.]+)\s*秒')
_CLAUSE = re.compile(r'[。；;]')


def parse_effect(text, runs=None):
    """把中文被动文案拆成分句，逐句抽一个效果。

    一条分句里出现多个百分数时**不给值**：这类句子（「受到的伤害降低10%，造成的伤害
    提高10%」「最多可叠加10层」）里哪个是效果值、哪个是阈值，靠正则推不出来，
    猜错会静默把配装收益算反。宁可 需人工核对=None 让消费方回读原文。
    """
    text = (text or '').strip()
    # 源把效果数值单独标色（descriptionRuns 带 color），这比正则猜「哪个百分数是效果值」可靠
    marked = [q for q in (runs or []) if q.get('color') and re.fullmatch(r'[+\-]?[\d.]+\s*[%点]', q.get('text') or '')]
    if marked:
        positions = {}
        cursor = 0
        for q in runs:
            positions[id(q)] = cursor
            cursor += len(q.get('text') or '')
        segments = []
        start = 0
        for match in _CLAUSE.finditer(text):
            segments.append((start, match.end(), text[start:match.end()]))
            start = match.end()
        if start < len(text):
            segments.append((start, len(text), text[start:]))
        out = []
        for q in marked:
            raw = q['text'].strip()
            ratio = raw.endswith('%')
            val = float(re.match(r'[+\-]?([\d.]+)', raw).group(1))
            pos = positions[id(q)]
            seg = next((part for begin, end, part in segments if begin <= pos < end), text)
            out.append({'分句': seg,
                        '数值': round((-val if _NEG.search(seg) and '受' not in seg else val) / 100.0, 6) if ratio else val,
                        '单位': '%' if ratio else '点',
                        '效果目标': next((c for pat, c in _EFFECT_TARGET if pat.search(seg)), '未归类'),
                        '叠层': int(_STACK.search(seg).group(1)) if _STACK.search(seg) else None,
                        '持续秒': float(_DUR.search(seg).group(1)) if _DUR.search(seg) else None,
                        '冷却秒': float(_CD.search(seg).group(1)) if _CD.search(seg) else None,
                        '需人工核对': False, '来源': '标色数值'})
        return {'原文': text, '分句': out, '歧义分句数': 0}
    out = []
    for raw in _CLAUSE.split(text):
        seg = raw.strip().strip('，,')
        if not seg:
            continue
        pcts = re.findall(r'([+\-]?[\d.]+)\s*%', seg)
        pts = re.findall(r'([+\-]?[\d.]+)\s*点', seg)
        tgt = next((c for pat, c in _EFFECT_TARGET if pat.search(seg)), None)
        stack = _STACK.search(seg)
        dur = _DUR.search(seg)
        cd = _CD.search(seg)
        amb = len(pcts) > 1 or (pcts and pts)
        val = None
        if not amb:
            if len(pcts) == 1:
                val = round(float(pcts[0]) / 100.0, 6)
                if _NEG.search(seg) and tgt != '易伤':
                    val = -val
            elif len(pts) == 1 and not pcts:
                val = round(float(pts[0]), 6)
        out.append({'分句': seg, '数值': val, '单位': '%' if pcts and not amb else ('点' if pts and not amb else None),
                    '效果目标': tgt if (tgt and not amb) else ('需人工核对' if amb else tgt),
                    '叠层': int(stack.group(1)) if stack else None,
                    '持续秒': float(dur.group(1)) if dur else None,
                    '冷却秒': float(cd.group(1)) if cd else None,
                    '需人工核对': amb})
    return {'原文': text, '分句': out, '歧义分句数': sum(1 for o in out if o['需人工核对'])}
