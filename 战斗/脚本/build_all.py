# -*- coding: utf-8 -*-
"""一键重建战斗数据库并校验。

顺序：角色 -> 灵子 -> 奇波 -> 全局 -> 装备 -> 索引 -> 校验。
技能图标是可选本地资源；需要时先运行 fetch_skill_icons.py 补齐。
"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
# 顺序有硬依赖：build_global 要读 奇波.json 做因子子集断言，
# 而 build_equipment 要读 全局.json 取品级倍率与词条名单，故 全局 必须夹在两者之间。
STEPS = ['build_hero.py', 'build_soulessence.py', 'build_pet.py',
         'build_global.py', 'build_equipment.py', 'build_index.py']


def main():
    for s in STEPS:
        print('==', s)
        r = subprocess.run([sys.executable, os.path.join(HERE, s)], cwd=os.path.dirname(HERE))
        if r.returncode != 0:
            sys.exit(r.returncode)
    print('== check_db.py')
    sys.exit(subprocess.run([sys.executable, os.path.join(HERE, 'check_db.py')],
                            cwd=os.path.dirname(HERE)).returncode)


if __name__ == '__main__':
    main()
