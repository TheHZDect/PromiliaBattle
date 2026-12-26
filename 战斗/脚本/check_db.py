# -*- coding: utf-8 -*-
"""校验战斗数据库：条数、等级覆盖、字段完整性、可选图标引用、id 唯一性、百分比口径。
"""
import os
import sys
from common import ROOT, DATA, OVERLAY, load, attr_table, PROFESSIONS, tier_levels
PET_DATA = os.path.join(ROOT, '奇波', '角色战斗', '数据')
PET_OVERLAY = os.path.join(ROOT, '奇波', '角色战斗', '标注')

ERRORS = []

# 固定值属性按点数存，百分比属性按小数存；只有后者需要做量级哨兵
FLAT_ATTR = {'攻击', '防御', '生命', '破韧值', '超限强度', '重量', '移动速度'}


def err(msg):
    ERRORS.append(msg)


def exists(path):
    return bool(path) and os.path.exists(os.path.join(ROOT, path))


def check_annotations():
    rows = load(os.path.join(OVERLAY, '角色.json'))['角色']
    for hero_name, hero in rows.items():
        for skill_name, note in (hero.get('技能') or {}).items():
            label = '%s/%s' % (hero_name, skill_name)
            if any(key in note for key in ('实测校准', '循环校准')):
                err(label + ' 仍使用旧校准字段，必须统一为人工校准')
            calibration = note.get('人工校准')
            if calibration is None:
                continue
            if any(not calibration.get(key) for key in ('类型', '规则', '来源')):
                err(label + ' 人工校准缺少类型、规则或来源')
            if (not isinstance(calibration.get('规则'), list)
                    or any(not isinstance(rule, str) or not rule.strip()
                           for rule in calibration.get('规则') or [])):
                err(label + ' 人工校准规则必须是非空字符串数组')
            source = calibration.get('来源') or {}
            if not all(isinstance(source.get(key), str) and source[key].strip()
                       for key in ('类型', '名称')):
                err(label + ' 人工校准来源必须注明类型与名称')
            seen = set()
            for segment in calibration.get('派生段') or []:
                key = (segment.get('技能等级'), segment.get('段'))
                if not all(isinstance(value, int) and value > 0 for value in key) or key in seen:
                    err(label + ' 派生段技能等级/段号无效或重复：%r' % (key,))
                seen.add(key)
                multipliers = segment.get('倍率') or []
                if not segment.get('标签') or not multipliers:
                    err(label + ' 派生段缺标签或倍率：%r' % (key,))
                by_element = {}
                for multiplier in multipliers:
                    element = multiplier.get('元素')
                    by_element[element] = round(by_element.get(element, 0) + multiplier['倍率'], 6)
                windows = segment.get('原生窗口') or []
                window_elements = {}
                for window in windows:
                    element = window.get('元素')
                    window_elements[element] = round(window_elements.get(element, 0) + window['倍率'], 6)
                if windows and window_elements != by_element:
                    err(label + ' 原生窗口与派生段分元素合计不一致：%r' % (key,))


def check_heroes(table):
    d = load(os.path.join(DATA, '角色.json'))
    rows = d['角色']
    if len(rows) != 23:
        err('角色条数 %d != 23' % len(rows))
    ids = [x['id'] for x in rows]
    if len(ids) != len(set(ids)):
        err('角色 id 重复')
    expected_levels = tier_levels(100)
    if d.get('_档位', {}).get('等级') != expected_levels:
        err('角色等级档元数据不一致')
    for h in rows:
        tiers = h.get('等级档') or []
        if [x['Lv'] for x in tiers] != expected_levels:
            err('%s 等级档不是配置的离散档' % h['名称'])
        for tier in tiers:
            base = tier['属性']
            for k in ('生命', '攻击', '防御', '暴击率', '暴击伤害', '超限强度', '破韧值', '超限会心率'):
                if k not in base or not isinstance(base[k], (int, float)):
                    err('%s Lv%s 基础属性 %s 缺失' % (h['名称'], tier['Lv'], k))
            for k, hi in (('暴击率', 1), ('暴击伤害', 10), ('超限会心率', 1)):
                if k in base and not 0 <= base[k] <= hi:
                    err('%s Lv%s %s 不是小数口径' % (h['名称'], tier['Lv'], k))
        if not h['元素']:
            err('%s 元素为空' % h['名称'])
        if not h['定弦']:
            err('%s 缺少定弦' % h['名称'])
        if not isinstance(h['好感'], list):
            err('%s 好感字段缺失' % h['名称'])
        for path in (h['头像'], h['立绘']):
            if path and not exists(path):
                err('%s 图片路径无效: %s' % (h['名称'], path))
        for s in h['技能']:
            if s.get('空占位'):
                if not s.get('说明') or any(lv['描述'].strip() or lv['倍率'] for lv in s['等级']):
                    err('%s/%s 空占位标记与内容不一致' % (h['名称'], s['名称']))
            elif any(not lv['描述'].strip() for lv in s['等级']):
                err('%s/%s 存在未标明的空技能文案' % (h['名称'], s['名称']))
            if s['冷却'] is None:
                err('%s/%s 冷却为空' % (h['名称'], s['名称']))
            if s['能量'] is None:
                err('%s/%s 能量为空' % (h['名称'], s['名称']))
            if s['图标'] and not exists(s['图标']):
                err('%s 技能图标缺失: %s' % (h['名称'], s['图标']))
            if s['等级上限'] and s['等级上限'] > 1 and len(s['等级']) != s['等级上限']:
                err('%s/%s 等级 %d != %d' % (h['名称'], s['名称'], len(s['等级']), s['等级上限']))
            for lv in s['等级']:
                scaling = '%攻击力' in (lv['描述'] or '') or '%防御力' in (lv['描述'] or '')
                if '伤害' in (lv['描述'] or '') and scaling and not lv['倍率']:
                    err('%s/%s Lv%s 有伤害文案但未解析出倍率' % (h['名称'], s['名称'], lv['Lv']))
                derived = lv.get('派生段') or []
                if derived:
                    actual = {}
                    for segment in derived:
                        for m in segment['倍率']:
                            key = (m['主导属性'], m['元素'])
                            actual[key] = round(actual.get(key, 0) + m['倍率'], 6)
                    expected = {}
                    for m in lv['倍率']:
                        if m['标签'] == '普攻':
                            key = (m['主导属性'], m['元素'])
                            expected[key] = round(expected.get(key, 0) + m['倍率'], 6)
                    mismatched = any(abs(expected.get(key, 0) - actual.get(key, 0)) > 0.0051
                                     for key in set(actual) | set(expected))
                    if lv.get('派生段完整') != (not mismatched):
                        err('%s/%s Lv%s 派生段完整性标记与合计不一致' % (h['名称'], s['名称'], lv['Lv']))
                    if mismatched and (not lv.get('派生段差额') or not lv.get('派生段说明')):
                        err('%s/%s Lv%s 不完整派生段缺少差额或说明' % (h['名称'], s['名称'], lv['Lv']))
                for segment in lv.get('破韧', {}).get('段', []):
                    if segment['状态'] == 'verified' and segment['倍率'] is None:
                        err('%s/%s Lv%s 已核验破韧段缺倍率' % (h['名称'], s['名称'], lv['Lv']))
                    if segment['状态'] != 'verified' and segment['倍率'] is not None:
                        err('%s/%s Lv%s 未核验破韧段不得给值' % (h['名称'], s['名称'], lv['Lv']))
    counts = {name: sum(1 for h in rows if h.get('职业') == name) for name in PROFESSIONS}
    expected = {'猛攻': 5, '爆发': 3, '赋予': 4, '增幅': 7, '破坏': 4}
    if counts != expected:
        err('职业分布 %r != %r' % (counts, expected))
    if sum(1 for h in rows if h['名称'] == '星临者（主角）') != 1:
        err('主角必须且只能以 星临者（主角） 出现一次')
    return rows


def check_equipment(table):
    global GN
    GN = load(os.path.join(DATA, '全局.json'))
    d = load(os.path.join(DATA, '装备.json'))
    rows = d['装备']
    if len(rows) != 147:
        err('装备条数 %d != 147' % len(rows))
    ids = [x['id'] for x in rows]
    if len(ids) != len(set(ids)):
        err('装备 id 重复')
    for x in rows:
        if x['图标'] and not exists(x['图标']):
            err('%s 装备图标路径无效: %s' % (x['名称'], x['图标']))
        expected = tier_levels(x['等级上限'], equipment=True)
        if not x['主属性'] or not x['主属性'][0]['等级档']:
            err('%s 主属性为空' % x['名称'])
        for m in x['主属性']:
            if [r['Lv'] for r in m['等级档']] != expected:
                err('%s 主属性 %s 强化档不一致' % (x['名称'], m['名称']))
            if m['百分比'] and any(not 0 <= r['值'] <= 1 for r in m['等级档']):
                err('%s 主属性 %s 不是小数口径' % (x['名称'], m['名称']))
            if not m['百分比'] and any(r['值'] < 1 for r in m['等级档'][-1:]):
                err('%s 主属性 %s 固定值量级可疑（应为点数）' % (x['名称'], m['名称']))
        if [r['星'] for r in x['词条档']] != list(range(x['星级上限'] + 1)):
            err('%s 星级词条档不完整' % x['名称'])
        max_affixes = x['词条档'][-1]['词条']
        if x['稀有度'] == '5星':
            if not max_affixes:
                err('%s 5★ 却无词条' % x['名称'])
        for tier in x['词条档']:
            for e in tier['词条']:
                g = GN['词条'].get(e['名称'])
                if g is None:
                    err('%s 词条 %s 不在 全局.json 的 23 条里' % (x['名称'], e['名称']))
                elif e['满星等级'] > g['档位上限']:
                    err('%s 词条 %s 累计等级 %d 超上限 %d'
                        % (x['名称'], e['名称'], e['满星等级'], g['档位上限']))
        for sf in (x['套装']['效果'] if x['套装'] else []):
            if '未归类' in sf['乘区']:
                err('%s 套装 %d 件效果未归类: %s' % (x['名称'], sf['件数'], sf['原文'][:30]))
    return rows


def check_soul():
    d = load(os.path.join(DATA, '灵子.json'))
    rows = d['灵子']
    if len(rows) != 57:
        err('灵子条数 %d != 57' % len(rows))
    for x in rows:
        if x['图标'] and not exists(x['图标']):
            err('%s 灵子图标路径无效: %s' % (x['名称'], x['图标']))
        tiers = x.get('等级档') or []
        if [r['Lv'] for r in tiers] != tier_levels(x['等级上限']):
            err('%s 灵子等级档不完整' % x['名称'])
        if not tiers or not tiers[-1]['属性']:
            err('%s 基础属性为空' % x['名称'])
        if not x['突破']:
            err('%s 突破为空' % x['名称'])
        if not x['星阶']:
            err('%s 缺少星阶' % x['名称'])
        for s in x['星阶']:
            if not s['描述']:
                err('%s 星阶 %s 缺描述' % (x['名称'], s['星']))
    practice = next(x for x in rows if x['名称'] == '修行中')
    star0 = next(s for s in practice['星阶'] if s['星'] == 0)
    targets = [x['效果目标'] for x in star0['效果']['分句']]
    if targets != ['属性增伤', '动作分类']:
        err('修行中的光伤/重击两个标色数值未归入各自分句')
    return rows


def check_soul_annotations(rows):
    by_name = {x['名称']: x for x in rows}
    heroes = {x['名称'] for x in load(os.path.join(DATA, '角色.json'))['角色']}
    entries = load(os.path.join(OVERLAY, '灵子归属.json'))['条目']
    seen = set()
    counts = {}
    for entry in entries:
        name = entry['灵子']
        category = entry.get('分类')
        role = entry.get('角色')
        counts[category] = counts.get(category, 0) + 1
        if name in seen:
            err('灵子归属重复：%s' % name)
        seen.add(name)
        item = by_name.get(name)
        if item is None:
            err('灵子归属引用不存在的灵子：%s' % name)
            continue
        if item.get('获取分类') != category:
            err('%s 获取分类未写入生成数据' % name)
        if entry.get('备注') and item.get('备注') != entry['备注']:
            err('%s 灵子备注未写入生成数据' % name)
        if category == '角色专武':
            if role not in heroes:
                err('%s 设计对应角色不存在：%s' % (name, role))
            if item.get('设计对应角色') != role:
                err('%s 设计对应角色未写入生成数据' % name)
        elif category == '大月卡5选一':
            if role or item.get('设计对应角色'):
                err('%s 大月卡5选一不应标角色专武归属' % name)
        elif category in ('家园获得（概率极低）', '非家园池'):
            if role or item.get('设计对应角色'):
                err('%s 非专武获取灵子不应标角色专武归属' % name)
        else:
            err('%s 未知灵子获取分类：%s' % (name, category))
    if counts != {'大月卡5选一': 5, '角色专武': 12, '家园获得（概率极低）': 12,
                  '非家园池': 2}:
        err('灵子归属条数与用户确认清单不一致：%r' % counts)


def check_pet():
    d = load(os.path.join(PET_DATA, '奇波.json'))
    rows = d['奇波']
    if len(rows) != 216:
        err('奇波条数 %d != 216' % len(rows))
    fac = load(os.path.join(PET_DATA, '因子.json'))['因子']
    ids = {x['id'] for x in rows}
    if len(ids) != len(rows):
        err('奇波 id 重复')
    for x in rows:
        if x['图标'] and not exists(x['图标']):
            err('%s 奇波图标路径无效: %s' % (x['名称'], x['图标']))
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


def check_pet_annotations(pets):
    by_name = {x['名称']: x for x in pets}
    overlay = load(os.path.join(PET_OVERLAY, '增益类奇波分类表.json'))
    for group in overlay['分组']:
        for sub in group['子类']:
            for entry in sub['条目']:
                pet = by_name.get(entry['奇波'])
                if pet is None:
                    err('增益类奇波分类表引用不存在的奇波：%s' % entry['奇波'])
                elif entry['技能'] not in {s['名称'] for s in pet['技能']}:
                    err('增益类奇波分类表引用不存在的技能：%s/%s' % (entry['奇波'], entry['技能']))


def check_cumulative(heroes):
    for x in heroes:
        nums = {str(r['序号']) for r in x['技能']}
        for r in x.get('临阶', []):
            bad = set(r.get('技能等级') or {}) - nums
            if bad:
                err('%s 临阶 技能等级 键 %s 不在技能序号里' % (x['名称'], sorted(bad)))
            if len(r.get('槽位') or []) != 5:
                err('%s 临阶 %s 槽位应为 5 个' % (x['名称'], r['阶']))
            for sl in r.get('槽位') or []:
                if sl.get('类') == '永耀' and sl.get('技能加成'):
                    err('%s 永耀槽不应带技能加成' % x['名称'])
                for k in (sl.get('技能加成') or {}):
                    if k not in nums:
                        err('%s 临阶槽位 技能加成键 %s 非法' % (x['名称'], k))
        for key in ('临阶', '定弦', '好感'):
            rows = x.get(key) or []
            seen = {}
            for r in rows:
                for k, v in (r.get('属性') or {}).items():
                    if v < seen.get(k, float('-inf')):
                        err('%s %s 的 %s 累计值倒退' % (x['名称'], key, k))
                    seen[k] = v
                for k, v in (r.get('技能等级') or {}).items():
                    if v < seen.get('技能等级:' + k, float('-inf')):
                        err('%s 临阶 技能等级 %s 累计值倒退' % (x['名称'], k))
                    seen['技能等级:' + k] = v


def check_fresh():
    """防止「改了脚本却没写盘、构建却全绿」：每个产物必须声明生成者，且比该脚本旧就算过期。
    曾经 build_pet 的 save() 被误删，奇波.json 停在旧结构而全库校验通过。"""
    import time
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
        src = os.path.join(here, os.path.basename(gen))
        if not os.path.exists(src):
            err('%s 声明的生成脚本不存在: %s' % (fn, gen))
            continue
        if os.path.getmtime(src) > os.path.getmtime(path) + 1:
            err('%s 比它的生成脚本 %s 旧，产物未重新生成' % (fn, os.path.basename(gen)))


def check_global():
    g = load(os.path.join(DATA, '全局.json'))
    for key, want in (('词条', 23), ('印记', 9), ('元素超限', 9), ('武器回能', 8)):
        if len(g[key]) != want:
            err('%s 应为 %d 条，实际 %d' % (key, want, len(g[key])))
    zy = sorted(k for k, v in g['词条'].items() if v['质变起始级'])
    if zy != ['壁立', '生息', '累势', '超限强度']:
        err('质变词条判定漂移: %s' % zy)
    if g['克制']['边数'] != 16:
        err('克制边数应为 16，实际 %d' % g['克制']['边数'])
    if sorted(g['品级倍率']) != ['1', '2', '3', '4', '5']:
        err('品级倍率缺档')
    xc = g.get('星赐') or {}
    if xc.get('永耀之星辰', {}).get('每板颗数', {}).get('总计') != 6:
        err('全局 星赐 规则缺失或永耀颗数错误')


def check_accessors():
    import loadout
    groups = loadout.professions()
    if {k: len(v) for k, v in groups.items()} != {'猛攻': 5, '爆发': 3, '赋予': 4, '增幅': 7, '破坏': 4}:
        err('统一查询的职业分组不一致')
    lightning = loadout.candidates('装备', stat='雷属性伤害增幅')
    if not lightning or any('雷属性伤害增幅' not in x['主属性'] for x in lightning):
        err('装备主属性候选筛选错误')
    souls = loadout.candidates('灵子', profession='猛攻')
    if not souls or any(x['职业'] not in ('猛攻', '全职业通用') for x in souls):
        err('灵子职业候选筛选错误')
    h = loadout.hero('末音', level=100, rank=12)
    if h['状态'] != {'等级': 100, '临阶': 12, '定弦': 0, '好感': 0}:
        err('末音 Lv100 基线状态解析错误')
    if h['技能'][0]['有效等级'] != 11:
        err('末音技能等级未按基础 + 满临阶星赐推导')
    skill = h['技能'][0]['数据']
    stage4 = next(x for x in skill['派生段'] if x['段'] == 4)
    values = {x['元素']: x['倍率'] for x in stage4['倍率']}
    if values != {'风': 1.08, '雷': 1.88} or not skill['派生段完整']:
        err('末音 Lv11 普攻第4段派生倍率或完整性错误')
    peipei = loadout.hero('佩佩')['技能'][0]['数据']
    if peipei['派生段完整'] or not peipei['派生段差额']:
        err('佩佩原始普攻缺次数时必须标记派生段不完整')
    xiaer = loadout.hero('夏儿')['技能'][0]
    if ('投枪伤害提高200%' not in xiaer['数据']['描述']
            or '改为600%' not in xiaer['数据']['描述']
            or not any(m['标签'] == '重击' and m['倍率'] == 7 for m in xiaer['数据']['倍率'])):
        err('夏儿 Lv11 投枪基础倍率或条件增伤读取错误')
    if any('+300%' in note for note in xiaer.get('标注', {}).get('附加效果', [])):
        err('夏儿标注不得把 Lv1 投枪增伤写死到所有技能等级')
    xiaer_stages = {segment['段']: segment for segment in xiaer['数据'].get('派生段') or []}
    if set(xiaer_stages) != {5, 6}:
        err('夏儿 Lv11 缺少已核验的普攻第5/6段')
    if [sum(m['倍率'] for m in xiaer_stages[stage]['倍率']) for stage in (5, 6)] != [2.5, 2.4]:
        err('夏儿 Lv11 普攻第5/6段倍率不是 2.50/2.40')
    if round(sum(m['倍率'] for stage in xiaer_stages.values() for m in stage['倍率']), 6) != 4.9:
        err('夏儿 Lv11 普攻第5/6段合计倍率不是 4.90')
    if any(round(sum(window['倍率'] for window in segment['原生窗口']), 6)
           != round(sum(m['倍率'] for m in segment['倍率']), 6)
           for segment in xiaer_stages.values()):
        err('夏儿 Lv11 原生窗口合计与派生段倍率不一致')
    if xiaer['数据'].get('派生段完整') is not False:
        err('夏儿只核验第5/6段时不得标记整套派生段完整')
    calibration = xiaer.get('标注', {}).get('人工校准') or {}
    if calibration.get('来源', {}).get('页面') != 'https://promilia.wiki/damage':
        err('夏儿 Lv11 派生段缺少计算器来源')
    xiaer_full = next(h for h in load(os.path.join(DATA, '角色.json'))['角色'] if h['名称'] == '夏儿')
    xiaer_normal = next(s for s in xiaer_full['技能'] if s['名称'] == '流水贯石')
    if [lv['Lv'] for lv in xiaer_normal['等级'] if lv.get('派生段')] != [11]:
        err('夏儿派生段只能落在已核验的 Lv11，不得外推其他等级')
    if loadout.hero('星临者（女）')['名称'] != '星临者（主角）':
        err('主角上游名称未归一')
    for lv, rk in ((80, None), (90, 7), (10, 0)):
        ok_h = loadout.hero('末音', level=lv, rank=rk)
        if ok_h['状态']['等级'] != lv:
            err('星赐开启等级下限口径错误：Lv%s 临阶%s 被拒绝' % (lv, rk))
    if loadout.hero('末音', level=80)['状态']['临阶'] != 7:
        err('省略临阶时应取人物等级可开启的最高星赐阶')
    for func, label in (
            (lambda: loadout.hero('末音', level=81), '未配置角色等级'),
            (lambda: loadout.hero('末音', level=70, rank=7), '星赐开启等级不足'),
            (lambda: loadout.hero('末音', level=90, rank=9), '高阶星赐人物等级不足'),
            (lambda: loadout.hero('末音', skill_overrides={'1': 0}), '非法技能覆盖'),
            (lambda: loadout.soulessence('厨房的秘密', level=81, rank=5), '灵子突破等级上限')):
        try:
            func()
        except loadout.DataError:
            pass
        else:
            err(label + ' 未被查询器拒绝')
    weapon = loadout.equipment('雷殛')
    if weapon['状态'] != {'强化': 15, '星级': 6, '品级': 5}:
        err('装备默认满档解析错误')
    soul = loadout.soulessence('厨房的秘密', level=80, rank=5, star=0)
    if soul['状态'] != {'等级': 80, '突破': 5, '星阶': 0}:
        err('灵子指定档解析错误')
    if loadout.soulessence('厨房的秘密')['状态']['星阶'] != 0:
        err('五星灵子省略星阶时必须默认 0')
    if loadout.soulessence('厨房的秘密', star=None)['状态']['星阶'] != 0:
        err('计算入口传入空星阶时，五星灵子必须默认 0')
    prank = loadout.soulessence('恶作剧前奏')
    if prank['状态']['星阶'] != 4 or loadout.soulessence('恶作剧前奏', star=0)['状态']['星阶'] != 0:
        err('四星灵子省略星阶时必须默认满星，且显式0星必须可覆盖')
    moon = loadout.soulessence('月下秘仪')
    if moon.get('获取分类') != '角色专武' or moon.get('设计对应角色') != '红宝石':
        err('精确灵子查询未返回获取分类或设计对应角色')
    mw = loadout.soulessence('美味稍等片刻', star=1)
    if '5.63%' not in mw['被动']['描述'] or '不可叠层' not in (mw.get('备注') or ''):
        err('美味稍等片刻星阶1数值或不可叠层备注查询错误')
    buffs = loadout.candidates('奇波', element='雷', buff='雷印')
    if not buffs or '电锯螳' not in {x['名称'] for x in buffs} or any(not x['增益分类'] for x in buffs):
        err('奇波印记增益分类查询错误')
    team_buffs = loadout.candidates('奇波', buff='团队雷属性增伤')
    if '铁鬃霸主' not in {x['名称'] for x in team_buffs}:
        err('奇波团队增益分类查询错误')
    pet = loadout.pet('电锯螳', level=80, pulse=5)
    if pet['状态'] != {'等级': 80, '脉动': 5} or not pet['成长']:
        err('奇波指定档解析错误')


def check_damage():
    import damage
    import loadout
    normal = damage.expected_damage(
        {'名称': '机制算例', '通道': '常规', '主导属性': '攻击', '倍率': 2.4,
         '元素': '火', '标签': ['普攻']},
        {'攻击': 1850, '超限强度': 200, '暴击率': 1, '暴击伤害': 2.7},
        {'等级': 85, '防御': 900, '属性抗性': {'火': 0.05}, '等级压制': True},
        {'属性增伤': {'火': 0.2}, '通用增伤': 0.1, '动作增伤': {'普攻': 0.15},
         '防御固定穿透': 50, '防御百分比穿透': 0.1, '克制倍率': 1.25}, 80)
    if round(normal['单次期望']) != 9969:
        err('常规伤害机制算例不一致：%s' % normal['单次期望'])
    overload = damage.expected_damage(
        {'名称': '机制算例', '通道': '超限', '印记数': 5, '元素': '火', '标签': ['超限']},
        {'攻击': 1850, '超限强度': 60, '超限会心率': 1},
        {'等级': 85, '防御': 900, '属性抗性': {'火': 0.05}, '等级压制': True, '破韧': True},
        {'属性增伤': {'火': 0.2}, '通用增伤': 0.1, '克制倍率': 1.25}, 80)
    if round(overload['单次期望']) != 11449:
        err('超限伤害机制算例不一致：%s' % overload['单次期望'])
    true = damage.expected_damage(
        {'通道': '真实', '倍率': 2, '主导属性': '攻击', '元素': '无'},
        {'攻击': 1000, '超限强度': 200},
        {'破韧': True, '非超限破韧易伤': 0.2}, {'部位倍率': 1.1})
    if abs(true['单次期望'] - 4158) > 1e-6:
        err('真实伤害通道计算不一致：%s' % true['单次期望'])
    static = damage.expected_damage(
        {'通道': '常规', '倍率': 1, '元素': '雷', '标签': ['星鸣技']},
        {'攻击': 1000, '雷属性伤害增幅': 0.36, '伤害增幅': 0.1,
         '星鸣技伤害增幅': 0.2})
    if abs(static['单次期望'] - 1768) > 1e-9:
        err('静态元素/通用/动作增伤未正确进入公式：%s' % static['单次期望'])
    if abs(damage.restraint_multiplier('火', ['木'], 0.15, 0.1) - 1.5) > 1e-9:
        err('顺克制的攻击方/受击方额外倍率未按加算处理')
    uplift = damage.compare({'总期望': 100}, {'总期望': 110})
    if abs(uplift['提升率'] - 0.1) > 1e-9:
        err('提升率计算错误')
    h = loadout.hero('末音', level=80, rank=7)
    soul = loadout.soulessence('厨房的秘密', level=80, rank=5, star=0)
    weapon = loadout.equipment('雷殛')
    built = loadout.build(h, [weapon], soul)
    expected_attack = h['等级成长']['攻击'] + h['临阶']['属性']['攻击'] + soul['基础属性']['攻击']
    if built['属性']['第一阶基础']['攻击'] != expected_attack:
        err('灵子基础攻击未进入第一阶')
    if built['局外面板'].get('雷属性伤害增幅') != 0.36:
        err('装备元素主属性未进入局外固定层')
    if built['待确认效果']['灵子被动'] is None:
        err('灵子条件被动未保留给运行时确认')


def check_support():
    import support
    import loadout
    from damage import CalcError
    healed = support.expected_healing(
        {'主导属性': '生命', '倍率': 0.2}, {'生命': 1000, '治疗加成': 0.2},
        {'受到治疗加成': 0.1})
    if abs(healed['单次期望'] - 260) > 1e-9:
        err('治疗公式计算错误：%s' % healed['单次期望'])
    healing_item = {'部位': '耳环', '套装': None, '词条': [],
                    '主属性': [{'名称': '治疗加成%', '百分比': True, '值': 0.2}]}
    healing_build = loadout.build(loadout.hero('米砂'), [healing_item])
    if healing_build['战斗面板'].get('治疗加成') != 0.2:
        err('装备治疗主属性未映射到治疗公式字段')
    panel, buffs, target, details = support.apply_effects([
        {'名称': '测试攻击', '层': '战斗百分比', '属性': '攻击', '数值': 0.2},
        {'名称': '测试雷伤', '层': '属性增伤', '属性': '雷', '数值': 0.15},
        {'名称': '测试易伤', '层': '通用减伤', '目标': '敌方', '数值': -0.1},
        {'名称': '测试减防', '层': '防御百分比', '目标': '敌方', '数值': -0.2}],
        {'攻击': 1000}, target={'防御': 1000})
    if (panel['攻击'] != 1200 or buffs['属性增伤']['雷'] != 0.15
            or target['通用减伤'] != -0.1 or target['防御'] != 800):
        err('辅助效果未正确映射到面板/乘区')
    ledger = support.imprint_ledger([{'动作': '产出', '变化': {'雷': 6}},
                                     {'动作': '消耗', '变化': {'雷': -4}}])
    if ledger['最终']['雷'] != 1 or ledger['溢出']['雷'] != 1:
        err('印记上限或收支账本错误')
    try:
        support.imprint_ledger([{'元素': '雷', '数量': -1}])
    except CalcError:
        pass
    else:
        err('印记不足未被拒绝')


def check_poise():
    import poise
    from damage import CalcError
    nuo = poise.regular({'名称': '诺诺单段', '削韧倍率': 0.2083}, {'破韧值': 770},
                         buffs={'技能削韧增益': 0.2})
    if abs(nuo['单次期望'] - 192.4692) > 1e-6 or nuo['单次结算'] != 192:
        err('诺诺削韧机制算例不一致：%s' % nuo)
    xia = poise.regular({'名称': '夏儿重击', '削韧倍率': 1.4}, {'破韧值': 560})
    if xia['单次结算'] != 784:
        err('夏儿削韧机制算例不一致：%s' % xia)
    static_poise = poise.regular({'削韧倍率': 1}, {'破韧值': 100, '架势条破坏效率': 0.2})
    if static_poise['单次结算'] != 120:
        err('静态架势破坏效率未进入削韧公式')
    parry = poise.counter({'名称': '破坏反制', '职业比例': 0.1}, {'最大架势': 20000})
    if parry['单次结算'] != 2000 or parry['乘区']['等级压制'] != 1:
        err('反制独立削韧计算错误')
    try:
        poise.rotation([{'名称': '未知段', '削韧倍率': None}], {'破韧值': 770})
    except CalcError:
        pass
    else:
        err('未知破韧段未被拒绝')
    partial = poise.rotation([{'名称': '未知段', '削韧倍率': None}], {'破韧值': 770},
                             allow_partial=True)
    if partial['完整'] or len(partial['未知动作']) != 1:
        err('部分破韧结果未明确标记不完整')


def check_calculate():
    import calculate
    import damage
    import loadout

    def first_action(name):
        h = loadout.hero(name)
        for skill in h['技能']:
            for item in skill['数据']['倍率']:
                return {'名称': skill['名称'] + '（集成校验）', '通道': '常规',
                        '倍率': item['倍率'], '主导属性': item['主导属性'],
                        '元素': item['元素'] or '无', '标签': [item['标签']]}
        raise ValueError(name + ' 没有可用于集成校验的伤害倍率')

    for name in ('末音', '夏儿'):
        result = calculate.run({'角色': {'名称': name}, '动作': [first_action(name)]})
        if result['伤害']['总期望'] <= 0 or abs(sum(result['伤害']['元素占比'].values()) - 1) > 1e-9:
            err(name + ' 输出职业按需计算链路未通过')
    healed = calculate.run({'角色': {'名称': '米砂'},
                            '治疗动作': [{'名称': '蝶生之种（集成校验）',
                                          '主导属性': '生命', '倍率': 0.03}]})
    if healed['伤害']['治疗']['总期望'] <= 0:
        err('赋予职业治疗按需计算链路未通过')
    support_result = calculate.run({'角色': {'名称': '米蒂'},
                                    '辅助效果': [{'名称': '暴击增益（集成校验）', '层': '战斗固定',
                                                  '属性': '暴击率', '数值': 0.1}],
                                    '动作': [first_action('米蒂')]})
    if abs(support_result['战斗面板']['暴击率'] - 0.15) > 1e-9:
        err('增幅职业团队增益输入链路未通过')
    h = loadout.hero('诺诺')
    segment = next(seg for skill in h['技能'] for seg in skill['数据']['破韧']['段']
                   if seg['状态'] == 'verified')
    poise_result = calculate.run({'角色': {'名称': '诺诺'},
                                  '破韧动作': [{'名称': segment['标签'], '削韧倍率': segment['倍率'],
                                                '元素': '地'}]})
    if poise_result['破韧']['总期望'] <= 0 or not poise_result['破韧']['完整']:
        err('破坏职业破韧按需计算链路未通过')
    baseline_spec = {'角色': {'名称': '末音'}, '动作': [first_action('末音')]}
    candidate_spec = {'角色': {'名称': '末音'}, '战斗': {'百分比': {'攻击': 0.1}},
                      '动作': [first_action('末音')]}
    baseline = calculate.run(baseline_spec)
    candidate = calculate.run(candidate_spec)
    comparison = damage.compare(baseline['伤害'], candidate['伤害'])
    if abs(comparison['提升率'] - 0.1) > 1e-9:
        err('控制变量提升率集成校验未通过')
    direct = calculate.run({'面板': {'攻击': 1000}, '战斗': {'百分比': {'攻击': 0.2}},
                            '目标': {'防御': 0}, '动作': [{'倍率': 1}]})
    if direct['伤害']['总期望'] != 1200:
        err('直接面板输入未应用战斗内修正')
    standard = calculate.run({'面板': {'攻击': 1000}, '动作': [{'倍率': 1}]})
    if (standard['目标']['防御'] != 1150 or standard['目标']['最大架势'] != 20000
            or standard['目标']['等级'] != 100 or standard['目标']['等级压制']):
        err('默认标准首领木桩参数错误')
    if abs(standard['伤害']['总期望'] - 1000 * 1000 / 2150) > 1e-9:
        err('默认标准首领木桩未进入伤害公式')
    low = calculate.run({'面板': {'攻击': 1000}, '攻击方等级': 80, '动作': [{'倍率': 1}]})
    low_expected = 1000 * 900 / 2050
    if low['目标']['等级'] != 80 or abs(low['伤害']['总期望'] - low_expected) > 1e-9:
        err('标准首领木桩等级未跟随攻击方')
    no_auto = calculate.run({'面板': {'攻击': 1000}, '攻击方等级': 80,
                             '目标': {'等级': 100}, '动作': [{'倍率': 1}]})
    if abs(no_auto['伤害']['总期望'] - low_expected) > 1e-9:
        err('仅目标等级差不应自动开启等级压制')
    pressured = calculate.run({'面板': {'攻击': 1000}, '攻击方等级': 80,
                               '目标': {'等级': 100, '等级压制': True}, '动作': [{'倍率': 1}]})
    if abs(pressured['伤害']['总期望'] - low_expected * damage.level_pressure(80, 100, True)) > 1e-9:
        err('显式实战等级压制未生效')


def main():
    check_annotations()
    table = attr_table()
    heroes = check_heroes(table)
    equipment = check_equipment(table)
    soul = check_soul()
    pets = check_pet()

    check_global()
    check_cumulative(heroes)
    check_pet_annotations(pets)
    check_soul_annotations(soul)
    check_accessors()
    check_damage()
    check_support()
    check_poise()
    check_calculate()
    check_fresh()

    idx = load(os.path.join(DATA, '索引.json'))
    if idx['_条数'] != len(idx['条目']):
        err('索引条数不一致')
    keys = [x['key'] for x in idx['条目']]
    if len(keys) != len(set(keys)):
        err('索引 key 重复')
    for x in idx['条目']:
        if x.get('图标') and not exists(x['图标']):
            err('索引图标缺失: %s' % x['图标'])

    if ERRORS:
        print('FAIL %d' % len(ERRORS))
        for e in ERRORS[:40]:
            print(' -', e)
        if len(ERRORS) > 40:
            print(' ... 另有 %d 条' % (len(ERRORS) - 40))
        sys.exit(1)
    print('OK 角色 %d / 装备 %d / 灵子 %d / 奇波 %d / 索引 %d' % (
        len(heroes), len(equipment), len(soul), len(pets), idx['_条数']))


if __name__ == '__main__':
    main()
