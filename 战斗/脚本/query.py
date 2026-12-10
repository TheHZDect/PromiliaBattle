# -*- coding: utf-8 -*-
"""战斗准备层统一查询入口。

用法：
    python 战斗/脚本/query.py search 末音
    python 战斗/脚本/query.py professions
    python 战斗/脚本/query.py candidates 装备 --slot 耳环 --stat 雷属性伤害增幅
    python 战斗/脚本/query.py candidates 奇波 --element 雷 --buff 雷印
    python 战斗/脚本/query.py hero 末音 --level 80 --rank 12
    python 战斗/脚本/query.py equipment 雷殛 --level 15 --star 5 --quality 5
    python 战斗/脚本/query.py soul 厨房的秘密 --level 80 --rank 5 --star 0
    python 战斗/脚本/query.py pet 电锯螳 --level 80 --pulse 5

省略 search 时保留旧用法：python 战斗/脚本/query.py 末音。
"""
import argparse
import json
import sys

import loadout


def json_object(text):
    if not text:
        return None
    value = json.loads(text)
    if not isinstance(value, dict):
        raise ValueError('必须是 JSON 对象')
    return value


def parser():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest='command', required=True)
    q = sub.add_parser('search')
    q.add_argument('text')
    sub.add_parser('professions')
    q = sub.add_parser('candidates')
    q.add_argument('kind', choices=['角色', '装备', '灵子', '奇波'])
    q.add_argument('--slot')
    q.add_argument('--stat')
    q.add_argument('--profession')
    q.add_argument('--buff', help='仅奇波：按增益分类或子类筛选，如 雷印、团队雷属性增伤')
    q.add_argument('--element')
    q.add_argument('--rarity')
    q = sub.add_parser('hero')
    q.add_argument('ref')
    q.add_argument('--level', type=int, default=100)
    q.add_argument('--rank', type=int)
    q.add_argument('--grade', type=int, default=0)
    q.add_argument('--favorability', type=int, default=0)
    q.add_argument('--skill-bonuses', type=json_object)
    q.add_argument('--skill-overrides', type=json_object)
    q.add_argument('--skill')
    q = sub.add_parser('equipment')
    q.add_argument('ref')
    q.add_argument('--level', type=int)
    q.add_argument('--star', type=int)
    q.add_argument('--quality', type=int, default=5)
    q = sub.add_parser('soul')
    q.add_argument('ref')
    q.add_argument('--level', type=int, default=100)
    q.add_argument('--rank', type=int)
    q.add_argument('--star', type=int, help='默认五星0星、四星满星；显式指定时优先')
    q = sub.add_parser('pet')
    q.add_argument('ref')
    q.add_argument('--level', type=int, default=100)
    q.add_argument('--pulse', type=int)
    return p


def main():
    argv = sys.argv[1:]
    commands = {'search', 'professions', 'candidates', 'hero', 'equipment', 'soul', 'pet', '-h', '--help'}
    if argv and argv[0] not in commands:
        argv = ['search'] + argv
    args = parser().parse_args(argv)
    try:
        if args.command == 'search':
            result = loadout.search(args.text)
        elif args.command == 'professions':
            result = loadout.professions()
        elif args.command == 'candidates':
            result = loadout.candidates(args.kind, args.slot, args.stat,
                                        args.profession, args.element, args.rarity, args.buff)
        elif args.command == 'hero':
            result = loadout.hero(args.ref, args.level, args.rank, args.grade,
                                  args.favorability, args.skill_bonuses, args.skill_overrides)
            if args.skill:
                result['技能'] = [x for x in result['技能'] if x['名称'] == args.skill]
                if not result['技能']:
                    raise loadout.DataError('找不到技能：' + args.skill)
        elif args.command == 'equipment':
            result = loadout.equipment(args.ref, args.level, args.star, args.quality)
        elif args.command == 'soul':
            result = loadout.soulessence(args.ref, args.level, args.rank, args.star)
        else:
            result = loadout.pet(args.ref, args.level, args.pulse)
    except (loadout.DataError, ValueError) as exc:
        print('ERROR:', exc, file=sys.stderr)
        raise SystemExit(2)
    print(json.dumps(result, ensure_ascii=False, indent=1))


if __name__ == '__main__':
    main()
