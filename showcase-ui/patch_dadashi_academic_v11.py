#!/usr/bin/env python3
"""Public academic site patch, preserving existing bilingual material and profile.
Five author-supplied research summaries, not peer-reviewed publication claims.
No invented OSF, ORCID, Scholar or SSRN IDs. CV excludes personal contact data.
"""
import argparse,re,html
from pathlib import Path
from html.parser import HTMLParser
PAPERS=[["From Abstention to Action: an evidence-gated multi-agent equity screening system (BIAP Global)","از خودداری تا اقدام: سامانه چندعاملی غربالگری سهام مبتنی بر شواهد (BIAP Global)","Journal draft · v0.9.17","پیش‌نویس مقاله · نسخه ۰٫۹٫۱۷","Six scoring agents and four assurance modules distinguish actionable decisions from insufficient evidence. A frozen 964-holding BUY/SELL paper portfolio across ten countries underpins the prospective evaluation. The 27 November draft reports a preliminary equal-venue spread of 10.5 percentage points (95% CI 7.5–13.4); controlling for pre-entry volatility reduces the gap to about six points. Longer-horizon and replication tests remain necessary.","شش عامل امتیازدهی و چهار ماژول اطمینان‌بخشی، تصمیم‌های قابل اقدام را از موارد فاقد شواهد کافی جدا می‌کنند. پرتفوی کاغذی ۹۶۴ سهم در ده کشور مبنای ارزیابی آینده‌نگر است. پیش‌نویس ۲۷ نوامبر اختلاف مقدماتی ۱۰٫۵ واحد درصدی (فاصله اطمینان ۹۵٪: ۷٫۵ تا ۱۳٫۴) گزارش می‌کند؛ با کنترل نوسان پیش از ورود، اختلاف به حدود ۶ واحد درصد می‌رسد. آزمون‌های بلندمدت و تکرارپذیری ضروری‌اند."],["AI Improvement in Managerial Performance and Decision Quality: From Faster to Better Decisions — A Meta-Analysis and Temporal Comparison","بهبود عملکرد مدیریتی و کیفیت تصمیم با هوش مصنوعی: از تصمیم سریع‌تر تا تصمیم بهتر؛ متاآنالیز و مقایسه زمانی","Manuscript · final working version v6","دست‌نوشته · نسخه کاری نهایی ۶","A systematic review and random-effects meta-analysis of AI-supported work, 2020–2026. The v6 manuscript reports positive effects on speed and efficiency (g = 0.542) and managerial performance (g = 0.422), but no aggregate improvement in objective decision quality (g = −0.077; 95% CI −0.351 to 0.198). The Faster–Better Decision Gap motivates reliability-aware decision architectures.","مرور نظام‌مند و متاآنالیز اثرات تصادفی پژوهش‌های ۲۰۲۰ تا ۲۰۲۶. نسخه ۶ اثر مثبت بر سرعت و کارایی (g = 0.542) و عملکرد مدیریتی (g = 0.422) گزارش می‌کند؛ اما بهبود کلی کیفیت عینی تصمیم مشاهده نشد (g = −0.077؛ فاصله اطمینان ۹۵٪: −0.351 تا 0.198). شکاف سریع‌تر–بهتر، انگیزه طراحی معماری‌های قابل ارزیابی است."],["Risk: explainable solvency and earnings-quality levels for listed companies","ریسک: سطوح توضیح‌پذیر توانگری مالی و کیفیت سود شرکت‌های بورسی","In preparation","در دست تهیه","The Risk Agent combines Altman, Ohlson, Zmijewski and interest-coverage signals and withholds classifications when required inputs are absent. The research summary reports descriptive coverage across approximately 7,600 companies and source checks in a 132-stock sample. Full cross-market validation is ongoing.","عامل ریسک شاخص‌های آلتمن، اولسون، زمیفسکی و پوشش بهره را ترکیب می‌کند و در نبود ورودی لازم از طبقه‌بندی خودداری می‌کند. خلاصه پژوهش، پوشش توصیفی حدود ۷۶۰۰ شرکت و بررسی منابع در نمونه ۱۳۲ سهم را گزارش می‌کند. اعتبارسنجی کامل بین بازارها ادامه دارد."],["Performance: multi-agent evaluation of operating performance","عملکرد: ارزیابی چندعاملی عملکرد عملیاتی","In preparation","در دست تهیه","The Performance Agent combines DuPont decomposition, cash-flow quality and trend signals to assess absolute and sector-relative operating performance. Relationships with Risk Agent classifications are descriptive, not independent outcome validation.","عامل عملکرد با ترکیب تجزیه دوپونت، کیفیت جریان نقدی و روندها، عملکرد مطلق و نسبی به صنعت را بررسی می‌کند. ارتباط با طبقه‌بندی عامل ریسک، توصیفی است و اعتبارسنجی مستقل پیامدها محسوب نمی‌شود."],["A human-supervised three-agent architecture for materiality, performance and evidence consistency under ESRS","معماری سه‌عاملی تحت نظارت انسان برای اهمیت، عملکرد و سازگاری شواهد بر اساس ESRS","Manuscript · human double-coding in progress","دست‌نوشته · کدگذاری دوگانه انسانی در جریان","MIA-R evaluates management integration, PTA-R gates non-comparable performance data, and ECA checks evidence and assurance scope. Coordinator v2 preserves disagreement and routes uncertainty to human review. A corrected 50-case engineering test reported no runtime or safety-invariant failures; these are design-validation results, not audited corporate judgments.","MIA-R ادغام موضوعات با مدیریت، PTA-R قابلیت مقایسه داده‌های عملکرد و ECA شواهد و دامنه اطمینان‌بخشی را بررسی می‌کنند. هماهنگ‌کننده نسخه ۲ اختلاف نظر را حفظ و موارد نامطمئن را به انسان ارجاع می‌دهد. آزمون مهندسی اصلاح‌شده ۵۰ موردی بدون خطای اجرا یا نقض قیود ایمنی گزارش شد؛ این نتیجه اعتبارسنجی طراحی است، نه داوری حسابرسی‌شده شرکت‌ها."]]
CSS="/* dadashi-academic-v11 */\n:root,html,body{color-scheme:only light!important;background:#fff!important;color:#111!important;--ink:#111;--muted:#444;--bg:#fff;--line:#e5e5e5}\nheader,.menu-drawer,.profile-dialog,.profile-panel,.foot{background:#fff!important;color:#111!important;border-color:#e5e5e5!important}\nheader .bar .brand,header .bar .brand small,.menu-drawer .nav a,.foot .wrap{color:#222!important}\n.hero.editorial-hero,.hero-aurora,.editorial-section .editorial-frame,.editorial-section .grid .card,.editorial-section .grid .card-art,.editorial-section .grid .card-art.art-blue,.editorial-section .grid .card-art.art-aqua,.editorial-section .grid .card-art.art-violet,.editorial-section .grid .card-art.art-ink,.editorial-research .feature,.tunnel-pin,.tunnel-card{background:#fff!important;border-color:#e4e6eb!important;color:#111!important}\n.hero-aurora::after,.editorial-section .card-art::after{display:none!important}\n.editorial-section .grid .card-art{box-shadow:0 6px 19px #0000000c!important;color:#2459ba!important}\n.editorial-section .grid .card-art svg{color:#2459ba}\n.editorial-section h2,.editorial-section .grid .card h3,.editorial-research .feature h3,.hero.editorial-hero h1,.tunnel-head h2,.tunnel-detail h3,.tunnel-card strong{color:#111!important;-webkit-text-fill-color:currentColor!important}\n.editorial-section .lead,.editorial-section .grid .card p,.editorial-research .feature p,.hero.editorial-hero p,.tunnel-head p,.tunnel-detail p,.tunnel-card small{color:#444!important}\n.editorial-section .grid{grid-template-columns:repeat(2,minmax(0,1fr))!important}\n.working-papers .paper-list{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:16px;align-items:start}\n.working-papers .paper{background:#fff;border:1px solid #e4e6eb;border-radius:20px;box-shadow:0 7px 22px #0000000a;overflow:hidden;padding:0;min-width:0}\n.paper-visual{display:grid;place-items:center;aspect-ratio:2.1;border-bottom:1px solid #edf0f5;color:#1459cf;background:#fff}\n.paper-visual svg{width:72%;max-width:170px;height:80%;max-height:100px}\n.paper-copy{padding:18px}.paper-status{font-size:11px;font-weight:800;color:#2459ba;margin-bottom:8px}.paper h3{font-size:19px;font-weight:700;color:#111;line-height:1.35;margin:0 0 10px;overflow-wrap:anywhere}.paper p{font-size:14px;color:#444;line-height:1.65;margin:0}\n.research-notice{font-size:13px!important;font-weight:600!important;color:#444!important;border-inline-start:3px solid #2459ba;padding-inline-start:12px;margin:18px 0!important}\n.paper-downloads{display:flex;flex-wrap:wrap;gap:12px;margin:0 0 22px}.paper-downloads a{color:#1854b8;font-weight:700;text-decoration:none;border:1px solid #d5dce7;border-radius:12px;background:#fff;padding:10px 14px;box-shadow:0 2px 6px #0000000a}\n@media(max-width:600px){.working-papers .paper-list{gap:12px}.paper-copy{padding:12px}.paper h3{font-size:14px}.paper p{font-size:12px}.paper-status{font-size:10px}.paper-downloads a{font-size:12px}}\n"
def esc(x):return html.escape(x)
def cards(fa):
    out=[]
    for i,p in enumerate(PAPERS):
        title,status,desc=p[1 if fa else 0],p[3 if fa else 2],p[5 if fa else 4]
        shapes=[
        '<path d="M25 86V20m0 66h145M35 72l30-26 25 14 35-33 34 8" stroke="#1459cf" stroke-width="4" stroke-linecap="round" fill="none"/>',
        '<path d="M25 85h150M45 85V42h26v43m17 0V22h26v63m17 0V64h26v21" stroke="#6747bb" stroke-width="3" fill="#e1dcfa"/>',
        '<path d="M100 13l47 16v30q0 28-47 48Q53 87 53 59V29Z" fill="#def5f4" stroke="#138b91" stroke-width="3"/><path d="m75 60 17 17 34-38" fill="none" stroke="#138b91" stroke-width="4"/>',
        '<circle cx="100" cy="60" r="44" stroke="#dbe7fd" stroke-width="13" fill="none"/><path d="M100 16A44 44 0 0 1 144 60" fill="none" stroke="#1459cf" stroke-width="13"/><path d="m80 67 15-17 20 10" fill="none" stroke="#1459cf" stroke-width="3"/>',
        '<g fill="#e7e1fb" stroke="#6747bb" stroke-width="3"><circle cx="100" cy="25" r="18"/><circle cx="55" cy="82" r="18"/><circle cx="145" cy="82" r="18"/><path d="m88 40-23 27m47-27 23 27m-62 15h54"/></g>']
        out.append(f'<article class="paper"><div class="paper-visual" aria-hidden="true"><svg viewBox="0 0 200 120" fill="none">{shapes[i]}</svg></div><div class="paper-copy"><div class="paper-status">{esc(status)}</div><h3>{esc(title)}</h3><p>{esc(desc)}</p></div></article>')
    return ''.join(out)
def working(fa):
    title='مقاله‌های در دست تهیه و پیش‌ثبت پژوهش‌ها' if fa else 'Working papers & pre-registrations'
    lead='برنامه پژوهشی سامانه‌های تصمیم‌یار مبتنی بر شواهد در حسابداری و مالی. نتایج، مقدماتی یا توصیفی‌اند مگر خلاف آن تصریح شود.' if fa else 'Research programme on evidence-gated decision systems in accounting and finance. Results are preliminary or descriptive unless otherwise stated.'
    links=('<a href="/research-programme.pdf">دانلود خلاصه پژوهش‌ها (PDF)</a><a href="/academic-cv.pdf">دانلود رزومه علمی (PDF)</a>' if fa else '<a href="/research-programme.pdf">Research programme (PDF)</a><a href="/academic-cv.pdf">Academic CV (PDF)</a>')
    id='fa-working-papers' if fa else 'working-papers'
    return f'<section class="section wrap editorial-section working-papers" id="{id}"><div class="editorial-frame"><div class="section-head"><div><div class="section-number">05 / 07</div><h2>{title}</h2><p class="lead">{lead}</p></div></div><div class="paper-downloads">{links}</div><div class="paper-list">{cards(fa)}</div></div></section>'
def patch(s):
    if 'dadashi-academic-v11' in s:raise ValueError('Already V11')
    assert 'dadashi-gallery-v10' in s
    s=s.replace(' Listed as under review in the existing profile; current status not independently confirmed.','').replace(' در پروفایل قبلی در حال داوری ذکر شده؛ وضعیت جدید مستقلاً تأیید نشده است.','')
    for fa in [False,True]:
        prefix='fa-' if fa else ''
        nav=f'<a href="#{prefix}publications">'+('انتشارات' if fa else 'Publications')+'</a>'
        assert nav in s
        s=s.replace(nav,nav+f'<a href="#{prefix}working-papers">'+('پژوهش‌های جاری' if fa else 'Working papers')+'</a>',1)
        marker=f'<section class="section wrap editorial-section editorial-skills" id="{prefix}skills">'
        assert marker in s
        s=s.replace(marker,working(fa)+marker,1)
    def main(m):
        block=m.group()
        fa='data-lang="fa"' in block[:80]
        disclaimer='BIAP ابزار پژوهشی است، نه توصیه سرمایه‌گذاری. معاملات زنده فعال نیست.' if fa else 'BIAP is a research tool, not investment advice. Live trading is not enabled.'
        action='<a class="btn secondary" href="/academic-cv.pdf">'+('رزومه علمی (PDF)' if fa else 'Academic CV (PDF)')+'</a>'
        block,n=re.subn(r'(<div class="actions">.*?)(</div>)',lambda x:x.group(1)+action+x.group(2)+'<p class="research-notice">'+disclaimer+'</p>',block,count=1,flags=re.S)
        assert n==1
        for a,b in [('06 / 06','07 / 07'),('05 / 06','06 / 07'),('04 / 06','04 / 07'),('03 / 06','03 / 07'),('02 / 06','02 / 07'),('01 / 06','01 / 07')]:block=block.replace(a,b)
        return block
    s,n=re.subn(r'<main\b[^>]*>.*?</main>',main,s,flags=re.S)
    assert n==2
    s=s.replace('</head>','<style>'+CSS+'</style></head>',1)
    HTMLParser().feed(s)
    assert s.count('class="paper"')==10 and s.count('class="card-body"')==58
    assert 'current status not independently confirmed' not in s
    return s
def pdf_html(s,kind):
    style='@page{size:A4;margin:16mm 17mm}body{font-family:Arial,sans-serif;color:#14233d;font-size:10.5pt;line-height:1.45}h1{font-size:24pt;margin:0 0 5pt}h2{font-size:14pt;color:#2459ba;margin:15pt 0 6pt;border-bottom:1px solid #dce5ef;padding-bottom:4pt}h3{font-size:11pt;margin:0 0 3pt}p{margin:0 0 7pt}article{break-inside:avoid;margin:0 0 10pt}.sub{color:#52657f}footer{margin-top:15pt;font-size:9pt;color:#52657f}'
    if kind=='research':
        body='<h1>Research programme</h1><p class="sub">Nasrin Dadashi, PhD · Accounting, finance and AI · dadashi.no</p><p>Evidence-gated decision systems in finance and accounting. Research summaries revised from the supplied research page and manuscript versions.</p>'
        for p in PAPERS:body+=f'<article><h2>{esc(p[0])}</h2><p class="sub">{esc(p[2])}</p><p>{esc(p[4])}</p></article>'
        body+='<footer>Research tool, not investment advice. Preliminary research; not a claim of peer-reviewed acceptance.</footer>'
    else:
        body='<h1>Nasrin Dadashi, PhD</h1><p class="sub">Accounting researcher · Founder and principal contributor, BIAP · dadashi.no</p><p>Research-based doctorate in accounting and more than 25 years of banking and corporate finance experience. Research interests include financial reporting, corporate governance, ESG, risk and explainable AI.</p>'
        for key,label in [('education','Education'),('experience','Professional experience'),('publications','Selected publications and manuscripts'),('skills','Research methods')]:
            m=re.search(r'<section class="section wrap editorial-section editorial-'+key+r'" id="'+key+r'">.*?</section>',s,re.S)
            assert m
            body+=f'<h2>{label}</h2>'
            for c in re.findall(r'<div class="card-body">(.*?)</div></article>',m.group(),re.S):
                # Include only headings and description, no personal contacts or action links.
                h=re.search(r'<h3>.*?</h3>',c,re.S);p=re.search(r'<p>.*?</p>',c,re.S)
                if h and p:body+='<article>'+h.group()+p.group()+'</article>'
        body+='<h2>Current research</h2>'+''.join('<article><h3>'+esc(p[0])+'</h3><p>'+esc(p[2])+'</p></article>' for p in PAPERS)
        body+='<footer>Public academic CV · December 2026 · https://dadashi.no/ · https://biap.dadashi.no/</footer>'
    return '<!doctype html><html lang="en"><meta charset="utf-8"><style>'+style+'</style><body>'+body+'</body></html>'
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('--input',required=True,type=Path);a.add_argument('--outdir',required=True,type=Path);args=a.parse_args()
    args.outdir.mkdir(parents=True,exist_ok=True)
    s=patch(args.input.read_text())
    (args.outdir/'index.html').write_text(s)
    for k in ['research','cv']:(args.outdir/(k+'.html')).write_text(pdf_html(s,k))
    print('V11 built: five research summaries in both languages, internal notes removed, public research and CV print files')
