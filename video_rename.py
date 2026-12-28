"""Rename movie and TV downloads into one consistent, Plex-friendly style.

    python video_rename.py                           dry run on D:\\Movies and D:\\TV
    python video_rename.py --apply                   rename (refuses on collisions or open questions)
    python video_rename.py --answer "KEY=VALUE"      answer a listed question without prompting
    python video_rename.py --undo journals\\<file>    put a previous run back
    python video_rename.py --movies X --tv Y         other folders

Movies:  Name (YEAR)(RES).ext, or Name (YEAR) (Edition)(RES).ext, flat in the movies folder;
         a folder of two or more movies stays as 'Name Collection/'.
TV:      Show (Year)/Season N (Year)/Show - S01E01 - Title (RES).ext

The filename is the source of truth. Anything it does not say (a show's year, which name
to use when the folder and the files disagree) is asked, and the answer is saved in
video_rename_rulings.json so it is never asked twice.
"""
import argparse
import json
import os
import re
import struct
import sys
import unicodedata
from collections import Counter
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
RULINGS = os.path.join(HERE, 'video_rename_rulings.json')
JOURNALS = os.path.join(HERE, 'journals')

VIDEO = {'.mkv', '.mp4', '.m4v', '.avi', '.mov', '.webm', '.wmv', '.mpg', '.mpeg', '.ts'}
SIDECAR = {'.srt', '.ass', '.ssa', '.sub', '.idx', '.vtt'}       # move with their video
EXTRAS_DIRS = {'extras', 'featurettes', 'behind the scenes', 'deleted scenes', 'interviews',
               'scenes', 'shorts', 'trailers', 'other'}
RESOLUTIONS = ('2160p', '1440p', '1080p', '720p', '576p', '480p')

# Editions kept, canonical spelling first. Anything else (Commentary, Dubbed) is dropped.
EDITIONS = [
    ("Director's Cut", r"director'?s[ .]cut"),
    ('Special Edition', r'special[ .]edition'),
    ('Final Cut', r'final[ .]cut'),
    ('Extended', r'extended(?:[ .](?:cut|edition))?'),
    ('Uncensored', r'uncensored'),
    ('Remastered', r'remastered'),
    ('Unrated', r'unrated'),
    ('Theatrical', r'theatrical(?:[ .](?:cut|edition))?'),
    ('Despecialized', r'despecialized'),
    ('Uncut', r'uncut'),
]
EDITION_RE = [(name, re.compile(rf'(?<![a-z]){pat}(?![a-z])', re.I)) for name, pat in EDITIONS]

# Release junk. STRONG tokens never occur in a title, so everything from the first one is cut.
# WEAK ones are also ordinary words ("The Web", "Opus"), so they are only stripped when they
# trail at the very end, after the strong cut, and only in tag casing.
STRONG = re.compile(
    r'(?<![A-Za-z0-9])(?:\d{3,4}[pi]|4k|web[ .-]?(?:dl|rip)|blu[ .-]?ray|bdrip|brrip|dvdrip|hdtv|hdrip|'
    r'remux|x26[45]|h[ .]?26[45]|hevc|avc|xvid|divx|10[ .-]?bits?|ddp?[ .]?\d[ .]\d|dts(?:-hd)?|'
    r'truehd|atmos|aac\d?(?:[ .]\d[ .]\d)?|e?ac3|yts(?:\.mx)?|rarbg)(?![A-Za-z0-9])', re.I)
WEAK_TAGS = ('web', 'dvd', 'uhd', 'hdr', 'hdr10', 'dv', 'nf', 'amzn', 'dsnp', 'hmax', 'atvp', 'pcok',
             'hulu', 'proper', 'repack', 'internal', 'multi', 'flac', 'opus')
# Tags are written WEB or web; a capitalized 'Web' is a title word, so it never matches.
WEAK = re.compile(r'[\s.-]+(?:' + '|'.join(f'{t.upper()}|{t}' for t in WEAK_TAGS) + r'|\d[ .]\d)$')

SMALL_WORDS = {'a', 'an', 'the', 'of', 'in', 'on', 'at', 'to', 'for', 'and', 'or', 'but', 'nor',
               'with', 'from', 'by', 'vs', 'as'}

HOUSE_MOVIE = re.compile(r'^(?P<title>.+?) \((?P<year>(?:19|20)\d\d)\)(?:\((?P<res>\d{3,4}p)\))?$')
YEAR = re.compile(r'(?<![\dA-Za-z])[(\[]?((?:19|20)\d\d)[)\]]?(?![\dA-Za-z])')
HOUSE_FOLDER = re.compile(r'^(?P<name>.+?) \((?P<year>(?:19|20)\d\d)\)$')
SEASON_FOLDER = re.compile(r'^(?:.*?\b)?(?:season|series|s)[ ._-]?(?P<n>\d{1,4})(?:\D.*?\((?P<year>(?:19|20)\d\d)\)|\D.*)?$', re.I)
FOLDER_SEASON_TAIL = re.compile(r'[\s._-]*(?:\(|\[)?\b(?:season|series|s)[ ._-]?\d{1,2}\b.*$', re.I)

# Episode markers, most specific first. A segment letter must be tight against the digits
# (S01E01a), or "S02E08 A Question of Rope" loses its "A".
EP_MARKERS = [
    ('se', re.compile(r'(?<![A-Za-z0-9])S(?P<s>\d{1,4})[ .]?E(?P<e>\d{1,3})(?:(?P<seg>[a-d])(?![A-Za-z]))?'
                      r'(?:[ .]?-?[ .]?E(?P<e2>\d{1,3}))?(?![0-9])(?:v\d(?![A-Za-z0-9]))?', re.I)),   # S02E01v2: release version
    ('words', re.compile(r'\b(?:season|series)[ .]?(?P<s>\d{1,2})[ .,-]*episode[ .]?(?P<e>\d{1,3})\b', re.I)),
    ('x', re.compile(r'(?<![\dA-Za-z])(?P<s>\d{1,2})x(?P<e>\d{2,3})(?![\d])', re.I)),
    ('sxx', re.compile(r'(?:^|(?<=[\s._-]))(?P<s>\d)(?P<e>\d\d)(?=$|[\s._-])')),   # 101 in Season 1
    ('e', re.compile(r'(?:^|(?<=[\s._-]))(?:e|ep|episode)[ .]?(?P<e>\d{1,3})(?=$|[\s._-])', re.I)),
    ('abs', re.compile(r'(?<=\s)-\s(?P<e>\d{2,3})(?:v\d)?(?=\s*(?:\[|\(|$))')),   # '[Grp] Show - 13v2 [CRC]'
    ('epabs', re.compile(r'(?<=\s)-\s(?:episode|ep)\s?(?P<e>\d{1,3})(?:v\d)?(?=\s*(?:\[|\(|$))', re.I)),  # 'Show - Episode 01 [BD]'
    ('of', re.compile(r'(?<![A-Za-z0-9])(?P<e>\d{1,2})of\d{1,2}(?![A-Za-z0-9])', re.I)),   # miniseries, 'Show.1of3'
]


# ---------------------------------------------------------------------------- text

def sanitize(s):
    """Make a string a legal, clean filename part (Windows, SMB and ext4)."""
    s = ''.join(c for c in s if unicodedata.category(c) not in ('Cf', 'Cc'))
    s = unicodedata.normalize('NFC', s)
    s = s.replace(':', ' - ').replace('/', ' - ').replace('\\', ' - ')
    s = re.sub(r'[?*"<>|]', '', s)
    s = re.sub(r'\s*-\s*-\s*', ' - ', s)
    s = re.sub(r'\s+', ' ', s).strip(' -')
    return s.lstrip('.')                                   # a leading dot hides the file on ext4


def despace(stem):
    """Scene names use dots or underscores for spaces. Returns (text, was_dotted)."""
    if ' ' in re.sub(r'\[[^\]]*\]', '', stem).strip():    # a spaced '[GRP.AA - GRP.BB]' tag doesn't count
        return stem.replace('_', ' '), False
    return re.sub(r'[._]', ' ', stem), True


def scene_case(title):
    """Scene names capitalize every word: lower the small ones, but never the first or last."""
    words = title.split(' ')
    return ' '.join(w.lower() if 0 < i < len(words) - 1 and w.lower() in SMALL_WORDS and w[:1].isupper()
                    else w for i, w in enumerate(words))


def cut_junk(text):
    m = STRONG.search(text)
    if not m:
        return text
    text = text[:m.start()].rstrip(' .-')
    while (w := WEAK.search(text)):
        text = text[:w.start()].rstrip(' .-')
    return text


def norm_key(s):
    """Loose comparison key for show names: case, punctuation, '&', leading article."""
    s = unicodedata.normalize('NFKD', s).encode('ascii', 'ignore').decode().lower()
    s = s.replace('&', ' and ')
    s = re.sub(r'[^a-z0-9]+', ' ', s).strip()
    return re.sub(r'^the ', '', s)


# ---------------------------------------------------------------------------- resolution

def _vint(f, keep_marker):
    b = f.read(1)
    if not b:
        raise EOFError
    n = next(i for i in range(8) if b[0] & (0x80 >> i)) + 1
    v = b[0] if keep_marker else b[0] & (0xFF >> n)
    for c in f.read(n - 1):
        v = (v << 8) | c
    return v


def mkv_size(path):
    containers = {0x18538067, 0x1654AE6B, 0xAE, 0xE0}    # Segment, Tracks, TrackEntry, Video
    with open(path, 'rb') as f:
        w = h = None
        while True:
            eid, size = _vint(f, True), _vint(f, False)
            if eid in containers:
                continue
            if eid == 0x1F43B675:                        # first Cluster: headers are over
                return None
            if eid in (0xB0, 0xBA):                      # PixelWidth, PixelHeight
                v = int.from_bytes(f.read(size), 'big')
                w, h = (v, h) if eid == 0xB0 else (w, v)
                if w and h:
                    return w, h
            else:
                f.seek(size, 1)


def avi_size(path):
    with open(path, 'rb') as f:
        head = f.read(4096)
    i = head.find(b'avih')
    if head[:4] != b'RIFF' or i < 0:
        return None
    return struct.unpack('<II', head[i + 40:i + 48])


def mp4_size(path):
    """Width/height from the first video track's tkhd box; moov may sit at the end."""
    with open(path, 'rb') as f:
        end = os.fstat(f.fileno()).st_size
        pos = 0
        while pos + 8 <= end:
            f.seek(pos)
            size, kind = struct.unpack('>I4s', f.read(8))
            if size == 1:
                size = struct.unpack('>Q', f.read(8))[0]
            elif size == 0:
                size = end - pos
            if kind == b'moov':
                moov = f.read(min(size, 64 << 20))
                i = 0
                while (i := moov.find(b'tkhd', i + 1)) > 0:
                    box = moov[i - 4:i - 4 + struct.unpack('>I', moov[i - 4:i])[0]]
                    w, h = struct.unpack('>II', box[-8:])
                    if w and h:
                        return w >> 16, h >> 16
                return None
            if size < 8:
                return None
            pos += size
    return None


def resolution(path):
    """House label from the file's own header, judged on width too so letterboxed
    1920x800 is still 1080p. Falls back to the filename; None if neither says."""
    ext = os.path.splitext(path)[1].lower()
    reader = {'.mkv': mkv_size, '.webm': mkv_size, '.avi': avi_size,
              '.mp4': mp4_size, '.m4v': mp4_size, '.mov': mp4_size}.get(ext)
    wh = None
    if reader:
        try:
            wh = reader(path)
        except (EOFError, StopIteration, OSError, struct.error):
            wh = None
    if wh:
        w, h = wh
        for label, mw, mh in ((
                '2160p', 3200, 1800), ('1440p', 2400, 1300), ('1080p', 1700, 1000),
                ('720p', 1200, 700), ('576p', 1000, 560)):
            if w >= mw or h >= mh:
                return label
        return '480p'                                    # anything smaller collapses to 480p
    name = os.path.basename(path)
    if m := re.search(r'(?<!\d)(2160|1440|1080|720|576|480)[pi](?![a-z])', name, re.I):
        return m[1] + 'p'
    if re.search(r'(?<![a-z])(?:4k|uhd)(?![a-z])', name, re.I):
        return '2160p'
    return None


# ---------------------------------------------------------------------------- parsing

def find_edition(text):
    for name, rx in EDITION_RE:
        if rx.search(text):
            return name
    return None


def parse_movie(stem):
    """-> dict(title, year, edition) from a filename stem. year may be None."""
    if m := HOUSE_MOVIE.match(stem):                      # already house style
        title, edition = m['title'], None
        if e := re.match(r'^(?P<t>.+) \((?P<ed>[^()]+)\)$', title):
            if find_edition(e['ed']) == e['ed']:
                title, edition = e['t'], e['ed']
        return {'title': title, 'year': int(m['year']), 'edition': edition}
    text, dotted = despace(stem)
    text = re.sub(r'^\s*\[[^\]]*\]\s*', '', text)          # leading [Group]
    text = re.sub(r'^\d{1,2}(?:\.\d{1,3})*\.\s+', '', text)   # leading pack number '01.01. '
    years = [m for m in YEAR.finditer(text) if text[:m.start()].strip(' -([')]
    if years:
        y = years[-1]
        title, rest, year = text[:y.start()], text[y.end():], int(y[1])
    else:                                                  # drop '(CR WEB AVC 1080p AAC)' whole, then cut
        text = re.sub(r'\((?:[^()]*\b(?:\d{3,4}p|x26[45]|web)\b[^()]*)\)', ' ', text, flags=re.I)
        title, rest, year = cut_junk(text), text, None
    edition = find_edition(rest) or find_edition(title)
    if edition:
        for name, rx in EDITION_RE:
            if name == edition:
                title = rx.sub('', title)
    title = re.sub(r'\[[^\]]*\]|\((?:[^()]*\b(?:\d{3,4}p|x26[45]|web)\b[^()]*)\)', '', title, flags=re.I)
    title = sanitize(title.strip(' -.([')).strip()
    return {'title': scene_case(title) if dotted else title, 'year': year, 'edition': edition}


def collection_name(folder):
    """'Harbor Night Collection 1985-2013 1080p BluRay' -> 'Harbor Night Collection'."""
    text, dotted = despace(folder)
    text = re.sub(r'^\s*\[[^\]]*\]\s*', '', text)          # leading [Group]
    text = cut_junk(text)
    text = re.sub(r'\s*[(\[]?(?:19|20)\d\d\s*-\s*(?:19|20)\d\d[)\]]?.*$', '', text)   # 1985-2013 onward
    text = re.sub(r'\s*[(\[]?(?:19|20)\d\d[)\]]?$', '', text)                         # trailing year
    text = sanitize(text.strip(' -.(['))
    if dotted:
        text = scene_case(text)
    return text if re.search(r'(?<![a-z])collection(?![a-z])', text, re.I) else f'{text} Collection'


def clean_ep_title(raw, dotted, ep):
    t = raw.translate({c: c - 0xFEE0 for c in range(0xFF01, 0xFF5F)})   # YouTube's full-width ｜ ？
    t = re.sub(r'\s*\|\s*Full Episode\s*$', '', t, flags=re.I)
    t = re.sub(r'\s*\[\s*Part[ .]?(\d+)\s*\]', r' (Part \1)', t, flags=re.I)
    for g in re.finditer(r'\([^()]*\)|\[[^\]]*\]', t):     # '(1080p WEB-DL x265 Grp)', '[WEBDL-1080p]-GRP'
        if STRONG.search(g[0]):
            t = t[:g.start()]                              # cut it and everything after it
            break
    t = re.sub(r'\[[^\]]*\]', '', t)                       # [Group], [CRC32]
    t = re.sub(r'\((?:2160|1440|1080|720|576|480)p\)', '', t)
    t = cut_junk(t)
    t = re.sub(r'\(\s*\)', '', t)
    t = t.strip(' -_').lstrip('.')                       # keep a trailing 'Sunday...'
    if m := re.fullmatch(r"'(.+)'|\"(.+)\"", t):            # Quiz Night's 'Last one.'
        t = (m[1] or m[2]).strip()
        t = re.sub(r'(?<!\.)\.$', '', t)                   # its period goes, an ellipsis stays
    if re.fullmatch(rf'(?:episode|ep)[ .]?0*{ep}', t, re.I):   # "Episode N" is never a title
        t = ''
    t = sanitize(t)
    return scene_case(t) if dotted and t else t


def parse_episode(stem, folder_season):
    """-> dict(prefix, season, episode, episode2, segment, title) or None."""
    text, dotted = despace(stem)
    text = re.sub(r'^\s*\[[^\]]*\]\s*', '', text)
    for kind, rx in EP_MARKERS:
        for m in rx.finditer(text):
            gd = m.groupdict()
            if kind == 'sxx' and (folder_season is None or int(gd['s']) != folder_season
                                  or int(gd['e']) == 0):
                continue                                   # 101 only counts inside Season 1; not 'Team Zero 100'
            if kind == 'e' and folder_season is None:
                continue
            season = int(gd['s']) if gd.get('s') else folder_season   # 'abs'/'epabs' outside a season folder: None
            if kind == 'of' and season is None:
                season = 1                                 # a '1of3' miniseries is one season
            prefix = sanitize(text[:m.start()].strip(' -._'))
            return {'prefix': prefix, 'season': season, 'episode': int(gd['e']),
                    'episode2': int(gd['e2']) if gd.get('e2') else None,
                    'segment': gd.get('seg') or '',
                    'title': clean_ep_title(text[m.end():], dotted, int(gd['e']))}
    return None


def season_of_folder(name):
    """'Season 2' / 'Season 2 (1997)' / 'S02' / 'Specials' -> (number, year or None)."""
    if re.fullmatch(r'specials?(?: \(\d{4}\))?', name, re.I):
        return 0, None
    if m := SEASON_FOLDER.match(name):
        return int(m['n']), int(m['year']) if m['year'] else None
    return None, None


def show_from_folder(name):
    """Top-level TV folder -> (name, year or None). 'Copper Lake - Season 1' -> Copper Lake."""
    if m := HOUSE_FOLDER.match(name):
        return m['name'], int(m['year'])
    text, _ = despace(name)
    text = FOLDER_SEASON_TAIL.sub('', text)
    text = cut_junk(text)
    text = re.sub(r'\[[^\]]*\]', '', text)
    year = None
    if m := re.search(r'\((?P<y>(?:19|20)\d\d)\)\s*$', text):
        year, text = int(m['y']), text[:m.start()]
    return sanitize(text), year


# ---------------------------------------------------------------------------- rulings

def load_rulings():
    if os.path.exists(RULINGS):
        with open(RULINGS, encoding='utf-8') as f:
            r = json.load(f)
    else:
        r = {}
    for k in ('shows', 'movie_titles', 'movie_years', 'resolutions'):
        r.setdefault(k, {})
    return r


def save_rulings(r):
    with open(RULINGS, 'w', encoding='utf-8') as f:
        json.dump(r, f, indent=2, ensure_ascii=False)
        f.write('\n')


def find_show(rulings, *names):
    keys = {norm_key(n) for n in names if n}
    for show, info in rulings['shows'].items():
        if keys & {norm_key(show), *(norm_key(a) for a in info.get('aliases', []))}:
            return show
    return None


class Question:
    """One thing the files don't say. answer(text) stores the reply in the rulings."""
    def __init__(self, key, text, choices, answer):
        self.key, self.text, self.choices, self.answer = key, text, choices, answer


def show_question(rulings, top, candidates, folder_year, aliases):
    """Unknown show: one question for its name (if folder and files disagree) and start year."""
    def answer(name, year):
        rulings['shows'][sanitize(name)] = {'year': int(year), 'aliases': aliases}
    hint = f'  (folder says {folder_year})' if folder_year else ''
    if len(candidates) > 1:
        text = f"New show in '{top}': folder says '{candidates[0]}', files say '{candidates[1]}'. Name and start year?"
    else:
        text = f"New show '{candidates[0]}': what year did it start?{hint}"
    q = Question(f'show|{top}', text, candidates, answer)
    q.folder_year = folder_year
    return q


# ---------------------------------------------------------------------------- planning

def walk(root):
    for dirpath, dirs, files in os.walk(root):
        dirs[:] = sorted(d for d in dirs if not d.startswith(('@', '.', '#')) and d != 'System Volume Information')
        for fn in sorted(files):
            yield os.path.join(dirpath, fn).replace('\\', '/')


def sidecars(video, all_files):
    """Subtitles beside a video sharing its stem: Movie.srt, Movie.en.srt, Movie.en.forced.srt."""
    stem = os.path.splitext(video)[0]
    out = []
    for f in all_files:
        base, ext = os.path.splitext(f)
        if ext.lower() in SIDECAR and (base == stem or base.startswith(stem + '.')):
            out.append((f, base[len(stem):] + ext))       # keep '.en' etc.
    return out


def plan_movies(root, rulings, questions):
    rows, files = [], list(walk(root))
    used = set()

    def is_sample(stem):
        return re.search(r'(?<![a-z])sample(?![a-z])', stem, re.I)

    def top_folder(path):
        parts = os.path.relpath(path, root).replace('\\', '/').split('/')
        return parts[0] if len(parts) > 1 else None

    # A top-level folder holding two or more movies is a collection: it stays, named
    # 'Name Collection', and its movies are renamed inside it. A lone movie's folder is flattened.
    counts = Counter(top_folder(p) for p in files
                     if os.path.splitext(p)[1].lower() in VIDEO and not is_sample(os.path.basename(p)))
    for path in files:
        stem, ext = os.path.splitext(os.path.basename(path))
        if ext.lower() not in VIDEO:
            continue
        if is_sample(stem):
            rows.append({'kind': 'IGNORED', 'src': path, 'note': 'sample'})
            continue
        m = parse_movie(stem)
        title = rulings['movie_titles'].get(m['title'], m['title'])
        year = m['year'] or rulings['movie_years'].get(m['title'])
        res = resolution(path) or rulings['resolutions'].get(os.path.basename(path))
        if not year:
            questions.append(Question(
                f"movie_years|{m['title']}", f"What year is the movie '{m['title']}'?  ({os.path.basename(path)})",
                None, lambda a, t=m['title']: rulings['movie_years'].__setitem__(t, int(a))))
        if not res:
            questions.append(Question(
                f"res|{os.path.basename(path)}", f"Resolution of '{os.path.basename(path)}'? (e.g. 1080p)",
                list(RESOLUTIONS), lambda a, n=os.path.basename(path): rulings['resolutions'].__setitem__(n, a)))
        if not (year and res):
            rows.append({'kind': 'WAITING', 'src': path, 'note': 'year' if not year else 'resolution'})
            used.add(path)
            continue
        ed = f" ({m['edition']})" if m['edition'] else ''
        top = top_folder(path)
        folder = f'{root}/{collection_name(top)}' if top and counts[top] > 1 else root
        dst = f'{folder}/{title} ({year}){ed}({res}){ext.lower()}'
        rows.append({'kind': 'MOVIE', 'src': path, 'dst': dst})
        used.add(path)
        for sub, suffix in sidecars(path, files):
            rows.append({'kind': 'MOVIE', 'src': sub, 'dst': os.path.splitext(dst)[0] + suffix})
            used.add(sub)
    for path in files:
        if path not in used and not any(r['src'] == path for r in rows):
            rows.append({'kind': 'IGNORED', 'src': path, 'note': 'not a video'})
    return rows


def plan_tv(root, rulings, questions):
    rows, files = [], list(walk(root))
    groups = {}                                            # top-level folder -> files
    for path in files:
        rel = os.path.relpath(path, root).replace('\\', '/')
        top = rel.split('/')[0] if '/' in rel else None
        groups.setdefault(top, []).append((path, rel))
    for top, members in groups.items():
        if top is None:
            for path, rel in members:
                rows.append({'kind': 'IGNORED', 'src': path, 'note': 'loose file in TV root: put it in a show folder'})
            continue
        rows += plan_show(root, top, members, files, rulings, questions)
    return rows


def plan_show(root, top, members, all_files, rulings, questions):
    folder_name, folder_year = show_from_folder(top)
    parsed = []
    for path, rel in members:
        stem, ext = os.path.splitext(os.path.basename(path))
        if ext.lower() not in VIDEO:
            continue
        parts = rel.split('/')[1:-1]
        if any(p.lower() in EXTRAS_DIRS for p in parts):
            parsed.append((path, ext, 'extra', None, parts))
            continue
        fs = None
        for p in reversed(parts):
            n, _ = season_of_folder(p)
            if n is not None:
                fs = n
                break
        if fs is None and (n := season_of_folder(top)[0]) is not None and not HOUSE_FOLDER.match(top):
            fs = n                                         # 'Copper Lake - Season 1'
        ep = parse_episode(stem, fs)
        parsed.append((path, ext, 'episode' if ep else 'extra', ep, parts))

    prefixes = Counter(norm_key(ep['prefix']) for _, _, _, ep, _ in parsed if ep and ep['prefix'])
    prefix_raw = {}
    for _, _, _, ep, _ in parsed:
        if ep and ep['prefix']:
            prefix_raw.setdefault(norm_key(ep['prefix']), ep['prefix'])
    top_prefix = prefix_raw[prefixes.most_common(1)[0][0]] if prefixes else ''

    show = find_show(rulings, folder_name, top_prefix)
    if show:
        info = rulings['shows'][show]
    elif HOUSE_FOLDER.match(top):
        show, info = folder_name, {'year': folder_year}
    else:
        candidates = [folder_name] if not top_prefix or norm_key(top_prefix) == norm_key(folder_name) \
            else [folder_name, top_prefix]
        aliases = sorted({top, folder_name, top_prefix} - {''})
        questions.append(show_question(rulings, top, candidates, folder_year, aliases))
        return [{'kind': 'WAITING', 'src': p, 'note': f'show name/year for {top}'} for p, _ in members]

    year = info['year']
    show_dir = f'{root}/{show} ({year})'
    rows, used = [], set()
    for path, ext, kind, ep, parts in parsed:
        if kind == 'extra':
            here = os.path.dirname(path)
            in_extras = os.path.basename(here).lower() in EXTRAS_DIRS
            dst = f'{show_dir}/{os.path.basename(here) if in_extras else "Extras"}/{os.path.basename(path)}'
            rows.append({'kind': 'EXTRA', 'src': path, 'dst': dst})
            used.add(path)
            continue
        if ep['season'] is None:                           # absolute numbering: '- 13' is S02E01
            starts = info.get('absolute')
            if not starts:
                questions.append(Question(
                    f'absolute|{show}', f"'{show}' is numbered without seasons. Which episode number starts each "
                    f"season? (e.g. '1=1,2=13')", None,
                    lambda a, sh=show: rulings['shows'].setdefault(sh, {'year': year}).__setitem__(
                        'absolute', {k.strip(): int(v) for k, v in (x.split('=') for x in a.split(','))})))
                rows.append({'kind': 'WAITING', 'src': path, 'note': 'season starts for absolute numbering'})
                continue
            s_num, first = max(((int(k), v) for k, v in starts.items() if v <= ep['episode']), key=lambda t: t[1])
            ep = dict(ep, season=s_num, episode=ep['episode'] - first + 1)
        s = ep['season']
        if s == 0:
            season_dir = 'Specials'
        else:
            sy = year if s == 1 else info.get('seasons', {}).get(str(s))
            if sy is None:
                for p in parts:
                    n, y = season_of_folder(p)
                    if n == s and y:
                        sy = y
            if sy is None:
                questions.append(Question(
                    f'season|{show}|{s}', f"What year did season {s} of '{show}' start?", None,
                    lambda a, sh=show, s=s: rulings['shows'].setdefault(sh, {'year': year})
                    .setdefault('seasons', {}).__setitem__(str(s), int(a))))
                rows.append({'kind': 'WAITING', 'src': path, 'note': f'season {s} year'})
                continue
            name = info.get('season_names', {}).get(str(s))     # set by hand, e.g. 'Book 1 - Arrival'
            season_dir = f'Season {s} - {sanitize(name)} ({sy})' if name else f'Season {s} ({sy})'
        here = os.path.dirname(path)
        res = resolution(path) or rulings['resolutions'].get(here)
        if not res:
            questions.append(Question(
                f'res|{here}', f"Resolution for the files in '{here}' whose header can't be read? (e.g. 1080p)",
                list(RESOLUTIONS), lambda a, d=here: rulings['resolutions'].__setitem__(d, a)))
            rows.append({'kind': 'WAITING', 'src': path, 'note': 'resolution'})
            continue
        marker = f"S{s:02d}E{ep['episode']:02d}{ep['segment']}"
        if ep['episode2']:
            marker += f"-E{ep['episode2']:02d}"
        ep_title = info.get('episode_titles', {}).get(marker, ep['title'])   # corrections set by hand
        title = f" - {sanitize(ep_title)}" if ep_title else ''
        dst = f'{show_dir}/{season_dir}/{sanitize(show)} - {marker}{title} ({res}){ext.lower()}'
        rows.append({'kind': 'EPISODE', 'src': path, 'dst': dst})
        used.add(path)
        for sub, suffix in sidecars(path, all_files):
            rows.append({'kind': 'EPISODE', 'src': sub, 'dst': os.path.splitext(dst)[0] + suffix})
            used.add(sub)
    for path, rel in members:
        if path not in used and not any(r['src'] == path for r in rows):
            sub = os.path.splitext(path)[1].lower() in SIDECAR
            rows.append({'kind': 'IGNORED', 'src': path,
                         'note': 'subtitle: moves with its video once that is renamed' if sub else 'not a video'})
    return rows


def build(movies, tv, rulings):
    questions = []
    rows = []
    if movies and os.path.isdir(movies):
        rows += plan_movies(movies, rulings, questions)
    if tv and os.path.isdir(tv):
        rows += plan_tv(tv, rulings, questions)
    seen, unique = set(), []
    for q in questions:
        if q.key not in seen:
            seen.add(q.key)
            unique.append(q)
    return rows, unique


def problems(rows):
    out = []
    moves = [r for r in rows if r.get('dst') and r['dst'] != r['src']]
    targets = Counter(r['dst'].lower() for r in moves)
    for r in moves:
        if targets[r['dst'].lower()] > 1:
            out.append(f"two files want one name: {r['dst']}")
        elif os.path.exists(r['dst']) and r['dst'].lower() != r['src'].lower():
            out.append(f"target already exists: {r['dst']}")
    return sorted(set(out))


# ---------------------------------------------------------------------------- asking

def ask(questions, rulings):
    """Interactive answers, saved to the rulings file. Returns False if nothing answered."""
    try:
        return _ask(questions, rulings)
    except EOFError:                                       # input closed: treat as skip
        return False


def _ask(questions, rulings):
    answered = False
    for q in questions:
        print(f'\n{q.text}')
        if q.key.startswith('show|'):
            name = q.choices[0]
            if len(q.choices) > 1:
                for i, c in enumerate(q.choices, 1):
                    print(f'  {i}. {c}')
                a = input('  Number, or type a different name (blank = skip): ').strip()
                if not a:
                    continue
                name = q.choices[int(a) - 1] if a.isdigit() and int(a) <= len(q.choices) else a
            elif (a := input(f'  Show name [{name}]: ').strip()):
                name = a
            default = f' [{q.folder_year}]' if q.folder_year else ''
            y = input(f'  Year it started{default}: ').strip() or str(q.folder_year or '')
            if not re.fullmatch(r'(?:19|20)\d\d', y):
                continue
            q.answer(name, y)
        else:
            if q.choices:
                print('  ' + ' / '.join(q.choices))
            a = input('  Answer (blank = skip): ').strip()
            if not a:
                continue
            q.answer(a)
        answered = True
        save_rulings(rulings)
    return answered


# ---------------------------------------------------------------------------- applying

def rename(src, dst):
    """Rename and verify by exact (case-sensitive) name and size. Case-only renames go via a
    temporary name, because exFAT silently ignores them otherwise."""
    size = os.path.getsize(src)
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    if src.lower() == dst.lower():
        tmp = src + '.renaming'
        os.rename(src, tmp)
        os.rename(tmp, dst)
    else:
        os.rename(src, dst)
    folder, name = os.path.split(dst)
    if name not in os.listdir(folder) or os.path.getsize(dst) != size:
        sys.exit(f'STOPPED: verify failed for {dst}')
    return size


def prune(paths, roots):
    """Remove folders left empty, walking up from each path but never removing a root."""
    roots = {os.path.normcase(os.path.abspath(r)) for r in roots}
    for d in sorted({os.path.dirname(p) for p in paths}, key=len, reverse=True):
        d = os.path.abspath(d)
        while os.path.normcase(d) not in roots and os.path.isdir(d) and not os.listdir(d):
            os.rmdir(d)
            d = os.path.dirname(d)


def apply(rows, roots):
    moves = [r for r in rows if r.get('dst') and r['dst'] != r['src']]
    os.makedirs(JOURNALS, exist_ok=True)
    base = os.path.join(JOURNALS, f"video_rename_{datetime.now():%Y-%m-%d_%H%M%S}")
    journal, n = base + '.jsonl', 1
    while os.path.exists(journal):                         # two runs in one second must not overwrite an undo trail
        n += 1
        journal = f'{base}_{n}.jsonl'
    with open(journal, 'x', encoding='utf-8') as j:
        for r in moves:
            size = rename(r['src'], r['dst'])
            j.write(json.dumps({'time': datetime.now().isoformat(), 'from': r['src'], 'to': r['dst'],
                                'size': size}, ensure_ascii=False) + '\n')
            j.flush()
    prune([r['src'] for r in moves], roots)
    print(f'Renamed {len(moves)} files, each verified by exact name and size.')
    print(f'Undo trail: {journal}')


def undo(journal, roots):
    with open(journal, encoding='utf-8') as f:
        rows = [json.loads(line) for line in f if line.strip()]
    for r in reversed(rows):
        if not os.path.exists(r['to']):
            sys.exit(f"STOPPED: {r['to']} is not there; nothing after it was undone")
        rename(r['to'], r['from'])
    prune([r['to'] for r in rows], roots)
    print(f'Put back {len(rows)} files.')


# ---------------------------------------------------------------------------- output

def report(rows, questions, issues):
    moves = [r for r in rows if r.get('dst') and r['dst'] != r['src']]
    ok = [r for r in rows if r.get('dst') and r['dst'] == r['src']]
    for label, kind in (('Movies', 'MOVIE'), ('TV episodes', 'EPISODE'), ('Extras (names kept)', 'EXTRA')):
        group = [r for r in moves if r['kind'] == kind]
        if group:
            print(f'\n== {label}: {len(group)} to rename')
            for r in group:
                print(f"  {r['src']}\n    -> {r['dst']}")
    for kind, label in (('IGNORED', 'Left alone'), ('WAITING', 'Waiting on an answer')):
        group = [r for r in rows if r['kind'] == kind]
        if group:
            print(f'\n== {label}: {len(group)}')
            for r in group:
                print(f"  {r['src']}  ({r['note']})")
    if questions:
        print(f'\n== Questions: {len(questions)}')
        for q in questions:
            print(f'  - [{q.key}] {q.text}')
        print('  Answer with --answer "KEY=VALUE"; a show takes "Name (Year)".')
    for i in issues:
        print(f'\nPROBLEM: {i}')
    print(f'\n{len(moves)} to rename, {len(ok)} already named right, '
          f'{len(questions)} questions, {len(issues)} problems.')


def answer_from_cli(arg, questions, rulings):
    """--answer 'show|<folder>=The Kiln (2022)', 'season|The Kiln|3=2024', 'res|<folder>=480p'."""
    key, sep, value = (x.strip() for x in arg.partition('='))
    q = next((q for q in questions if q.key == key), None)
    if not sep or not q:
        sys.exit(f'No open question with key {key!r}. Run a dry run to list them.')
    if key.startswith('show|'):
        m = re.fullmatch(r'(?P<name>.+?) \((?P<year>(?:19|20)\d\d)\)', value)
        if not m:
            sys.exit(f'A show answer is "Name (Year)", got {value!r}')
        q.answer(m['name'], m['year'])
    elif key.startswith('res|'):
        if value not in RESOLUTIONS:
            sys.exit(f"Resolution must be one of {', '.join(RESOLUTIONS)}")
        q.answer(value)
    elif key.startswith('absolute|'):
        if not re.fullmatch(r'\s*\d+\s*=\s*\d+\s*(?:,\s*\d+\s*=\s*\d+\s*)*', value):
            sys.exit(f"Season starts are 'SEASON=FIRST_EPISODE,...', e.g. '1=1,2=13'; got {value!r}")
        q.answer(value)
    elif re.fullmatch(r'(?:19|20)\d\d', value):
        q.answer(value)
    else:
        sys.exit(f'Expected a year, got {value!r}')
    save_rulings(rulings)
    print(f'Saved: {key} = {value}')


def main():
    sys.stdout.reconfigure(errors='replace')               # a cp1252 console can't print YouTube's ｜
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--movies', default='D:/Movies')
    ap.add_argument('--tv', default='D:/TV')
    ap.add_argument('--apply', action='store_true', help='rename for real')
    ap.add_argument('--undo', metavar='JOURNAL', help='put a previous run back')
    ap.add_argument('--answer', action='append', default=[], metavar='KEY=VALUE',
                    help='answer a listed question; repeatable')
    a = ap.parse_args()
    movies, tv = (p.replace('\\', '/').rstrip('/') for p in (a.movies, a.tv))
    missing = [p for p in (movies, tv) if not os.path.isdir(p)]
    if missing:
        sys.exit(f"Folder not found: {', '.join(missing)} (is the drive plugged in?)")
    roots = [movies, tv]
    if a.undo:
        undo(a.undo, roots)
        return 0
    rulings = load_rulings()
    rows, questions = build(movies, tv, rulings)
    for arg in a.answer:                                   # in order: a show answer can raise season questions
        answer_from_cli(arg, questions, rulings)
        rulings = load_rulings()
        rows, questions = build(movies, tv, rulings)
    if questions and sys.stdin.isatty() and sys.stdout.isatty():   # a person at a console, not an agent
        report(rows, questions, [])
        while questions and ask(questions, rulings):      # answering a show can raise its season years
            rulings = load_rulings()
            rows, questions = build(movies, tv, rulings)
    issues = problems(rows)
    report(rows, questions, issues)
    if not a.apply:
        if not issues and not questions:
            print('Dry run. Add --apply to rename.')
        return 2 if questions or issues else 0
    if questions or issues:
        print('Not renaming anything until the questions and problems above are cleared.')
        return 2
    apply(rows, roots)
    return 0


if __name__ == '__main__':
    sys.exit(main())
