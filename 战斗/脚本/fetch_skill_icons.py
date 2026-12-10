# -*- coding: utf-8 -*-
"""下载 wiki/hero/details 中缺失的技能图标到 wiki/hero/skill_icons/。

图标来自 promilia.wiki 的 /media/cbt3/ 资源，文件名即 URL 基名。
已有文件跳过；无 image 字段的技能忽略。
"""
import glob
import os
import subprocess

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DETAILS = os.path.join(ROOT, 'wiki', 'hero', 'details')
OUT = os.path.join(ROOT, 'wiki', 'hero', 'skill_icons')
BASE = 'https://promilia.wiki'

import json


def main():
    os.makedirs(OUT, exist_ok=True)
    urls = set()
    for f in glob.glob(os.path.join(DETAILS, '*.json')):
        d = json.load(open(f, encoding='utf-8'))
        for s in d.get('skills', []):
            u = (s.get('image') or {}).get('url')
            if u:
                urls.add(u)
    done = skipped = 0
    for u in sorted(urls):
        name = os.path.basename(u)
        dst = os.path.join(OUT, name)
        if os.path.exists(dst) and os.path.getsize(dst) > 0:
            skipped += 1
            continue
        req = BASE + u
        tmp = dst + '.part'
        r = subprocess.run(['curl', '-sS', '--fail', '--retry', '3', '--retry-delay', '2',
                            '--max-time', '60', '-A', 'Mozilla/5.0', '-o', tmp, req])
        if r.returncode != 0:
            print('failed', name, r.returncode)
            if os.path.exists(tmp):
                os.remove(tmp)
            continue
        os.replace(tmp, dst)
        done += 1
        print('saved', name)
    print('done %d, skipped %d, total %d' % (done, skipped, len(urls)))


if __name__ == '__main__':
    main()
