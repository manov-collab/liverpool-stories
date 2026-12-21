"""Build stats.json (fixtures, results, Premier League and Champions League tables, squad) from ESPN's public JSON.

Usage: python -I tools/stats.py            (run from the repo root)
The file is rewritten only when the data changed, so an hourly run does not make empty commits.
Prints "stats: updated" or "stats: unchanged".
"""
import json, os, sys, urllib.request
from datetime import datetime, timedelta, timezone

TEAM = '364'  # Liverpool on ESPN
BASE = 'https://site.api.espn.com/apis'
COMPS = [('eng.1', 'Premier League'), ('uefa.champions', 'Champions League'),
         ('eng.fa', 'FA Cup'), ('eng.league_cup', 'League Cup')]
OUT = 'stats.json'


def get(url):
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 (liverpool-stories stats)'})
    with urllib.request.urlopen(req, timeout=25) as r:
        return json.load(r)


def last_sunday(year, month):
    d = datetime(year, month + 1, 1, tzinfo=timezone.utc) - timedelta(days=1) if month < 12 else datetime(year, 12, 31, tzinfo=timezone.utc)
    return d - timedelta(days=(d.weekday() + 1) % 7)


def uk(dt):
    """UTC -> UK local time (BST from the last Sunday of March to the last Sunday of October, 01:00 UTC)."""
    start = last_sunday(dt.year, 3).replace(hour=1)
    end = last_sunday(dt.year, 10).replace(hour=1)
    return dt + timedelta(hours=1) if start <= dt < end else dt


def parse(iso):
    return datetime.strptime(iso.replace('Z', ''), '%Y-%m-%dT%H:%M').replace(tzinfo=timezone.utc)


def score_of(c):
    s = c.get('score')
    if isinstance(s, dict):
        return s.get('displayValue'), s.get('shootoutScore')
    return s, None


def matches():
    seen, out = set(), []
    for lg, name in COMPS:
        for fx in ('', '?fixture=true'):
            try:
                d = get(f'{BASE}/site/v2/sports/soccer/{lg}/teams/{TEAM}/schedule{fx}')
            except Exception as e:  # a competition the club is not in returns nothing useful
                print(f'warn: {lg}{fx}: {e}', file=sys.stderr)
                continue
            for e in d.get('events', []):
                if e['id'] in seen:
                    continue
                seen.add(e['id'])
                c = e['competitions'][0]
                st = (c.get('status') or e.get('status') or {}).get('type', {})
                us = next((t for t in c['competitors'] if t['id'] == TEAM), None)
                them = next((t for t in c['competitors'] if t['id'] != TEAM), None)
                if not us or not them:
                    continue
                dt = parse(e['date'])
                m = {'id': e['id'], 'utc': e['date'], 'comp': name, 'opp': them['team'].get('shortDisplayName') or them['team'].get('displayName'),
                     'ha': 'H' if us.get('homeAway') == 'home' else 'A', 'done': bool(st.get('completed')),
                     'state': st.get('name', '')}
                if m['done']:
                    a, a_so = score_of(us)
                    b, b_so = score_of(them)
                    m['score'] = f'{a}\u2013{b}'
                    if a_so is not None and b_so is not None:
                        m['pens'] = f'{int(a_so)}\u2013{int(b_so)}'
                    m['res'] = 'W' if us.get('winner') else 'L' if them.get('winner') else 'D'
                m['dt'] = dt
                out.append(m)
    out.sort(key=lambda m: m['dt'])
    return out


def match_row(m):
    t = uk(m['dt'])
    row = {'date': t.strftime('%a %d %b').replace(' 0', ' '), 'opp': m['opp'], 'ha': m['ha'], 'comp': m['comp']}
    if m['done']:
        row.update(score=m['score'], res=m['res'])
        if m.get('pens'):
            row['note'] = 'pens ' + m['pens']
    else:
        row['time'] = t.strftime('%H:%M')
        if m['state'] in ('STATUS_POSTPONED', 'STATUS_CANCELED'):
            row['time'] = 'Postp.'
    return row


def ordinal(n):
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


# zone code (left edge colour in the player): 1 teal, 2 gold, 3 red; checked in this order
PL_ZONES = [(1, 'champions league', 'Champions League'), (2, 'europa', 'Europa / Conference League'),
            (2, 'conference', 'Europa / Conference League'), (3, 'relegat', 'relegation')]
UCL_ZONES = [(1, 'round of 16', 'round of 16'), (2, 'playoff', 'knockout play-offs'), (3, 'eliminated', 'out')]


def standings(league, zones):
    d = get(f'{BASE}/v2/sports/soccer/{league}/standings')
    rows, used = [], {}
    for e in d['children'][0]['standings']['entries']:
        st = {x['name']: x.get('displayValue') for x in e['stats']}
        desc = ((e.get('note') or {}).get('description') or '').lower()
        z = next(((c, label) for c, key, label in zones if key in desc), (0, ''))
        if z[0]:
            used[z[0]] = z[1]
        rows.append({'n': int(st.get('rank') or 0), 'team': e['team'].get('shortDisplayName') or e['team']['displayName'],
                     'v': [st.get('gamesPlayed'), st.get('pointDifferential'), st.get('points')],
                     'hl': e['team']['id'] == TEAM, 'z': z[0], 'gf': st.get('pointsFor')})
    rows.sort(key=lambda r: r['n'])
    colour = {1: 'teal', 2: 'gold', 3: 'red'}
    return rows, [f'{colour[c]}: {used[c]}' for c in sorted(used)]


def roster_stats(league):
    """Liverpool players with their stats in one competition."""
    d = get(f'{BASE}/site/v2/sports/soccer/{league}/teams/{TEAM}/roster')
    players = []
    for a in d.get('athletes', []):
        st = {}
        for c in ((a.get('statistics') or {}).get('splits') or {}).get('categories', []):
            for x in c.get('stats', []):
                st[x['name']] = x.get('value')
        players.append({'name': a['displayName'], 'no': a.get('jersey') or '', 'pos': (a.get('position') or {}).get('abbreviation') or '',
                        'age': a.get('age'), 'nat': a.get('citizenship') or '', 'apps': st.get('appearances'),
                        'goals': st.get('totalGoals') or 0, 'ast': st.get('goalAssists') or 0})
    return players


def scorers(league, name, total=None):
    """Slides: the competition's top scorers, then Liverpool's own scorers in it. Empty list if ESPN fails."""
    s = []
    try:
        d = get(f'{BASE}/site/v2/sports/soccer/{league}/statistics')
        cat = next(c for c in d.get('stats', []) if c.get('name') == 'goalsLeaders')
        rows, prev, rank = [], None, 0
        for i, l in enumerate(cat.get('leaders', [])):
            a = l.get('athlete') or {}
            team = a.get('team') or {}
            g = int(l.get('value') or 0)
            if g != prev:
                rank, prev = i + 1, g
            if i >= 10:
                break
            rows.append({'n': rank, 'name': a.get('displayName', ''), 'club': team.get('shortDisplayName') or team.get('displayName') or '',
                         'value': g, 'hl': team.get('id') == TEAM})
        if rows:
            s.append({'kind': 'table', 'title': f'{name} top scorers', 'rows': rows})
    except Exception as e:
        print(f'warn: {league} leaders: {e}', file=sys.stderr)
    try:
        ps = sorted([p for p in roster_stats(league) if p['goals']], key=lambda p: (-p['goals'], -p['ast']))
        if ps:
            rows, prev, rank = [], None, 0
            for i, p in enumerate(ps[:10]):
                if p['goals'] != prev:
                    rank, prev = i + 1, p['goals']
                apps = int(p['apps'] or 0)
                rows.append({'n': rank, 'name': p['name'], 'club': f"{apps} app{'s' if apps != 1 else ''}, {int(p['ast'])} assist{'s' if p['ast'] != 1 else ''}",
                             'value': int(p['goals'])})
            credited = int(sum(p['goals'] for p in ps))
            total = int(total) if str(total or '').isdigit() else credited
            sl = {'kind': 'table', 'title': f"Liverpool's {name} goals: {total}", 'rows': rows}
            if total > credited:
                k = total - credited
                sl['note'] = f"{k} goal{'s' if k > 1 else ''} not credited to a current squad player: an own goal or a player who has left."
            s.append(sl)
    except Exception as e:
        print(f'warn: {league} roster: {e}', file=sys.stderr)
    return s


def chunks(xs, n):
    return [xs[i:i + n] for i in range(0, len(xs), n)]


def build():
    ms = matches()
    played = [m for m in ms if m['done']]
    upcoming = [m for m in ms if not m['done']]

    stories = []
    # fixtures
    nxt = upcoming[:10]
    if nxt:
        s = []
        for i, part in enumerate(chunks(nxt, 5)):
            s.append({'kind': 'matches', 'title': 'Next matches' if i == 0 else 'After that',
                      'rows': [match_row(m) for m in part], 'note': 'Kick-off times are UK time.'})
        n0 = nxt[0]
        stories.append({'id': 'stats-fixtures', 'title': 'Fixtures', 'slides': s,
                        'summary': f"Next: {n0['opp']} ({n0['ha']}), {match_row(n0)['date']}"})
    # results
    last = played[::-1][:10]
    if last:
        s = []
        for i, part in enumerate(chunks(last, 5)):
            s.append({'kind': 'matches', 'title': 'Latest results' if i == 0 else 'Before that',
                      'rows': [match_row(m) for m in part]})
        w = sum(m['res'] == 'W' for m in played); d_ = sum(m['res'] == 'D' for m in played); l_ = sum(m['res'] == 'L' for m in played)
        s.append({'kind': 'bars', 'title': f'Season so far: {len(played)} games, all competitions',
                  'items': [{'label': 'Won', 'value': w}, {'label': 'Drawn', 'value': d_}, {'label': 'Lost', 'value': l_}]})
        l0 = last[0]
        stories.append({'id': 'stats-results', 'title': 'Results', 'slides': s,
                        'summary': f"Last: {l0['res']} {l0['score']} vs {l0['opp']}"})
    # Premier League table
    rows, legend = standings('eng.1', PL_ZONES)
    me = next((r for r in rows if r['hl']), None)
    s = [{'kind': 'standings', 'title': 'Premier League ' + ('table' if i == 0 else 'table, continued'), 'cols': ['P', 'GD', 'Pts'], 'rows': part, 'legend': legend}
         for i, part in enumerate(chunks(rows, 10))]
    if me:
        top = rows[0]
        s.insert(0, {'kind': 'stat', 'value': f"{me['n']}", 'label': 'Liverpool in the Premier League table',
                     'note': f"{me['v'][2]} points from {me['v'][0]} games, {int(top['v'][2]) - int(me['v'][2])} behind {top['team']}" if me is not top else f"{me['v'][2]} points from {me['v'][0]} games, top of the table"})
    s += scorers('eng.1', 'Premier League', me['gf'] if me else None)
    stories.append({'id': 'stats-table', 'title': 'Premier League', 'slides': s,
                    'summary': f"{ordinal(me['n'])}, {me['v'][2]} pts" if me else ''})
    # Champions League league phase
    try:
        rows, legend = standings('uefa.champions', UCL_ZONES)
    except Exception as e:  # out of the competition or no league phase this season
        print(f'warn: uefa.champions standings: {e}', file=sys.stderr)
        rows = []
    me = next((r for r in rows if r['hl']), None)
    if me:
        s = [{'kind': 'stat', 'value': f"{me['n']}", 'label': 'Liverpool in the Champions League league phase',
              'note': f"{me['v'][2]} points from {me['v'][0]} games. The top eight go straight to the round of 16, 9th to 24th play off."}]
        s += [{'kind': 'standings', 'title': 'Champions League ' + ('table' if i == 0 else 'table, continued'), 'cols': ['P', 'GD', 'Pts'], 'rows': part, 'legend': legend}
              for i, part in enumerate(chunks(rows, 12))]
        s += scorers('uefa.champions', 'Champions League', me['gf'])
        stories.append({'id': 'stats-ucl', 'title': 'Champions League', 'slides': s,
                        'summary': f"{ordinal(me['n'])} in the league phase, {me['v'][2]} pts"})
    # squad
    d = get(f'{BASE}/site/v2/sports/soccer/eng.1/teams/{TEAM}/roster')
    players = []
    for a in d.get('athletes', []):
        st = {}
        for c in ((a.get('statistics') or {}).get('splits') or {}).get('categories', []):
            for x in c.get('stats', []):
                st[x['name']] = x.get('value')
        players.append({'name': a['displayName'], 'no': a.get('jersey') or '', 'pos': (a.get('position') or {}).get('abbreviation') or '',
                        'age': a.get('age'), 'nat': a.get('citizenship') or '', 'apps': st.get('appearances'),
                        'goals': st.get('totalGoals') or 0, 'ast': st.get('goalAssists') or 0})
    s = []
    top = sorted([p for p in players if p['goals']], key=lambda p: (-p['goals'], -p['ast']))[:1]
    makers = sorted([p for p in players if p['ast']], key=lambda p: (-p['ast'], -p['goals']))[:5]
    if makers:
        s.append({'kind': 'bars', 'title': 'Premier League assists', 'items': [{'label': p['name'], 'value': int(p['ast'])} for p in makers]})
    groups = [('G', 'Goalkeepers'), ('D', 'Defenders'), ('M', 'Midfielders'), ('F', 'Forwards')]
    for code, label in groups:
        ps = sorted([p for p in players if p['pos'] == code], key=lambda p: int(p['no']) if str(p['no']).isdigit() else 999)
        for i, part in enumerate(chunks(ps, 7)):
            s.append({'kind': 'table', 'title': label + (' (cont.)' if i else '') + ' \u00b7 PL apps',
                      'rows': [{'n': p['no'], 'name': p['name'], 'club': ', '.join(x for x in [p['nat'], f"{p['age']}" if p['age'] else ''] if x),
                                'value': int(p['apps']) if p['apps'] is not None else '\u2013'} for p in part]})
    stories.append({'id': 'stats-squad', 'title': 'Squad', 'slides': s,
                    'summary': f"{len(players)} players" + (f", top scorer {top[0]['name'].split()[-1]} ({int(top[0]['goals'])})" if top else '')})
    for st in stories:
        st.update(type='stats', tags=['Stats'])
    return stories


def main():
    stories = build()
    old = None
    if os.path.exists(OUT):
        try:
            old = json.load(open(OUT, encoding='utf-8'))
        except Exception:
            old = None
    # compare without the timestamps
    if old and [{k: v for k, v in s.items() if k != 'published'} for s in old.get('stories', [])] == stories:
        print('stats: unchanged')
        return
    now = datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    for st in stories:
        st['published'] = now
    data = {'updated': now, 'source': 'ESPN', 'stories': stories}
    with open(OUT, 'w', encoding='utf-8', newline='\n') as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    print('stats: updated')


if __name__ == '__main__':
    main()
