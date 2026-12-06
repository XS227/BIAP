#!/usr/bin/env python3
"""Build a bilingual editorial redesign from the deployed personal site V7.
Uses existing profile content, links and approved portrait. Imports only the
public BIAP brand mark and its existing illustrative module SVGs. No personal
site content, photos, financial data, or credentials are stored in this repo.
"""
import argparse
import html
import re
from pathlib import Path
from html.parser import HTMLParser

MARKER = 'dadashi-editorial-v8'

CSS = r"""
/* dadashi-editorial-v8 */
:root{--surface:#090c17;--panel:#12192c;--brand-blue:#0754ed;--brand-aqua:#56d5d4;--brand-purple:#9845ff;--gutter:clamp(20px,4vw,60px);--shell:1320px}
html{scroll-padding-top:96px}body{background:radial-gradient(ellipse at 90% 4%,#181331 0,transparent 36%),#090c17;color:#eef3fd;font-family:Manrope,system-ui,sans-serif;font-weight:400}
header{background:#090c17ee;border-bottom:1px solid #d5e0ff14;z-index:200;backdrop-filter:blur(16px)}header .wrap{max-width:var(--shell);padding-inline:var(--gutter)!important}.bar .brand{font-family:Outfit,Manrope,sans-serif;font-weight:400;letter-spacing:-.02em;color:#e8efff}.bar .brand small{font-weight:400;color:#aab8d2}.menu-toggle{border-radius:50%;background:#1b2234;border-color:#aab7db3d}.profile-open{border-radius:30px}
main{width:100%;padding-block-start:18px}.editorial-shell{width:100%;max-width:var(--shell);padding-inline:var(--gutter);margin-inline:auto}
.hero.editorial-hero{position:relative;isolation:isolate;overflow:hidden;border:1px solid #c8d8ff88;border-radius:32px;padding:0;background:#f3f8ff;color:#122141;box-shadow:0 12px 55px #0004}
.editorial-hero .hero-grid{position:relative;display:grid;grid-template-columns:minmax(0,1.22fr) minmax(0,.78fr);gap:clamp(12px,3vw,48px);align-items:center;width:100%;max-width:none;padding:clamp(30px,5.5vw,82px)!important;min-height:clamp(410px,40vw,590px);z-index:2}
.editorial-hero .hero-grid>div:first-child{min-width:0}.editorial-hero .kicker{color:#334d8d;font-size:12px;line-height:1.55;letter-spacing:.11em;font-weight:500;max-width:550px}.editorial-hero h1{font-family:Outfit,Manrope,sans-serif;font-weight:300;font-size:clamp(42px,6.3vw,88px);line-height:1.02;letter-spacing:-.055em;color:#101c38;background:none;-webkit-text-fill-color:currentColor;margin:22px 0 20px}
.editorial-hero p{font-size:clamp(15px,1.4vw,19px);color:#384c67;line-height:1.75;max-width:630px}
.editorial-hero .actions{margin-top:24px;gap:8px}.editorial-hero .btn{font-weight:500;font-size:13px;border-radius:100px;padding:11px 18px;min-height:44px}.editorial-hero .btn.primary{background:#112347;border-color:#112347;color:white;box-shadow:0 5px 20px #2540b62c}.editorial-hero .btn.secondary{background:#ffffffa8;color:#213764;border-color:#8096ba99}
.editorial-hero .metrics{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px;margin-top:30px;max-width:520px}.editorial-hero .metrics div{background:#ffffff83;border:1px solid #6381bf29;border-radius:15px;padding:12px}.editorial-hero .metrics strong{color:#233b75;font-family:Outfit,Manrope,sans-serif;font-size:clamp(22px,3vw,35px);font-weight:400}.editorial-hero .metrics small{color:#4b5b79;font-size:11px;line-height:1.4;display:block}
.hero-aurora{position:absolute;inset:0;pointer-events:none;overflow:hidden;z-index:-1;background:radial-gradient(ellipse at 86% 22%,#79def2c7,transparent 42%),radial-gradient(ellipse at 72% 54%,#b5a2ffb3,transparent 44%),radial-gradient(ellipse at 48% 0%,#a7c7ffbf,transparent 42%),#f4f8ff}.hero-aurora::after{content:"";position:absolute;inset:-20%;background:conic-gradient(from 220deg at 76% 45%,transparent 0deg,#c7e9ff82 45deg,#a591f247 85deg,transparent 145deg);animation:aurora-drift 15s ease-in-out infinite alternate}
@keyframes aurora-drift{from{transform:translate(-3%,-2%) rotate(-7deg)}to{transform:translate(4%,2%) rotate(9deg)}}
.hero-art{position:relative;min-width:0;aspect-ratio:1/1;display:grid;place-items:center;isolation:isolate}.hero-art svg{width:100%;height:auto;overflow:visible}.hero-art .orbit-core{animation:core-float 6s ease-in-out infinite;transform-origin:50% 50%}@keyframes core-float{0%,100%{transform:translateY(0)}50%{transform:translateY(-8px)}}
.section.wrap.editorial-section{width:100%;max-width:var(--shell);padding:0 var(--gutter)!important;margin:24px auto;scroll-margin-top:92px}
.editorial-frame{position:relative;isolation:isolate;border:1px solid #b6c8f024;border-radius:29px;overflow:hidden;padding:clamp(20px,3.8vw,48px);background:#101627}
.editorial-section .section-head{display:grid;grid-template-columns:1fr auto;align-items:end;gap:20px;margin-bottom:24px}.section-head .section-number{display:inline-flex;align-items:center;gap:8px;font-family:Outfit,Manrope,sans-serif;font-size:11px;font-weight:500;letter-spacing:.16em;color:#9be5e4;margin-bottom:10px}.section-head .section-number::before{content:"";width:20px;height:2px;background:linear-gradient(90deg,#56d5d4,#9845ff)}.editorial-section h2{color:#eef2ff;font-family:Outfit,Manrope,sans-serif;font-size:clamp(27px,3.3vw,47px);font-weight:400;letter-spacing:-.035em;line-height:1.14;margin:0 0 9px}.editorial-section .lead{color:#afbed7;font-size:15px;line-height:1.65;margin:0;max-width:700px}
.editorial-section .grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:14px}.editorial-section .card{position:relative;display:flex;flex-direction:column;min-width:0;padding:0;overflow:hidden;isolation:isolate;border-radius:21px;border:1px solid #c3d6fd2b;background:#1a2338;box-shadow:none;transition:transform .35s ease,border-color .35s ease,box-shadow .35s ease}.editorial-section .card-body{padding:20px 22px 23px}.editorial-section .card h3{margin:0 0 9px;font-size:clamp(17px,1.5vw,22px);font-weight:500;line-height:1.4;color:#eef3ff;overflow-wrap:anywhere;letter-spacing:-.012em}.editorial-section .card p{font-size:14px;color:#c5d0e3;line-height:1.7;margin:0;overflow-wrap:anywhere}.editorial-section .card-art{position:relative;display:grid;place-items:center;height:clamp(126px,15vw,190px);overflow:hidden;background:radial-gradient(ellipse at 20% 5%,var(--art-a),transparent 80%),radial-gradient(ellipse at 90% 90%,var(--art-b),transparent 80%),#edf4ff;color:#173263}.editorial-section .card-art svg{width:72%;height:78%;max-width:260px;overflow:visible}.editorial-section .card-art::after{content:"";position:absolute;inset:0;background:linear-gradient(130deg,#ffffff33,transparent 46%);pointer-events:none}.art-aqua{--art-a:#9eece8;--art-b:#c7e9ff}.art-blue{--art-a:#9ebcff;--art-b:#dfd3ff}.art-violet{--art-a:#d9b8ff;--art-b:#a8cbff}.art-ink{--art-a:#38569a;--art-b:#7552ac}.editorial-section .art-ink.card-art{background:radial-gradient(ellipse at 20% 5%,#315fbb,transparent 80%),radial-gradient(ellipse at 90% 90%,#742bb0,transparent 80%),#111b36;color:#e2f5ff}
.editorial-section .card-art .biap-symbol{width:68%;height:60%;max-width:220px;color:inherit}.editorial-section .card-index{position:absolute;inset:12px auto auto 15px;color:inherit;font-family:Outfit,Manrope,sans-serif;font-size:10px;letter-spacing:.1em;opacity:.7}.editorial-section .card h3 a{color:inherit}
@media(hover:hover) and (prefers-reduced-motion:no-preference){.editorial-section .card:hover{transform:translateY(-4px);border-color:#95b9ff91;box-shadow:0 14px 35px #0003}.editorial-section .card:hover .card-art svg{transform:translateY(-3px)}.card-art svg{transition:transform .4s ease}}
/* The research panel is a premium product feature, not a fictional dashboard. */
.editorial-research .editorial-frame{background:radial-gradient(ellipse at 88% 12%,#252250 0%,transparent 56%),#101627}
.editorial-research .feature{position:relative;display:grid;grid-template-columns:minmax(0,1fr) minmax(0,.93fr);align-items:center;gap:clamp(18px,3vw,38px);padding:clamp(22px,3.3vw,42px);border-radius:25px;border:1px solid #b1c8ff55;background:radial-gradient(ellipse at 85% 40%,#0754ed60,transparent 65%),radial-gradient(ellipse at 5% 90%,#9845ff4d,transparent 65%),#0b142d;color:#eef4ff;overflow:hidden;margin:0 0 17px}
.editorial-research .feature h3{font-size:clamp(25px,3vw,43px);font-family:Outfit,Manrope,sans-serif;font-weight:300;line-height:1.15;color:#f1f5ff}.editorial-research .feature p{font-size:15px;color:#c6d5f1;line-height:1.65}.editorial-research .feature .btn{font-size:12px;color:#e8f4ff;background:#ffffff0b;border-color:#a4bcf76a;border-radius:100px;font-weight:500}.editorial-research .feature .btn:first-child{background:#c9f5f1;color:#10294a;border-color:#c9f5f1}
.biap-brand-art{position:relative;min-width:0;min-height:240px;display:grid;place-items:center;direction:ltr;isolation:isolate}.biap-brand-art::before{content:"";position:absolute;width:74%;aspect-ratio:1;border:1px solid #b1c3ff30;border-radius:50%;box-shadow:0 0 0 25px #9fb7ff0b,0 0 0 50px #9fb7ff08;z-index:-1}.biap-logo-jewel{width:clamp(78px,11vw,155px);aspect-ratio:1;border-radius:28%;padding:10%;box-sizing:content-box;background:linear-gradient(125deg,#d764f4,#073ce0 45%,#00cdd9);box-shadow:inset 0 2px 3px #ffffff95,0 16px 55px #0007,0 0 35px #1c6bff55;display:grid;place-items:center}.biap-logo-jewel img{width:100%;height:100%;object-fit:contain;display:block;border-radius:25%}
.biap-art-tile{position:absolute;width:clamp(60px,8vw,110px);height:clamp(44px,6vw,75px);display:grid;place-items:center;border:1px solid #c5d9ff72;border-radius:13px;background:linear-gradient(135deg,#5887ed72,#22284f);box-shadow:inset 0 1px 0 #ffffff60,0 8px 18px #0004;color:#ebf9ff;transform:rotate(var(--tilt));animation:tile-hover 6s ease-in-out infinite;animation-delay:var(--delay)}.biap-art-tile svg{width:80%;height:64%}.biap-art-tile:nth-of-type(2){inset:8% auto auto 0;--tilt:-12deg;--delay:-1s}.biap-art-tile:nth-of-type(3){inset:7% 0 auto auto;--tilt:9deg;--delay:-2s;background:linear-gradient(130deg,#4bc4c582,#173853)}.biap-art-tile:nth-of-type(4){inset:auto 2% 5% auto;--tilt:12deg;--delay:-3s;background:linear-gradient(130deg,#9845ff88,#272044)}.biap-art-tile:nth-of-type(5){inset:auto auto 5% 2%;--tilt:-7deg;--delay:-4s}@keyframes tile-hover{0%,100%{transform:translateY(0) rotate(var(--tilt))}50%{transform:translateY(-7px) rotate(var(--tilt))}}
/* Each subject has its own editorial treatment. */
.editorial-education .editorial-frame{background:linear-gradient(145deg,#f5f9ff,#e6eeff 62%,#e0f6f7);border-color:#dbe4fa}.editorial-education h2,.editorial-education .card h3{color:#172944}.editorial-education .lead,.editorial-education .card p{color:#435675}.editorial-education .section-number{color:#36558b}.editorial-education .card{background:#ffffff9c;border-color:#809ac339;box-shadow:0 5px 18px #2c436e0a}.editorial-education .card-art{height:115px;justify-items:start;padding-inline:24px}.editorial-education .card-art svg{width:94px;height:70px}.editorial-education .card-index{inset:14px 17px auto auto;font-size:12px}.editorial-education .card-body{padding-top:18px}
.editorial-experience .editorial-frame{background:radial-gradient(ellipse at 0% 100%,#1d3552,transparent 65%),#101a2d}.editorial-experience .grid{grid-template-columns:repeat(3,minmax(0,1fr))}.editorial-experience .card-art{height:160px}.editorial-experience .card:nth-child(2){background:#1d2945}
.editorial-publications .editorial-frame{background:#f3f5fa;border-color:#e2e8f4}.editorial-publications h2,.editorial-publications .card h3{color:#172944}.editorial-publications .lead,.editorial-publications .card p{color:#4a5b74}.editorial-publications .section-number{color:#435e93}.editorial-publications .grid{grid-template-columns:repeat(3,minmax(0,1fr));gap:13px}.editorial-publications .card{background:white;border-color:#dce4f0;border-radius:17px}.editorial-publications .card-art{height:130px}.editorial-publications .card-art svg{height:100px;max-width:160px}.editorial-publications .card h3{font-size:16px;line-height:1.45}.editorial-publications .card p{font-size:12.5px;line-height:1.6}.editorial-publications .card-body{padding:18px}.editorial-publications .card:nth-child(n+4) .card-art{height:64px;justify-items:start;padding-inline:18px}.editorial-publications .card:nth-child(n+4) .card-art svg{width:56px;height:44px}.editorial-publications .card:nth-child(n+4) .card-index{inset:14px 14px auto auto}
.editorial-skills .editorial-frame{background:radial-gradient(ellipse at 90% 0%,#33234b,transparent 60%),#151c30}.editorial-skills .grid{grid-template-columns:repeat(3,minmax(0,1fr))}.editorial-skills .card-art{height:140px}
.editorial-contact .editorial-frame{background:radial-gradient(ellipse at 85% 5%,#a8e8eea0,transparent 50%),linear-gradient(145deg,#f2f7ff,#ebe4ff);border-color:#d8e2f8}.editorial-contact h2,.editorial-contact .card h3{color:#172944}.editorial-contact .lead,.editorial-contact .card p{color:#455675}.editorial-contact .section-number{color:#3b5f92}.editorial-contact .card{background:#ffffffb3;border-color:#8199c53d}.editorial-contact .card-art{height:92px;justify-items:start;padding-inline:22px}.editorial-contact .card-art svg{width:90px;height:65px}.editorial-contact .card-index{inset:13px 15px auto auto}.editorial-contact .card .btn{border-radius:100px;background:#142b50;color:white;border:1px solid #142b50;font-weight:500;font-size:12px}
.tunnel-section{max-width:calc(var(--shell) - 2*var(--gutter));width:calc(100% - 2*var(--gutter));margin:24px auto;background:transparent}.tunnel-pin{border:1px solid #b6c8f02b;border-radius:29px;box-shadow:0 8px 30px #0003}.tunnel-head h2{font-weight:400;letter-spacing:-.025em}.tunnel-detail h3{color:#b6f3ef}.tunnel-stage{inset-inline:6px}
.foot{margin-top:30px;background:transparent;border-color:#b6c8f024}.foot .wrap{font-size:11px;color:#aab6cb;text-align:center}.profile-dialog .profile-picture{max-width:340px!important}
[dir=rtl] .editorial-hero h1,[dir=rtl] .editorial-section h2,[dir=rtl] .editorial-section h3,[dir=rtl] .tunnel-head h2{font-family:Vazirmatn,Tahoma,sans-serif;letter-spacing:0;line-height:1.48;font-weight:400}[dir=rtl] .editorial-hero .kicker,[dir=rtl] .section-number{letter-spacing:0}[dir=rtl] .editorial-hero .metrics strong{font-family:Vazirmatn,Tahoma,sans-serif}
@media(max-width:900px){.editorial-hero .hero-grid{grid-template-columns:1fr 0.65fr;gap:18px}.editorial-experience .grid,.editorial-skills .grid,.editorial-publications .grid{grid-template-columns:repeat(2,minmax(0,1fr))}.editorial-research .feature{grid-template-columns:minmax(0,1fr) minmax(0,.8fr)}}
@media(max-width:600px){:root{--gutter:18px}main{padding-block-start:12px}.hero.editorial-hero{border-radius:24px}.editorial-hero .hero-grid{grid-template-columns:1fr;padding:26px 23px 20px!important;gap:14px;min-height:0}.editorial-hero h1{font-size:clamp(38px,10vw,52px);margin:15px 0 10px}.editorial-hero p{font-size:15px}.editorial-hero .actions .btn{padding:10px 12px;font-size:12px;flex-grow:1}.editorial-hero .metrics{gap:7px;margin-top:20px}.editorial-hero .metrics div{padding:9px 7px}.editorial-hero .metrics small{font-size:10px}.hero-art{max-width:235px;max-height:200px;margin:auto;width:100%;aspect-ratio:1.2}.hero-art svg{height:100%;max-height:200px}.editorial-frame{padding:18px;border-radius:23px}.editorial-section .section-head{margin-bottom:17px}.editorial-section .section-head h2{font-size:28px}.editorial-section .lead{font-size:13px}.editorial-section .grid,.editorial-research .feature{grid-template-columns:minmax(0,1fr)}.editorial-section .card-art{height:140px}.editorial-section .card-body{padding:18px}.editorial-section .card h3{font-size:19px}.editorial-section .card p{font-size:14px}.editorial-research .feature{padding:20px;gap:15px}.biap-brand-art{min-height:195px}.biap-logo-jewel{width:95px;padding:17px}.editorial-education .card-art{height:95px}.editorial-publications .card-art{height:110px}.editorial-publications .card h3{font-size:17px}.editorial-publications .card:nth-child(n+4) .card-art{height:62px}.editorial-contact .card-art{height:85px}.tunnel-pin{border-radius:23px}.tunnel-head{inset-inline:14px}.tunnel-detail{inset-inline:12px}.tunnel-head h2{font-size:25px}.tunnel-stage{inset-inline:0}.tunnel-nav{font-size:11px}.tunnel-nav a{padding:6px}.tunnel-detail p{font-size:12px}}
@media(max-width:370px){:root{--gutter:14px}.editorial-frame{padding:14px}.editorial-hero .hero-grid{padding:21px 17px!important}.editorial-hero .metrics div{padding:8px 5px}.editorial-hero .metrics small{font-size:9px}}
@media(prefers-reduced-motion:reduce){.hero-aurora::after,.hero-art .orbit-core,.biap-art-tile{animation:none!important}.editorial-section .card,.editorial-section .card-art svg{transition:none!important}}
"""

def svg(body, view='0 0 200 120'):
    return '<svg viewBox="'+view+'" aria-hidden="true" focusable="false" fill="none" xmlns="http://www.w3.org/2000/svg">'+body+'</svg>'

# Original vector illustrations. These are conceptual motifs, not charts or metrics.
MOTIFS = {
    'degree': svg('<path d="M37 49 100 19 163 49 100 79Z" fill="currentColor" opacity=".16"/><path d="M37 49 100 19 163 49 100 79 37 49Zm18 9v30q45 28 90 0V58m18-9v37" stroke="currentColor" stroke-width="2.5" stroke-linejoin="round"/><circle cx="163" cy="89" r="4" fill="currentColor"/>'),
    'bank': svg('<path d="m25 39 75-27 75 27v10H25z" fill="currentColor" opacity=".15"/><path d="m25 39 75-27 75 27v10H25zM38 52v42m31-42v42m31-42v42m31-42v42m31-42v42M24 96h152v10H24z" stroke="currentColor" stroke-width="2.5" stroke-linejoin="round"/>'),
    'finance': svg('<rect x="37" y="12" width="93" height="96" rx="8" fill="white" opacity=".43"/><rect x="37" y="12" width="93" height="96" rx="8" stroke="currentColor" stroke-width="2"/><path d="M51 31h58M51 44h36M51 58h26m-26 13h26m-26 13h26" stroke="currentColor" stroke-width="2.5" stroke-linecap="round"/><circle cx="142" cy="73" r="34" fill="#b9ecee" stroke="currentColor" stroke-width="2"/><path d="M142 39v34h34" stroke="currentColor" stroke-width="2"/>'),
    'teach': svg('<rect x="22" y="16" width="156" height="77" rx="8" stroke="currentColor" stroke-width="2.5"/><path d="M48 38h51M48 53h38M48 67h49m25 2 17-28 14 14m-53 38v14m-24 0h48" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"/><circle cx="139" cy="41" r="4" fill="currentColor"/>'),
    'book': svg('<path d="M100 28Q67 12 30 23v74q39-8 70 10 31-18 70-10V23q-37-11-70 5Z" fill="white" opacity=".56"/><path d="M100 28Q67 12 30 23v74q39-8 70 10 31-18 70-10V23q-37-11-70 5Zm0 0v79M43 40q22-4 44 5M43 54q22-4 44 5M43 68q22-4 44 5m26-28q22-9 44-5m-44 19q22-9 44-5m-44 19q22-9 44-5" stroke="currentColor" stroke-width="2.5" stroke-linecap="round"/>'),
    'paper': svg('<rect x="61" y="9" width="78" height="102" rx="5" fill="white" opacity=".62"/><rect x="61" y="9" width="78" height="102" rx="5" stroke="currentColor" stroke-width="2"/><path d="M75 26h50m-50 13h30m-30 13h50m-50 11h50m-50 11h50m-50 11h36" stroke="currentColor" stroke-width="2" stroke-linecap="round"/>'),
    'code': svg('<rect x="22" y="17" width="156" height="87" rx="10" stroke="currentColor" stroke-width="2.5"/><path d="M22 35h156M65 51 48 67l17 16m70-32 17 16-17 16m-26-37L91 89" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/><circle cx="34" cy="26" r="2" fill="currentColor"/><circle cx="43" cy="26" r="2" fill="currentColor"/>'),
    'network': svg('<path d="M32 58 76 25 126 36 167 78 100 96 32 58 126 36 100 96 76 25 167 78" stroke="currentColor" stroke-width="2" opacity=".6"/><g fill="#e1efff" stroke="currentColor" stroke-width="2.5"><circle cx="32" cy="58" r="9"/><circle cx="76" cy="25" r="9"/><circle cx="126" cy="36" r="9"/><circle cx="167" cy="78" r="9"/><circle cx="100" cy="96" r="9"/></g>'),
    'esg': svg('<path d="M42 93C45 37 80 20 154 22c-2 59-26 88-79 84" fill="#a1e8dd" stroke="currentColor" stroke-width="2"/><path d="M41 107 125 43M76 78l-2-29m21 15 31 1" stroke="currentColor" stroke-width="2.5" stroke-linecap="round"/>'),
    'blockchain': svg('<g stroke="currentColor" stroke-width="2.5" stroke-linejoin="round"><path d="m34 28 36-17 36 17-36 17zM34 28v37l36 19 36-19V28M70 45v39m47-22 26-13 26 13-26 13zm0 0v28l26 14 26-14V62m-26 13v29M106 52l20 9" fill="#c6dfff" fill-opacity=".4"/></g>'),
    'email': svg('<rect x="27" y="23" width="146" height="74" rx="12" fill="white" opacity=".55"/><rect x="27" y="23" width="146" height="74" rx="12" stroke="currentColor" stroke-width="2.5"/><path d="m29 30 71 46 71-46" stroke="currentColor" stroke-width="2.5" stroke-linejoin="round"/>'),
    'people': svg('<circle cx="75" cy="38" r="19" stroke="currentColor" stroke-width="2.5"/><circle cx="132" cy="44" r="14" stroke="currentColor" stroke-width="2.5"/><path d="M39 99V85a36 36 0 0 1 72 0v14Zm77 0V88a27 27 0 0 1 47-18q7 8 7 18v11Z" fill="white" fill-opacity=".45" stroke="currentColor" stroke-width="2.5"/>')
}

HERO_ART = svg('<defs><linearGradient id="editorial-orbit-__LANG__" x1="0" x2="1" y1="0" y2="1"><stop stop-color="#0d51e9"/><stop offset=".52" stop-color="#6e52ed"/><stop offset="1" stop-color="#43d6d4"/></linearGradient><radialGradient id="editorial-core-__LANG__" cx=".28" cy=".2" r=".9"><stop stop-color="#e4ffff"/><stop offset=".38" stop-color="#7eb8ff"/><stop offset=".75" stop-color="#6443e7"/><stop offset="1" stop-color="#152a86"/></radialGradient></defs><g stroke="url(#editorial-orbit-__LANG__)" stroke-width="1.5" opacity=".55"><ellipse cx="180" cy="180" rx="157" ry="73" transform="rotate(-27 180 180)"/><ellipse cx="180" cy="180" rx="151" ry="76" transform="rotate(28 180 180)"/><ellipse cx="180" cy="180" rx="90" ry="154" transform="rotate(-16 180 180)"/><circle cx="180" cy="180" r="147" stroke-dasharray="2 7"/></g><g class="orbit-core"><rect x="113" y="113" width="134" height="134" rx="34" transform="rotate(-10 180 180)" fill="url(#editorial-core-__LANG__)" stroke="#fff" stroke-opacity=".8" stroke-width="2"/><rect x="132" y="132" width="96" height="96" rx="23" transform="rotate(-10 180 180)" fill="#f3fbff" fill-opacity=".16" stroke="#f4ffff" stroke-opacity=".65"/><path d="m149 183 19-33 20 39 24-24" stroke="white" stroke-width="4" stroke-linejoin="round" stroke-linecap="round"/><g fill="white"><circle cx="149" cy="183" r="4"/><circle cx="168" cy="150" r="4"/><circle cx="188" cy="189" r="4"/><circle cx="212" cy="165" r="4"/></g></g><circle cx="46" cy="115" r="9" fill="#56d5d4" stroke="white" stroke-width="2"/><circle cx="304" cy="228" r="8" fill="#9845ff" stroke="white" stroke-width="2"/><circle cx="215" cy="35" r="6" fill="#0754ed" stroke="white" stroke-width="2"/><circle cx="96" cy="297" r="5" fill="#0754ed" stroke="white" stroke-width="2"/>','0 0 360 360')

def source_assets(source):
    mark=re.search(r'<span class="brand-mark"><img[^>]*src="(data:image/png;base64,[A-Za-z0-9+/=]+)"',source)
    if not mark: raise ValueError('Expected original BIAP brand mark on public landing')
    groups=re.findall(r'<section class="tunnel-section"[^>]*>.*?</section>',source,re.S)
    if len(groups)!=2: raise ValueError('Expected two BIAP module galleries')
    cards=re.findall(r'<a\b[^>]*class="tunnel-card"[^>]*>.*?</a>',groups[0],re.S)
    if len(cards)!=18: raise ValueError('Expected 18 module illustrations')
    icons=[]
    for card in cards:
        v=re.search(r'<svg\b.*?</svg>',card,re.S)
        if not v: raise ValueError('Missing BIAP module vector')
        icons.append(v.group())
    return mark.group(1),icons

def biap_art(logo,icons):
    return '<div class="biap-brand-art" aria-hidden="true"><div class="biap-logo-jewel"><img src="'+logo+'" alt="" width="155" height="155" decoding="async"></div>'+''.join('<div class="biap-art-tile">'+icons[i]+'</div>' for i in [3,11,12,15])+'</div>'

def artwork(section,i,icons):
    if section=='research':
        keys=[icons[15],icons[3],icons[1],MOTIFS['esg'],MOTIFS['network'],MOTIFS['blockchain']]
        return keys[i%len(keys)]
    if section=='education': return MOTIFS['degree']
    if section=='experience': return MOTIFS[['finance','bank','teach'][i%3]]
    if section=='publications': return MOTIFS['book' if i<3 else 'paper']
    if section=='skills': return [MOTIFS['network'],MOTIFS['code'],MOTIFS['degree']][i%3]
    if section=='contact': return MOTIFS['email' if i==0 else 'people']
    raise ValueError(section)

def patch(s,source):
    if MARKER in s: raise ValueError('Already patched; start from V7')
    if 'biap-tunnel-v7' not in s: raise ValueError('Expected V7 personal page')
    logo,icons=source_assets(source)
    sections=('research','education','experience','publications','skills','contact')
    counts={key:0 for key in sections}
    hero_count=0
    def main_patch(m):
        nonlocal hero_count
        block=m.group()
        lang='fa' if 'data-lang="fa"' in block[:80] else 'en'
        # Existing biography, metrics and links are retained verbatim.
        hero=re.search(r'<div class="hero">.*?</div></div></div>(?=<section)',block,re.S)
        if not hero: raise ValueError('Hero structure not found')
        hero_count+=1
        h=hero.group().replace('<div class="hero">','<div class="hero editorial-hero"><div class="hero-aurora" aria-hidden="true"></div>',1)
        h=h[:-12]+'<div class="hero-art" aria-hidden="true">'+HERO_ART.replace('__LANG__',lang)+'</div></div></div>'
        block=block[:hero.start()]+'<div class="editorial-shell">'+h+'</div>'+block[hero.end():]
        def section_patch(sm):
            key=sm.group(1).removeprefix('fa-')
            if key not in sections: return sm.group()
            counts[key]+=1
            body=sm.group(2)
            header=re.match(r'(<h2>.*?</h2>)(<p class="lead">.*?</p>)',body,re.S)
            if not header: raise ValueError('Missing section header '+key)
            num=str(sections.index(key)+1).zfill(2)
            body='<div class="section-head"><div><div class="section-number" aria-hidden="true">'+num+' / 06</div>'+header.group(1)+header.group(2)+'</div></div>'+body[header.end():]
            if key=='research':
                body,n=re.subn(r'<div class="feature">(.*?)</div></div>',lambda x:'<div class="feature"><div class="feature-copy">'+x.group(1)+'</div></div>'+biap_art(logo,icons)+'</div>',body,count=1,flags=re.S)
                if n!=1: raise ValueError('Missing featured BIAP card')
            index=0
            def tile(a):
                nonlocal index
                i=index;index+=1
                colors=['art-blue','art-aqua','art-violet']
                color='art-ink' if key in ['research','experience','skills'] and i%3==0 else colors[i%3]
                return '<article class="card"><div class="card-art '+color+'" aria-hidden="true"><span class="card-index">'+str(i+1).zfill(2)+'</span>'+artwork(key,i,icons)+'</div><div class="card-body">'+a.group(1)+'</div></article>'
            body=re.sub(r'<article class="card">(.*?)</article>',tile,body,flags=re.S)
            expected={'research':6,'education':4,'experience':3,'publications':11,'skills':3,'contact':2}[key]
            if index!=expected: raise ValueError(f'{key}: expected {expected} cards, got {index}')
            return '<section class="section wrap editorial-section editorial-'+key+'" id="'+sm.group(1)+'"><div class="editorial-frame">'+body+'</div></section>'
        block=re.sub(r'<section class="section wrap" id="([^"]+)">(.*?)</section>',section_patch,block,flags=re.S)
        # Present BIAP research first, followed by its interactive module gallery.
        tunnel=re.search(r'<section class="tunnel-section".*?</section>',block,re.S)
        research=re.search(r'<section class="section wrap editorial-section editorial-research".*?</section>',block,re.S)
        if tunnel and research and tunnel.end()==research.start():
            block=block[:tunnel.start()]+research.group()+tunnel.group()+block[research.end():]
        return block
    s,n=re.subn(r'<main\b[^>]*>.*?</main>',main_patch,s,flags=re.S)
    if n!=2 or hero_count!=2 or any(v!=2 for v in counts.values()): raise ValueError('Bilingual structure incomplete: '+str(counts))
    s=s.replace('</head>','<style>'+CSS+'</style></head>',1)
    HTMLParser().feed(s)
    assert s.count('class="card-body"')==58
    assert s.count('class="tunnel-card"')==36
    assert s.count('id="profile-dialog"')==1
    assert '/nasrin-profile-hd-v7.avif' in s
    assert 'data-p-en="Profile settings"' not in s
    return s

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--input',required=True,type=Path)
    p.add_argument('--biap-source',required=True,type=Path)
    p.add_argument('--output',required=True,type=Path)
    a=p.parse_args()
    if a.input.resolve()==a.output.resolve(): p.error('Use a separate output file')
    a.output.write_text(patch(a.input.read_text(),a.biap_source.read_text()))
    print('V8 built: 2 heroes, 12 framed sections, 58 illustrated cards, 36 BIAP module tiles, existing profile retained')
if __name__=='__main__': main()
