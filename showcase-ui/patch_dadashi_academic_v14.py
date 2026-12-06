#!/usr/bin/env python3
"""V14 — author-supplied site_fixes (1).PDF and research_programme_v2 (1).pdf.
Preserve existing layout, ORCID and DOI; reproduce supplied summaries verbatim.
OSF status comes from the author-supplied documents, not independent registry verification.
"""
from pathlib import Path
from bs4 import BeautifulSoup
import argparse
URL='https://doi.org/10.17559/TV-20250916002995'
EN=[
('Journal draft · protocol pre-registered on OSF','Six scoring agents and four assurance modules distinguish actionable decisions from insufficient evidence. A frozen 964-holding BUY/SELL paper portfolio across ten countries underpins a prospective evaluation registered before any outcome could be observed. The one-month results are being finalised: the evaluation run exactly as registered was affected by a vendor data error in a single holding, and it is reported both as registered and with that error corrected, clearly labelled. Longer-horizon and replication tests remain necessary.'),
('Manuscript · in preparation for submission','A systematic review and random-effects meta-analysis of AI-supported work, 2020–2026. AI raised speed and efficiency (g = .359, 95% CI .212 to .506), managerial performance (g = .422, 95% CI .121 to .723) and evaluated quality (g = .406, 95% CI .215 to .597). For objective decision quality the pooled estimate was small and imprecise (g = .125, 95% CI .013 to .238): it is not robust to removing individual studies, it is concentrated in unpublished working papers, and the peer-reviewed subset is near zero (g = −.077, k = 3). The Faster–Better Decision Gap motivates reliability-aware decision architectures.'),
('In preparation · protocol registered on OSF','The Risk Agent combines Altman, Ohlson, Zmijewski and interest-coverage signals and withholds classifications when required inputs are absent. The research summary reports descriptive coverage across approximately 7,600 companies and source checks in a 132-stock sample. Full cross-market validation is ongoing.'),
('In preparation · protocol registered on OSF','The Performance Agent combines DuPont decomposition, cash-flow quality and trend signals to assess absolute and sector-relative operating performance. Relationships with Risk Agent classifications are descriptive, not independent outcome validation.'),
('Manuscript · human double-coding in progress','MIA-R evaluates management integration, PTA-R gates non-comparable performance data, and ECA checks evidence and assurance scope. Coordinator v2 preserves disagreement and routes uncertainty to human review. A corrected 50-case engineering test reported no runtime or safety-invariant failures; these are design-validation results, not audited corporate judgments.')
]
FA=[
('پیش‌نویس مقاله · پروتکل پیش‌ثبت‌شده در OSF','شش عامل امتیازدهی و چهار ماژول اطمینان‌بخشی، تصمیم‌های قابل اقدام را از شواهد ناکافی جدا می‌کنند. یک سبد کاغذی منجمد با ۹۶۴ سهم خرید و فروش در ده کشور، پایه‌ی ارزیابی آینده‌نگری است که پیش از مشاهده‌ی هر نتیجه ثبت شد. نتایج یک‌ماهه در حال نهایی شدن است: ارزیابی اجراشده دقیقاً طبق ثبت، تحت‌تأثیر خطای داده‌ی منبع در یک سهم بود و هم به‌صورت ثبت‌شده و هم با اصلاح آن خطا، با برچسب روشن گزارش می‌شود. آزمون‌های افق بلندتر و تکرار همچنان لازم است.'),
('دست‌نوشته · در حال آماده‌سازی برای ارسال','مرور نظام‌مند و متاآنالیز اثرات تصادفی پژوهش‌های ۲۰۲۰ تا ۲۰۲۶. هوش مصنوعی سرعت و کارایی (g = 0.359؛ فاصله اطمینان ۹۵٪: 0.212 تا 0.506)، عملکرد مدیریتی (g = 0.422؛ 0.121 تا 0.723) و کیفیت ارزیابی‌شده (g = 0.406؛ 0.215 تا 0.597) را بهبود داد. برای کیفیت عینی تصمیم، برآورد کلی کوچک و نادقیق بود (g = 0.125؛ 0.013 تا 0.238): این برآورد با حذف مطالعه‌های منفرد پایدار نیست، بیشتر به پیش‌نویس‌های منتشرنشده تکیه دارد و زیرگروه داوری‌شده نزدیک صفر است (g = −0.077، k = 3). شکاف «سریع‌تر–بهتر» انگیزه‌ی طراحی معماری‌هایی است که قابلیت اتکا را می‌سنجند.'),
('در دست تهیه · پروتکل ثبت‌شده در OSF',None),
('در دست تهیه · پروتکل ثبت‌شده در OSF',None),
('دست‌نوشته · کدگذاری دوگانه انسانی در جریان',None)
]
NOTE_EN='Empirical studies in this programme are pre-registered on the Open Science Framework (OSF). Results are preliminary or descriptive unless otherwise stated.'
NOTE_FA='مطالعات تجربی این برنامه در Open Science Framework (OSF) پیش‌ثبت شده‌اند. نتایج مقدماتی یا توصیفی‌اند، مگر آنکه خلاف آن تصریح شود.'
T_FA='۲۰۲۶ · پیش‌بینی عوامل مؤثر بر تأخیر واکنش قیمت سهام: رویکردی تلفیقی بر پایه‌ی مدل‌یابی معادلات ساختاری و شبکه‌ی عصبی مصنوعی'
C_FA='خورسند، تشکری، طالب‌زاده، زارعی، گلشن آرانی و داداشی · Tehnički vjesnik – Technical Gazette، ۳۳(۴) · DOI: '
def web(src):
    s=BeautifulSoup(src,'html.parser')
    assert 'dadashi-academic-v13' in src and 'dadashi-academic-v14' not in src
    for m in s.select('main'):
        fa=m.get('data-lang')=='fa';data=FA if fa else EN
        papers=m.select('.working-papers .paper');assert len(papers)==5
        for a,(status,desc) in zip(papers,data):
            a.select_one('.paper-status').string=status
            if desc is not None:a.find('p').string=desc
        head=m.select_one('.working-papers .section-head > div')
        lead=head.select_one('.lead')
        lead.string=NOTE_FA if fa else NOTE_EN
        for p in head.select('.research-notice'):p.decompose()
        if fa:
            for a in m.select('.editorial-publications article'):
                if a.select_one('a[href="'+URL+'"]'):
                    a.h3.string=T_FA
                    p=a.find('p');p.clear();p.append(C_FA);l=s.new_tag('a',href=URL);l.string='10.17559/TV-20250916002995';p.append(l)
        assert len(m.select('.paper'))==5
    marker=s.new_tag('meta',attrs={'name':'dadashi-release','content':'dadashi-academic-v14'});s.head.append(marker)
    assert len(s.select('a.orcid-link'))==5
    return str(s)
def research(src):
    s=BeautifulSoup(src,'html.parser')
    a=s.select('article');assert len(a)==5
    for p,(status,desc) in zip(a,EN):
        p.select_one('.sub').string=status;p.find_all('p')[-1].string=desc
    intro=[p for p in s.body.find_all('p',recursive=False)]
    assert len(intro)>=3
    intro[0].string='Nasrin Dadashi, PhD · Accounting, finance and AI · dadashi.no'
    intro[1].string='Evidence-gated decision systems in finance and accounting. Co-author: Khabat Setaei.'
    intro[2].string='Empirical studies are pre-registered on the Open Science Framework (OSF).'
    assert s.footer
    s.footer.string='Research tool, not investment advice. Preliminary research; not a claim of peer-reviewed acceptance.'
    return str(s)
def cv(src):
    s=BeautifulSoup(src,'html.parser')
    found=0
    for a in s.select('article'):
        h=a.find('h3')
        if not h:continue
        for i,k in enumerate(['From Abstention to Action','AI Improvement in Managerial Performance and Decision Quality','Risk: explainable solvency','Performance: multi-agent evaluation','A human-supervised three-agent architecture']):
            if k in h.get_text():
                a.find('p').string=EN[i][0];found+=1;break
    assert found==5,found
    return str(s)
if __name__=='__main__':
    a=argparse.ArgumentParser()
    for x in ['input','research','cv','outdir']:a.add_argument('--'+x,type=Path,required=True)
    x=a.parse_args();x.outdir.mkdir(parents=True,exist_ok=True)
    for name,fn,src in [('index',web,x.input),('research',research,x.research),('cv',cv,x.cv)]:
        result=fn(src.read_text())
        assert '10.5 percentage points' not in result and 'g = 0.542' not in result
        (x.outdir/(name+'.html')).write_text(result)
    print('V14 candidates built from author-supplied corrections')
