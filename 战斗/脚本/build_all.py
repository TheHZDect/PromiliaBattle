# -*- coding: utf-8 -*-
"""一键重建战斗数据库并校验。

顺序：奇波角色战斗 → 角色 → 灵子 → 全局 → 装备 → 索引 → 校验。
奇波角色战斗数据由奇波管线提供；战斗管线显式调用其构建脚本。
技能图标是可选本地资源；需要时先运行 fetch_skill_icons.py 补齐。
"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
# 奇波角色战斗数据来自奇波管线，战斗管线显式调用它构建；其余步骤仍有先后依赖。
STEPS = ['build_hero.py', 'build_soulessence.py',
         'build_global.py', 'build_equipment.py', 'build_index.py']


def main():
    pet_build = os.path.join(ROOT, '奇波', '角色战斗', '脚本', 'build.py')
    print('== 奇波/角色战斗/脚本/build.py')
    r = subprocess.run([sys.executable, pet_build], cwd=ROOT)
    if r.returncode != 0:
        sys.exit(r.returncode)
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
