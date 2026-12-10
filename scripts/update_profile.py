#!/usr/bin/env python3
"""Generate a standalone SVG and clickable README links from public GitHub repositories."""
import argparse
import json
import os
import re
import unicodedata
from pathlib import Path
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen
from xml.sax.saxutils import escape
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
WIDTH = 1100
BG = '#26343f'
FG = '#edf2f5'
CORAL = '#ff8875'
GREEN = '#b6f477'
PURPLE = '#e2a2ee'
MUTED = '#a9bdcb'
FONT = 'DejaVu Sans Mono, Liberation Mono, Consolas, monospace'


def clean(value):
    return ' '.join(''.join(c if c.isprintable() and unicodedata.category(c) != 'Cs' else ' ' for c in str(value or '')).split())


def cell_width(c):
    return 0 if unicodedata.combining(c) else 2 if unicodedata.east_asian_width(c) in ('W','F') else 1


def clip(value, limit):
    s = clean(value)
    if sum(map(cell_width, s)) <= limit:
        return s
    out = ''
    n = 0
    for c in s:
        if n + cell_width(c) > limit - 3:
            break
        out += c
        n += cell_width(c)
    return out + '...'


def wrap(value, limit):
    remaining = clean(value)
    while remaining:
        n = 0
        end = 0
        for c in remaining:
            if n + cell_width(c) > limit:
                break
            n += cell_width(c)
            end += 1
        if end == len(remaining):
            yield remaining
            break
        split = remaining.rfind(' ', 0, end+1)
        end = split if split > 0 else end
        yield remaining[:end]
        remaining = remaining[end:].lstrip()


def fetch_repos(owner):
    headers = {'Accept': 'application/vnd.github+json', 'User-Agent': 'pktvoid-profile', 'X-GitHub-Api-Version': '2022-11-28'}
    token = os.environ.get('GITHUB_TOKEN')
    if token:
        headers['Authorization'] = 'Bearer ' + token
    result = []
    for page in range(1, 10001):
        query = urlencode(dict(type='owner', sort='pushed', direction='desc', per_page=100, page=page))
        url = f'https://api.github.com/users/{quote(owner, safe="")}/repos?{query}'
        with urlopen(Request(url, headers=headers), timeout=30) as response:
            batch = json.load(response)
        if not isinstance(batch, list):
            raise ValueError('Unexpected GitHub response')
        result.extend(batch)
        if len(batch) < 100:
            return result
    raise RuntimeError('Pagination limit exceeded')


def select_repos(repos, owner):
    return sorted((r for r in repos if r.get('owner', {}).get('login','').lower() == owner.lower()
                   and r.get('name','').lower() != owner.lower()
                   and r.get('name') and not any(r.get(k, False) for k in ('fork','private','archived','disabled'))),
                  key=lambda r: (r.get('pushed_at') or '', r['name'].lower()), reverse=True)


def render(repos, owner, initial=False):
    svg = []
    def text(x,y,value,color=FG,size=23,weight='normal'):
        svg.append(f'<text x="{x}" y="{y}" fill="{color}" font-size="{size}" font-weight="{weight}" xml:space="preserve">{escape(clean(value))}</text>')
    def prompt(y,command):
        text(32,y,'❯',PURPLE,25,'bold')
        text(59,y,command,GREEN,25)
    def rect(x,y,w,h,fill):
        svg.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{fill}"/>')
    prompt(42,'neofetch')
    # The ghost is a static path-only vector traced from the supplied image, not redrawn on each run.
    source = (ROOT / 'assets/ghost.svg').read_text(encoding='utf-8')
    ghost = source[source.index('>')+1:source.rindex('</svg>')]
    svg.append(f'<g transform="translate(55 66) scale(.66)">{ghost}</g>')
    x = 420
    text(x,85,owner+'@github-profile',CORAL,27,'bold')
    text(x,112,'-'*43,MUTED,24)
    info = [('Role','Independent Developer'),('Field','Network Software & Research'),('Focus','DPI Circumvention'),('Tools','Linux CLI Utilities'),('Routing','Traffic Redirection'),('VPN','Amnezia Integration'),('Research','Network Protocols'),('Style','Ghostty / Zsh'),('Projects','Awaiting sync' if initial else str(len(repos))+' public repositories'),('GitHub','github.com/'+owner)]
    for i,(label,value) in enumerate(info):
        y = 145 + i*27
        text(x,y,label+':',CORAL,24)
        text(x+145,y,value,FG,23)
    palette=['#626568','#ff8875','#b6f477','#f8f6ac','#a1d3f5','#ef94e9','#c9c4f6','#ededed','#919597','#ffb8ad','#d8fba9','#faf9cf','#cce6fa','#f6baf1','#e2e0fa','#ffffff']
    for i,c in enumerate(palette):
        rect(x+(i%8)*33,414+(i//8)*17,33,17,c)
    rect(32,465,WIDTH-64,1,'#435460')
    prompt(502,'gh repo list '+owner+' --source --no-archived')
    y=545
    if initial:
        text(58,y,'Waiting for first GitHub sync...',MUTED,23); y+=42
    elif not repos:
        text(58,y,'No public project repositories yet.',MUTED,23); y+=42
    else:
        for r in repos:
            name=clip(r['name'],69)
            text(58,y,'›',GREEN,23,'bold'); text(84,y,name,FG,25,'bold'); y+=29
            desc=clean(r.get('description'))
            if desc:
                # Wrap instead of silently cutting off normal descriptions.
                for line in wrap(desc,75):
                    text(84,y,line,MUTED,21); y+=26
            lang=clip(r.get('language') or 'Unknown language',25)
            date=clip((r.get('pushed_at') or '')[:10] or 'unknown',10)
            text(84,y,f'{lang}  |  stars: {int(r.get("stargazers_count",0))}  |  pushed: {date}',CORAL,20)
            y+=46
    text(32,y,'❯',PURPLE,25,'bold'); rect(59,y-18,12,22,GREEN)
    h=y+27
    return f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{h}" viewBox="0 0 {WIDTH} {h}" role="img" aria-label="PKTVOID terminal profile"><rect width="{WIDTH}" height="{h}" rx="12" fill="{BG}"/><g font-family="{FONT}">'+''.join(svg)+'</g></svg>\n'


def make_readme(repos,owner,initial=False):
    out = [
        '<!-- Generated by scripts/update_profile.py -->',
        '',
        f'# {owner}',
        '',
        'Independent developer working on **network software and research**.',
        '',
        '## Technical focus',
        '',
        '- **Protocols and packets** — protocol behavior and packet analysis.',
        '- **Traffic inspection** — deep packet inspection (DPI) and its impact on connectivity.',
        '- **Linux networking** — command-line tools and traffic routing.',
        '',
    ]
    if repos:
        out.extend(['## Public projects', ''])
        for r in repos:
            name=r['name']
            # GitHub repository names are restricted to ASCII letters, numbers, _, -, and .
            safe=quote(name,safe='')
            out.append(f'- [{name}](https://github.com/{quote(owner,safe="")}/{safe})')
        out.append('')
    out.extend([
        f'[Browse repositories](https://github.com/{quote(owner,safe="")}?tab=repositories)',
        '',
        '<details>',
        '<summary>Terminal profile</summary>',
        '',
        f'![Terminal-style overview of {owner}](terminal.svg)',
        '',
        '</details>',
    ])
    return '\n'.join(out)+'\n'


def main():
    parser=argparse.ArgumentParser()
    group=parser.add_mutually_exclusive_group()
    group.add_argument('--initial',action='store_true')
    group.add_argument('--fixture',type=Path)
    args=parser.parse_args()
    owner=os.environ.get('GITHUB_REPOSITORY_OWNER','pktvoid')
    if not re.fullmatch(r'[A-Za-z0-9-]{1,39}',owner):
        raise ValueError('Invalid GitHub owner')
    raw=[] if args.initial else (json.loads(args.fixture.read_text(encoding='utf-8')) if args.fixture else fetch_repos(owner))
    repos=select_repos(raw,owner)
    image=render(repos,owner,args.initial)
    ET.fromstring(image)
    readme=make_readme(repos,owner,args.initial)
    (ROOT/'terminal.svg').write_text(image,encoding='utf-8')
    (ROOT/'README.md').write_text(readme,encoding='utf-8')

if __name__=='__main__':
    main()
