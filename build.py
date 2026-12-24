#!/usr/bin/env python3
"""Build both languages of the site from the same Markdown sources."""
from collections import defaultdict
from hashlib import sha256
from html import escape
from pathlib import Path
import sys
from urllib.parse import unquote, urlsplit
from content import ContentError, blocks, inline, load_site, paragraphs

ROOT = Path(__file__).resolve().parent
PAGE_FILES = {'home': 'index.html', 'research': 'research.html', 'news': 'news.html'}
ZH_LABELS = {
    'Home': '首页',
    'Research': '科研',
    'News': '动态',
    'CV ↗': '中文简历 ↗',
    'Email': '邮箱',
    'Email ↗': '邮箱 ↗',
    'Main navigation': '主要导航',
    'Color theme': '配色主题',
    'System': '跟随系统',
    'Light': '浅色',
    'Dark': '深色',
    'Skip to content': '跳转到正文',
    'Selected research': '精选研究',
    'Recent news': '近期动态',
    'All research →': '全部论文 →',
    'All news →': '全部动态 →',
    'Education': '教育经历',
    'Selected awards': '部分荣誉与奖项',
    'Research sections': '科研分类',
    'Manuscripts': '预印本',
    'Manuscript': '预印本',
    'Publications': '发表论文',
    'Conference': '会议',
    'Journal': '期刊',
    'Poster': '海报',
    'Video by Shuangping': '李双平的报告视频',
    'News by year': '按年份浏览动态',
}

def e(value):
    return escape(str(value), quote=True)

def label(value):
    return ZH_LABELS.get(value, value) if LANGUAGE == 'zh' else value

def page_href(page, language):
    prefix = '/zh/' if language == 'zh' else '/'
    return prefix if page == 'home' else prefix + PAGE_FILES[page]

def person_name():
    return PROFILE['chinese_name'] if LANGUAGE == 'zh' else PROFILE['name']

def link(label, url, class_name='', new_tab=False):
    attrs = f' class="{e(class_name)}"' if class_name else ''
    external = ' target="_blank" rel="noopener noreferrer"' if url.startswith('https://') or new_tab else ''
    return f'<a href="{e(url)}"{attrs}{external}>{e(label)}</a>'

def versioned_asset_href(href):
    url = urlsplit(href)
    version = sha256((ROOT / unquote(url.path).lstrip('/')).read_bytes()).hexdigest()[:12]
    query = f'{url.query}&v={version}' if url.query else f'v={version}'
    return url._replace(query=query).geturl()

def nav(current):
    items = [('home', 'Home'), ('research', 'Research'), ('news', 'News')]
    links = []
    for key, title in items:
        href = page_href(key, LANGUAGE) if LANGUAGE == 'zh' else PAGE_FILES[key]
        active = ' aria-current="page"' if key == current else ''
        links.append(f'<a href="{href}"{active}>{label(title)}</a>')
    links.append(link(label('CV ↗'), PROFILE['cv'], new_tab=True))
    other_language, switch_lang, switch_text = (
        ('en', 'en', 'English') if LANGUAGE == 'zh' else ('zh', 'zh-CN', '中文')
    )
    return f'''<header class="site-header">
      <nav class="site-nav" aria-label="{label('Main navigation')}">{''.join(links)}</nav>
      <div class="header-tools">
        <a class="language-switch" href="{page_href(current, other_language)}" lang="{switch_lang}" hreflang="{switch_lang}">{switch_text}</a>
        <select class="theme-picker" data-theme-picker aria-label="{label('Color theme')}">
          <option value="system">{label('System')}</option><option value="light">{label('Light')}</option><option value="dark">{label('Dark')}</option>
        </select>
      </div>
    </header>'''

def document(title, current, content):
    full_title = f'{label(title)} — {person_name()}'
    if current == 'home':
        full_title = (PROFILE['chinese_name'] if LANGUAGE == 'zh'
                      else f'{PROFILE["name"]} · {PROFILE["chinese_name"]}')
    html_lang = 'zh-CN' if LANGUAGE == 'zh' else 'en'
    asset_prefix = '/' if LANGUAGE == 'zh' else ''
    footer_name = (e(PROFILE['chinese_name']) if LANGUAGE == 'zh' else
                   f'{e(PROFILE["name"])} · <span lang="zh">{e(PROFILE["chinese_name"])}</span>')
    return f'''<!doctype html>
<html lang="{html_lang}">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="description" content="{e(PROFILE['description'])}">
  <title>{e(full_title)}</title>
  <link rel="alternate" hreflang="en" href="{page_href(current, 'en')}">
  <link rel="alternate" hreflang="zh-CN" href="{page_href(current, 'zh')}">
  <link rel="alternate" hreflang="x-default" href="{page_href(current, 'en')}">
  <link rel="icon" href="data:,">
  <link rel="stylesheet" href="{versioned_asset_href(asset_prefix + 'assets/style.css')}">
  <script src="{asset_prefix}assets/site.js" defer></script>
</head>
<body>
  <a class="skip-link" href="#main">{label('Skip to content')}</a>
  <div class="site-shell">
    {nav(current)}
    <main id="main">{content}</main>
    <footer class="site-footer"><span>© 2026 {footer_name}</span>
      <div class="footer-links">{link(label('Email ↗'), PROFILE['email_url'])}{link('Google Scholar ↗', PROFILE['scholar'])}</div>
    </footer>
  </div>
</body>
</html>
'''

def author_list(paper):
    cofirst = paper.get('cofirst', [])
    author_links = paper.get('author_links', {})
    names = []
    for name in paper['authors']:
        rendered = link(name, author_links[name], class_name='author-link') if name in author_links else e(name)
        rendered += '<sup>*</sup>' if name in cofirst else ''
        if name == PROFILE['name']:
            rendered = f'<span class="author-self">{rendered}</span>'
        names.append(rendered)
    return ', '.join(names) + (' <span>(α–β)</span>' if paper.get('alphabetical') else '')

def venue_text(value):
    if LANGUAGE == 'en':
        return value
    if value == 'Submitted':
        return '已投稿'
    return (value.replace(', to appear', '（待刊）')
            .replace(' (long version)', '（长版）')
            .replace(' (short version)', '（短版）'))

def paper_item(paper, compact=False):
    target = paper['links'][0]['url'] if paper.get('links') else ''
    title = link(paper['title'], target) if target else e(paper['title'])
    short_venue = e(label(paper['short_venue']))
    extra = ''
    if not compact:
        extra += blocks(venue_text(paper['venue']), 'paper-note')
    elif paper.get('selected_note'):
        extra += blocks(paper['selected_note'], 'paper-note')
    elif paper.get('group') == 'publications':
        extra += blocks(venue_text(paper['venue']), 'paper-note')
    if paper.get('note') and not compact:
        extra += blocks(paper['note'], 'paper-note')
    links = ''.join(link(label(item['label']) + ' ↗', item['url']) for item in paper.get('links', []))
    title_lang = ' lang="en"' if LANGUAGE == 'zh' else ''
    return f'''<li class="paper" id="paper-{e(paper['id'].replace('.', '-'))}">
      <div class="paper-meta"><span>{paper['year']}</span><span>{short_venue}</span></div>
      <article><h3{title_lang}>{title}</h3><p class="authors">{author_list(paper)}</p>{extra}<div class="paper-links">{links}</div></article>
    </li>'''

def papers_html(papers, compact=False):
    return '<ul class="paper-list">' + ''.join(paper_item(p, compact) for p in papers) + '</ul>'

def news_html(items):
    rows = []
    for item in items:
        body = blocks(item['text'])
        if len(paragraphs(item['text'])) > 1:
            body = '<div class="markdown-body">' + body + '</div>'
        rows.append(f'<li class="news-item"><time datetime="{e(item["date"])}">{e(item["label"])}</time>{body}</li>')
    return '<ul class="news-list">' + ''.join(rows) + '</ul>'

def education_html():
    rows = []
    for item in DATA['education']:
        detail_html = blocks(item['detail'], 'education-detail')
        rows.append(f'''<div class="education-item"><div class="education-dates">{e(item['dates'])}</div>
          <div><h3 class="education-title">{e(item['title'])}</h3><p class="education-institution">{inline(item['institution'])}</p>{detail_html}</div></div>''')
    return '<div class="education-list">' + ''.join(rows) + '</div>'

def awards_html():
    rows = []
    for item in DATA['awards']:
        body = blocks(item['text'])
        if body.startswith('<p>') and body.count('<p>') == 1 and body.endswith('</p>'):
            body = '<span>' + body[3:-4] + '</span>'
        else:
            body = '<div class="markdown-body">' + body + '</div>'
        rows.append(f'<li class="award"><span class="award-date">{e(item["date"])}</span>{body}</li>')
    return '<ul class="award-list">' + ''.join(rows) + '</ul>'

def home_page():
    by_id = {p['id']: p for p in DATA['papers']}
    selected = [by_id[paper_id] for paper_id in DATA['selected_ids']]
    bio = blocks(PROFILE['bio'])
    selected_link = DATA['selected_link']
    recent_link = DATA['recent_link']
    name_heading = e(person_name())
    if LANGUAGE == 'en':
        name_heading += f' <span class="chinese-name" lang="zh">{e(PROFILE["chinese_name"])}</span>'
    cv_date = (f'（更新于 {e(PROFILE["cv_updated"])}）' if LANGUAGE == 'zh'
               else f'(Last updated : {e(PROFILE["cv_updated"])})')
    return f'''
    <section class="hero" aria-labelledby="name">
      <div>
        <p class="eyebrow">{inline(PROFILE['tagline'])}</p>
        <h1 id="name">{name_heading}</h1>
        <p class="role">{inline(PROFILE['role'])}</p>
        <div class="bio">{bio}</div>
        <div class="hero-links">{''.join(link(label(item['label']) + ' ↗', item['url']) for item in PROFILE['links'])}<span class="hero-cv">{link(label('CV ↗'), PROFILE['cv'], new_tab=True)} <span>{cv_date}</span></span></div>
      </div>
      <figure class="portrait"><img src="{e(PROFILE['photo']['url'])}" width="1024" height="1536" alt="{e(PROFILE['photo']['label'])}" fetchpriority="high"><figcaption>{inline(PROFILE['caption'])}</figcaption></figure>
    </section>
    <section class="content-section" id="selected-research" aria-labelledby="selected-title">
      <div class="section-heading"><h2 id="selected-title">{e(label(DATA['selected_title']))}</h2>{link(label(selected_link['label']), selected_link['url'], 'section-link')}</div>
      {papers_html(selected, compact=True)}
      {blocks(DATA['selected_note'], 'alpha-note')}
    </section>
    <section class="content-section" id="recent-news" aria-labelledby="recent-title">
      <div class="section-heading"><h2 id="recent-title">{e(label(DATA['recent_title']))}</h2>{link(label(recent_link['label']), recent_link['url'], 'section-link')}</div>
      {blocks(DATA['recent_intro'])}{news_html(DATA['news'][:DATA['recent_count']])}
    </section>
    <section class="content-section" id="education" aria-labelledby="education-title">
      <div class="section-heading"><h2 id="education-title">{e(label(DATA['education_title']))}</h2></div>
      {blocks(DATA['education_intro'])}{education_html()}
    </section>
    <section class="content-section" id="selected-awards" aria-labelledby="awards-title">
      <div class="section-heading"><h2 id="awards-title">{e(label(DATA['awards_title']))}</h2></div>
      {blocks(DATA['awards_intro'])}{awards_html()}
    </section>'''

def research_page():
    manuscripts = [p for p in DATA['papers'] if p['group'] == 'manuscripts']
    publications = [p for p in DATA['papers'] if p['group'] == 'publications']
    title = label(DATA['research_title'])
    return f'''<header class="page-intro"><p class="eyebrow">{e(person_name())} · {e(title)}</p><h1>{e(title)}</h1>
      {blocks(DATA['research_intro'])}{blocks(DATA['research_note'], 'subtle')}
      <nav class="section-nav" aria-label="{label('Research sections')}"><a href="#manuscripts">{label('Manuscripts')}</a><a href="#publications">{label('Publications')}</a>{link('Google Scholar ↗', PROFILE['scholar'])}</nav></header>
      <section class="content-section" id="manuscripts"><div class="status-heading"><h2>{label('Manuscripts')}</h2><span class="count">{len(manuscripts)}</span></div>{blocks(DATA['research_intros']['manuscripts'])}{papers_html(manuscripts)}</section>
      <section class="content-section" id="publications"><div class="status-heading"><h2>{label('Publications')}</h2><span class="count">{len(publications)}</span></div>{blocks(DATA['research_intros']['publications'])}{papers_html(publications)}</section>'''

def news_page():
    groups = defaultdict(list)
    for item in DATA['news']:
        groups[item['date'][:4]].append(item)
    sections = ''.join(f'<section class="news-year" id="news-{year}"><h2>{year}</h2>{news_html(items)}</section>' for year, items in groups.items())
    year_links = ''.join(f'<a href="#news-{year}">{year}</a>' for year in groups)
    title = label(DATA['news_title'])
    return f'<header class="page-intro"><p class="eyebrow">{e(person_name())} · {e(title)}</p><h1>{e(title)}</h1>{blocks(DATA["news_intro"])}<nav class="section-nav" aria-label="{label("News by year")}">{year_links}</nav></header>{sections}'

def redirect_page(target, title):
    return f'''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><meta http-equiv="refresh" content="0;url={e(target)}"><title>{e(title)}</title></head>
<body><p>{link(title, target)}</p></body></html>
'''

def main():
    global DATA, PROFILE, LANGUAGE
    # Render everything before writing so a malformed Markdown edit leaves the
    # last successful preview intact.
    rendered = {}
    page_views = [('Home', 'home', home_page), ('Research', 'research', research_page), ('News', 'news', news_page)]
    for LANGUAGE in ('en', 'zh'):
        DATA = load_site(ROOT, language=LANGUAGE)
        PROFILE = DATA['profile'].copy()
        PROFILE['cv'] = versioned_asset_href(PROFILE['cv'])
        prefix = 'zh/' if LANGUAGE == 'zh' else ''
        for title, slug, view in page_views:
            rendered[prefix + PAGE_FILES[slug]] = document(title, slug, view())
        if LANGUAGE == 'en':
            redirects = [('publications', '../research.html', 'Research'),
                         ('news', '../news.html', 'News'),
                         ('cv', '../' + PROFILE['cv'], 'CV PDF')]
            for directory, target, title in redirects:
                rendered[f'{directory}/index.html'] = redirect_page(target, f'{title} — {PROFILE["name"]}')
    for path, html in rendered.items():
        destination = ROOT / path
        destination.parent.mkdir(exist_ok=True)
        temporary = destination.with_suffix('.html.tmp')
        temporary.write_text(html, encoding='utf-8')
        temporary.replace(destination)
        print(f'Built {path}')

if __name__ == '__main__':
    try:
        main()
    except (ContentError, OSError) as exc:
        print(f'Build stopped: {exc}', file=sys.stderr)
        sys.exit(1)
