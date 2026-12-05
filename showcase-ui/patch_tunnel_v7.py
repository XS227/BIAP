#!/usr/bin/env python3
"""Isolated showcase UI release. Does not touch app, agents, data, or API.
Supply the existing BIAP showcase HTML as the source for both sites.
Run on a copy first; --output is required. Optional --portrait is an existing
approved, privately deployed high-resolution image URL/path on the personal site.
"""
import argparse
import html
import re
from pathlib import Path
from html.parser import HTMLParser

MARKER = 'biap-tunnel-v7'
CSS = """
.bar{position:relative;display:flex;flex-wrap:nowrap;gap:12px;min-height:72px;justify-content:space-between}.bar .brand{margin-inline-end:auto;min-width:0}.bar .lang{flex-shrink:0}.bar .profile-open{flex-shrink:0}
.menu-toggle{display:grid;place-items:center;flex-shrink:0;width:42px;height:42px;border:1px solid #9aaff04d;border-radius:12px;background:linear-gradient(135deg,#0754ed28,#9845ff23);color:#d9e7ff;cursor:pointer}.menu-toggle svg{width:23px;height:23px;stroke:currentColor;fill:none;stroke-width:1.55;stroke-linecap:round}.menu-drawer{position:absolute;inset-block-start:calc(100% + 9px);inset-inline-end:var(--page-gutter);width:min(310px,calc(100vw - 2*var(--page-gutter)));max-height:calc(100dvh - 100px);overflow:auto;background:linear-gradient(145deg,#1d2845f8,#11182dfc);border:1px solid #9aaff047;border-radius:17px;padding:13px;box-shadow:0 20px 60px #0008;z-index:150}.menu-drawer[hidden],.menu-drawer .nav[hidden]{display:none!important}.menu-drawer .nav{display:flex;flex-direction:column;flex-wrap:nowrap;gap:3px;align-items:stretch;width:100%;margin:0;padding:0;order:initial;flex-basis:auto}.menu-drawer .nav a{display:block;padding:11px 15px;border-radius:10px;font-size:14px;font-weight:400;color:#dae6fa}.menu-drawer .nav a:hover,.menu-drawer .nav a:focus-visible{background:#56d5d416;color:#9ef5f0}.menu-caption{font-size:11px;color:#a8b7d4;padding:7px 15px 9px}
.foot{padding:21px 0;border-top:1px solid #9aaff02e;background:#080d1b}.foot .wrap{text-align:center;font-size:11px;font-weight:400;line-height:1.6;color:#a9b5ce}
@media(max-width:600px){.bar{gap:7px;min-height:64px}.bar .brand{font-size:15px;line-height:1.25}.bar .brand small{font-size:9px}.bar .brand-mark{width:32px;height:32px}.bar .lang button{padding:5px 7px;font-size:11px}.menu-toggle{width:36px;height:36px}.menu-toggle svg{width:20px;height:20px}}

/* biap-tunnel-v7 */
:root{--page-gutter:clamp(25px,5vw,68px)}
.wrap{box-sizing:border-box;width:100%;margin-inline:auto;padding-inline:var(--page-gutter)!important}
.tunnel-section{position:relative;height:220vh;min-height:1100px;background:#090e20;color:#eff4ff;margin:24px 0}
.tunnel-pin{position:sticky;top:var(--tunnel-top,72px);height:calc(100svh - var(--tunnel-top,72px));min-height:430px;overflow:hidden;isolation:isolate;background:radial-gradient(ellipse at 20% 50%,#18285a 0%,transparent 55%),radial-gradient(ellipse at 85% 55%,#2c1651 0%,transparent 50%),#080b19}
.tunnel-head{position:absolute;inset:5% var(--page-gutter) auto;z-index:5;text-align:center;pointer-events:none}
.tunnel-head h2{margin:8px 0;font-weight:300;font-size:clamp(25px,4vw,47px);color:#abf0ee}
.tunnel-head p{margin:5px 0;font-size:12px;color:#c2cce3}
.tunnel-stage{position:absolute;inset:23% 0 22%;overflow:hidden;direction:ltr}
.tunnel-card{position:absolute;left:0;top:0;width:clamp(105px,15vw,184px);height:clamp(69px,9vw,113px);box-sizing:border-box;padding:9px 11px;display:flex;flex-direction:column;justify-content:space-between;align-items:flex-start;gap:3px;overflow:hidden;border:1px solid #c9d6ff96;border-radius:12px;background:linear-gradient(145deg,#ffffff33,transparent 38%),linear-gradient(125deg,color-mix(in srgb,var(--c) 85%,#171a41),color-mix(in srgb,var(--c) 36%,#151937) 65%,#171d39);box-shadow:inset 0 1px 0 #ffffff90,0 6px 12px #0005;text-decoration:none;color:#f5fbff;transform-origin:center;backface-visibility:hidden;filter:none}
.tunnel-card small{font-size:8px;font-weight:400;line-height:1;letter-spacing:.08em;color:#e3eaff}
.tunnel-card strong{font-size:clamp(11px,1.2vw,15px);font-weight:500;line-height:1.15;color:#fff}
.tunnel-card svg{display:block;width:100%;height:44%;flex:1;min-height:0;max-height:48px;color:#effbff;filter:none}
.tunnel-card.is-selected{outline:2px solid #d3ffff;outline-offset:1px}
.tunnel-detail{position:absolute;inset:auto var(--page-gutter) 4%;z-index:7;text-align:center;max-width:680px;margin-inline:auto}
.tunnel-detail h3{margin:3px 0;font-weight:400;font-size:clamp(17px,2.4vw,24px);color:#a7f1ee}
.tunnel-detail p{margin:5px 0 10px;font-size:12px;color:#c3cee2;line-height:1.4}
.tunnel-nav{display:flex;align-items:center;justify-content:center;flex-wrap:wrap;gap:8px;font-size:12px}
.tunnel-nav button,.tunnel-nav a{background:#1b2743;color:#e9f4ff;border:1px solid #91aaf75a;border-radius:9px;text-decoration:none;padding:7px 10px;font:inherit;cursor:pointer}
.tunnel-nav button{min-width:36px;font-size:16px}
.tunnel-nav button:focus-visible,.tunnel-nav a:focus-visible,.tunnel-card:focus-visible{outline:2px solid #56d5d4;outline-offset:3px}
.tunnel-progress{height:2px;max-width:300px;width:65%;margin:8px auto;background:#ffffff25}
.tunnel-progress span{display:block;height:100%;background:linear-gradient(90deg,#0754ed,#56d5d4,#9845ff)}
.tunnel-card strong,.tunnel-card small{unicode-bidi:plaintext}
.profile-picture{max-width:340px!important;width:100%;height:auto;object-fit:contain;filter:none!important;image-rendering:auto;box-shadow:none!important}
@media(max-width:600px){:root{--page-gutter:clamp(23px,6.8vw,34px)}.tunnel-section{height:200vh;min-height:970px}.tunnel-head{top:4%}.tunnel-head h2{font-size:25px}.tunnel-head p{font-size:11px}.tunnel-stage{inset:21% 0 22%}.tunnel-detail{bottom:3%}.tunnel-detail p{font-size:11px}.tunnel-nav{gap:5px}.tunnel-nav a{padding:7px;font-size:11px}.tunnel-card{padding:6px;border-radius:9px}}
@media(prefers-reduced-motion:reduce){.tunnel-section{height:auto;min-height:0}.tunnel-pin{position:relative;top:0;height:auto;min-height:0;padding:24px var(--page-gutter)}.tunnel-head,.tunnel-detail{position:relative;inset:auto;margin:12px 0}.tunnel-stage{position:relative;inset:auto;display:grid;grid-template-columns:repeat(auto-fit,minmax(110px,1fr));gap:9px;overflow:visible}.tunnel-card{position:relative;left:auto!important;top:auto!important;width:100%;height:100px;transform:none!important;opacity:1!important;pointer-events:auto!important;visibility:visible!important}.tunnel-nav button,.tunnel-progress{display:none}}
"""
JS = r"""
(function(){
 const reduced=matchMedia('(prefers-reduced-motion: reduce)');
 const clamp=(v,a,b)=>Math.max(a,Math.min(b,v));
 const sections=[...document.querySelectorAll('.tunnel-section')];
 let pending=false;
 function update(){
  pending=false;
  const header=document.querySelector('header');
  const top=header?header.offsetHeight:0;
  document.documentElement.style.setProperty('--tunnel-top',top+'px');
  for(const el of sections){
   if(el.closest('[hidden]'))continue;
   const pin=el.querySelector('.tunnel-pin'),stage=el.querySelector('.tunnel-stage');
   const cards=[...stage.querySelectorAll('.tunnel-card')];
   if(!cards.length)continue;
   const travel=Math.max(1,el.offsetHeight-pin.offsetHeight);
   const p=clamp((top-el.getBoundingClientRect().top)/travel,0,1);
   const selected=Math.round(p*(cards.length-1)), w=stage.clientWidth,h=stage.clientHeight;
   const mobile=w<600, colPos=Math.floor(selected/3);
   const baseH=cards[0].offsetHeight,baseW=cards[0].offsetWidth;
   const cols=cards.length/3, q=mobile?.70:.77;
   const margin=mobile?12:Math.max(28,w*.05),gap=mobile?4:9;
   const weights=Array.from({length:cols},(_,i)=>Math.pow(q,i));
   const sum=weights.reduce((a,b)=>a+b,0);
   const nearW=Math.min((w-2*margin-gap*(cols-1))/sum,(h*.88/3)*baseW/baseH);
   const total=nearW*sum+gap*(cols-1);
   const offset=(w-total)/2;
   const slots=[];let edge=offset;
   weights.forEach(weight=>{const width=nearW*weight;slots.push({x:edge+width/2,scale:width/baseW});edge+=width+gap;});
   for(let i=0;i<cards.length;i++){
    const c=cards[i],col=Math.floor(i/3),row=i%3,slot=(col-colPos+cols)%cols,u=slot/(cols-1);
    const {x,scale}=slots[slot];
    const y=h*(.50-.12*Math.sin(Math.PI*u))+(row-1)*(baseH+5)*scale;
    const wrapped=c.dataset.slot!==undefined&&Math.abs(Number(c.dataset.slot)-slot)>2;
    c.style.transition=wrapped||reduced.matches?'none':'left 180ms ease-out, top 180ms ease-out, transform 180ms ease-out';
    c.dataset.slot=String(slot);
    c.style.left=x+'px';c.style.top=y+'px';
    c.style.transform='translate(-50%,-50%) rotateY('+(-16+12*u)+'deg) rotateZ('+(-4*Math.sin(Math.PI*u))+'deg) scale('+scale+')';
    c.style.zIndex=String(20-slot);
    c.style.opacity='1';
    c.style.visibility='visible';
    c.style.pointerEvents='auto';
    c.classList.toggle('is-selected',i===selected);
   }
   const a=cards[selected], detail=el.querySelector('.tunnel-detail');
   detail.querySelector('h3').textContent=a.dataset.title;
   detail.querySelector('p').textContent=a.dataset.desc;
   detail.querySelector('[data-open-module]').href=a.getAttribute('href');
   detail.querySelector('[data-tunnel-count]').textContent=String(selected+1).padStart(2,'0')+' / '+String(cards.length).padStart(2,'0');
   detail.querySelector('.tunnel-progress span').style.width=(p*100)+'%';
   el.dataset.active=selected;
  }
 }
 function schedule(){if(!pending){pending=true;requestAnimationFrame(update)}}
 for(const el of sections){
  function go(step){
   let active=Number(el.dataset.active||0);
   let count=el.querySelectorAll('.tunnel-card').length;
   const top=document.querySelector('header')?.offsetHeight||0;
   const travel=Math.max(1,el.offsetHeight-el.querySelector('.tunnel-pin').offsetHeight);
   window.scrollTo({top:window.scrollY+el.getBoundingClientRect().top-top+travel*clamp(active+step,0,count-1)/(count-1),behavior:reduced.matches?'auto':'smooth'});
  }
  el.querySelector('[data-tunnel-prev]').onclick=()=>go(-1);
  el.querySelector('[data-tunnel-next]').onclick=()=>go(1);
 }
 window.addEventListener('scroll',schedule,{passive:true});
 window.addEventListener('resize',schedule);
 new MutationObserver(schedule).observe(document.documentElement,{attributes:true,attributeFilter:['lang','dir']});
 schedule();
})();
"""

def cards_for(source, fa, personal):
    groups = re.findall(r'<section class="module-ribbon"[^>]*>.*?</section>', source, re.S)
    if len(groups) != 2:
        raise ValueError(f'Expected two source module galleries, got {len(groups)}')
    group = groups[int(fa)]
    cards = re.findall(r'<a\b[^>]*class="ribbon-card"[^>]*>.*?</a>', group, re.S)
    if len(cards) != 18 or any('<svg' not in a for a in cards):
        raise ValueError('All 18 source cards must have vector illustrations')
    result = []
    for a in cards:
        a = a.replace('class="ribbon-card"', 'class="tunnel-card"', 1)
        if personal:
            a = re.sub(r'href="(/[^"]*)"', r'href="https://biap.dadashi.no\1"', a, count=1)
        result.append(a)
    return ''.join(result)

def gallery(source, fa, personal):
    title = 'دنیای بیاب گلوبال' if fa else 'Explore BIAP Global'
    sub = '۱۸ ماژول پژوهشی · برای مشاهده اسکرول کنید' if fa else '18 research modules · scroll to explore'
    open_label = 'مشاهده ماژول' if fa else 'Explore module'
    all_label = 'همه ماژول‌ها' if fa else 'All modules'
    all_url = ('https://biap.dadashi.no/' if personal else '') + ('#fa-module-index' if fa else '#module-index')
    return (f'<section class="tunnel-section" aria-label="{title}"><div class="tunnel-pin">'
            f'<div class="tunnel-head"><h2>{title}</h2><p>{sub}</p></div>'
            f'<div class="tunnel-stage">{cards_for(source,fa,personal)}</div>'
            '<div class="tunnel-detail"><h3></h3><p></p><div class="tunnel-progress"><span></span></div>'
            '<div class="tunnel-nav"><button type="button" data-tunnel-prev aria-label="Previous / قبلی">‹</button>'
            '<span data-tunnel-count>01 / 18</span><button type="button" data-tunnel-next aria-label="Next / بعدی">›</button>'
            f'<a data-open-module href="https://biap.dadashi.no/global/">{open_label}</a><a href="{all_url}">{all_label}</a>'
            '</div></div></div></section>')


def compact_navigation(s):
    if 'id="site-menu"' in s:
        return s
    h=re.search(r'<header>.*?</header>',s,re.S)
    if not h:
        raise ValueError('Missing header')
    head=h.group(0)
    navs=re.findall(r'<nav\b[^>]*>.*?</nav>',head,re.S)
    if len(navs)!=2:
        raise ValueError('Expected two localized navs')
    for nav in navs:
        head=head.replace(nav,'',1)
    head=head.replace('</div></header>',"<button type=\"button\" class=\"menu-toggle\" aria-label=\"Menu\" aria-expanded=\"false\" aria-controls=\"site-menu\"><svg viewBox=\"0 0 24 24\" aria-hidden=\"true\"><path d=\"M4 6h16M4 12h16M4 18h16\"/></svg></button>"+'<div class="menu-drawer" id="site-menu" hidden><div class="menu-caption">Navigation</div>'+''.join(navs)+'</div></div></header>',1)
    if 'id="site-menu"' not in head:
        raise ValueError('Unable to insert hamburger menu')
    s=s[:h.start()]+head+s[h.end():]
    return s.replace('</body>','<script>'+"(function(){const b=document.querySelector('.menu-toggle'),d=document.getElementById('site-menu');function sync(){let fa=document.documentElement.lang==='fa';b.setAttribute('aria-label',fa?'منو':'Menu');d.querySelector('.menu-caption').textContent=fa?'فهرست':'Navigation'}function state(open,focus){b.setAttribute('aria-expanded',String(open));d.hidden=!open;b.querySelector('path').setAttribute('d',open?'M6 6l12 12M18 6L6 18':'M4 6h16M4 12h16M4 18h16');if(open&&focus)d.querySelector('.nav:not([hidden]) a')?.focus();if(!open&&focus)b.focus()}b.addEventListener('click',()=>state(d.hidden,true));document.addEventListener('click',e=>{if(!d.hidden&&!d.contains(e.target)&&!b.contains(e.target))state(false,false)});d.addEventListener('click',e=>{if(e.target.closest('a'))state(false,false)});document.addEventListener('keydown',e=>{if(e.key==='Escape'&&!d.hidden){e.preventDefault();state(false,true)}});new MutationObserver(sync).observe(document.documentElement,{attributes:true,attributeFilter:['lang']});sync()})();"+'</script></body>',1)

def patch(s, source, personal, portrait=None):
    if MARKER in s:
        raise ValueError('Already patched; use the pre-v7 backup for repeatable builds')
    old = 'motion-story' if personal else 'module-ribbon'
    count = 0
    def replacement(match):
        nonlocal count
        out = gallery(source, bool(count), personal)
        count += 1
        return out
    s = re.sub(r'<section class="'+old+r'"[^>]*>.*?</section>', replacement, s, flags=re.S)
    if count != 2:
        raise ValueError(f'Expected two {old} sections, found {count}')
    # Remove obsolete globe and old gallery scripts, not language/API scripts.
    s = re.sub(r'<script\b[^>]*>.*?</script>', lambda m: '' if ('function point(lat,lon)' in m.group() or 'let rows=[...document.querySelectorAll(\'.module-ribbon\')]' in m.group()) else m.group(), s, flags=re.S)
    if personal:
        s,n = re.subn(r'<div class="profile-panel"><h3 data-p-en="Profile settings".*?</div>', '',s,flags=re.S)
        if n!=1:
            raise ValueError('Profile settings block not found exactly once')
        if portrait:
            if not portrait.startswith('/') or portrait.startswith('//') or any(c in portrait for c in '"<>'):
                raise ValueError('Portrait must be a same-site absolute path')
            s,n = re.subn(r'(<img class="profile-picture" src=")[^"]+(")',lambda m:m.group(1)+html.escape(portrait,quote=True)+m.group(2),s)
            if n!=1:
                raise ValueError('Profile image not found')
            s=re.sub(r'(<img class="profile-picture"[^>]+)width="280" height="359"',r'\g<1>width="680" height="871"',s)
    s=compact_navigation(s)
    if not personal:
        foot=iter(['© 2026 BIAP · Research only — not investment advice.','© ۲۰۲۶ بیاب · صرفاً پژوهش؛ نه توصیه سرمایه‌گذاری.'])
        s,n=re.subn(r'<footer class="foot">.*?</footer>',lambda m:'<footer class="foot"><div class="wrap">'+next(foot)+'</div></footer>',s,flags=re.S)
        if n!=2:
            raise ValueError('Expected two localized footers')
    s=s.replace('</head>','<style>'+CSS+'</style></head>',1)
    s=s.replace('</body>','<script>'+JS+'</script></body>',1)
    HTMLParser().feed(s)
    assert s.count('class="tunnel-card"')==36
    assert '<canvas class="motion-canvas"' not in s
    assert 'function point(lat,lon)' not in s
    assert 'data-p-en="Profile settings"' not in s
    return s

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--site',choices=['biap','personal'],required=True)
    ap.add_argument('--input',type=Path,required=True)
    ap.add_argument('--biap-source',type=Path,required=True)
    ap.add_argument('--output',type=Path,required=True)
    ap.add_argument('--portrait',help='Optional same-site path for an approved high-resolution portrait; image not included in public repository')
    a=ap.parse_args()
    if a.input.resolve()==a.output.resolve():
        ap.error('Use a separate output path; back up before deploying')
    result=patch(a.input.read_text(),a.biap_source.read_text(),a.site=='personal',a.portrait)
    a.output.write_text(result)
    print(f'{a.site}: 36 bilingual vector cards; globe removed; output {a.output}')

if __name__=='__main__':
    main()
