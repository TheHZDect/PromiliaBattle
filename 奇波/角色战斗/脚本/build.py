# -*- coding: utf-8 -*-
"""重建奇波角色战斗数据：奇波.json → 因子.json，并执行本管线校验。"""
import build_factors
import build_pet
import check


def main():
    print('== build_pet.py')
    build_pet.main()
    print('== build_factors.py')
    build_factors.main()
    print('== check.py')
    check.main()


if __name__ == '__main__':
    main()
