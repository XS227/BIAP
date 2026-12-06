#!/usr/bin/env python3
"""Add the confirmed researcher identifier to V11 HTML and CV print source."""
from pathlib import Path
import argparse
from bs4 import BeautifulSoup
URL='https://orcid.org/0000-0002-4733-2198'
ID=URL.rsplit('/',1)[1]
def link(s):
    a=s.new_tag('a',href=URL,attrs={'class':'orcid-link','rel':'me noopener','target':'_blank','aria-label':'ORCID: '+ID})
    b=s.new_tag('span',attrs={'class':'orcid-mark','aria-hidden':'true'});b.string='iD';a.append(b);a.append(' ORCID '+ID)
    return a
def patch(src):
    s=BeautifulSoup(src,'html.parser')
    assert 'dadashi-academic-v11' in src and not s.select('.orcid-link')
    for m in s.select('main'):
        m.select_one('.hero .actions').append(link(s))
        m.select_one('.editorial-publications .section-head > div').append(link(s))
    s.select('#profile-dialog .profile-panel')[1].append(link(s))
    style=s.new_tag('style');style.string='/* dadashi-orcid-v12 */ .orcid-link{display:inline-flex;align-items:center;gap:7px;flex-wrap:wrap;font-family:Nunito,Arial,sans-serif;font-size:12px;line-height:1.5;font-weight:700;color:#244b16!important;background:#fff!important;border:1px solid #dfe8d4;border-radius:12px;padding:8px 10px;text-decoration:none!important;direction:ltr;max-width:100%;margin-block:8px}.orcid-mark{display:inline-grid;place-items:center;background:#a6ce39;color:#172514;border-radius:50%;width:23px;height:23px;font-weight:800;font-size:13px;flex:none}.orcid-link:hover{border-color:#85b327}'
    s.head.append(style)
    assert len(s.select('a.orcid-link'))==5 and len(s.select('.paper'))==10
    return str(s)
def cv(src):
    s=BeautifulSoup(src,'html.parser');assert URL not in src
    p=s.new_tag('p');p['class']='sub';a=s.new_tag('a',href=URL);a.string='ORCID: '+ID;p.append(a)
    s.select_one('p.sub').insert_after(p)
    return str(s)
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('--input',type=Path,required=True);a.add_argument('--cv',type=Path,required=True);a.add_argument('--outdir',type=Path,required=True);x=a.parse_args()
    x.outdir.mkdir(parents=True,exist_ok=True)
    (x.outdir/'index.html').write_text(patch(x.input.read_text()))
    (x.outdir/'cv.html').write_text(cv(x.cv.read_text()))
    print('ORCID added to both languages, profile and CV')
