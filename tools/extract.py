import sys,re,json
s=open(sys.argv[1],encoding='utf-8',errors='replace').read()
d=json.loads(re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>',s,re.S).group(1))
pp=d['props']['pageProps']
n=pp.get('news') or pp.get('post') or {}
def t(v):
    if isinstance(v,dict): return v.get('en') or v.get('defaultValue') or ''
    return v or ''
print('KIND','news' if pp.get('news') else 'post','ID',n.get('id')); print('TITLE',t(n.get('title'))); print('LINK',re.findall(r'property="og:url" content="([^"]*)"',s)[:1])
print('TIME',n.get('publicationTime'))
a=n.get('author'); a=a[0] if isinstance(a,list) and a else a
print('AUTHOR',((a or {}).get('user') or {}).get('name')); print('BLOG',t((n.get('blog') or {}).get('title')))
mp=n.get('mainPhoto') or {}; print('PHOTO',mp.get('url'),'|',mp.get('source'),'|',t(mp.get('description')))
print('TAGS',[t(x.get('title')) for x in n.get('tags') or [] if isinstance(x,dict)]); print('SOURCE',n.get('source'))
for b in pp.get('parsedArticle') or []:
    if not isinstance(b,dict): continue
    ty=b.get('type'); v=b.get('value') or {}
    if ty in('ad','relatedContent'): continue
    if isinstance(v,dict) and 'elements' in v:
        print(f'[{ty}]',''.join((e.get('value') or {}).get('text','') if isinstance(e.get('value'),dict) else '?' for e in v['elements']))
    else: print(f'[{ty}]',json.dumps(v,ensure_ascii=False)[:1200])
