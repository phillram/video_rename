"""Run: python test_video_rename.py   (parser cases, then one full run on dummy files)"""
import os

from video_rename import collection_name, parse_episode, parse_movie, season_of_folder, show_from_folder


def movie(stem, title, year, edition=None):
    got = parse_movie(stem)
    want = {'title': title, 'year': year, 'edition': edition}
    assert got == want, f'{stem!r}\n  got  {got}\n  want {want}'


def episode(stem, folder_season, prefix, s, e, title, e2=None, seg=''):
    got = parse_episode(stem, folder_season)
    want = {'prefix': prefix, 'season': s, 'episode': e, 'episode2': e2, 'segment': seg, 'title': title}
    assert got == want, f'{stem!r}\n  got  {got}\n  want {want}'


# Movies: typical download names
movie('Harbor.2026.1080p.WEBRip.10Bit.DDP5.1.x265-GRP', 'Harbor', 2026)
movie('Paper Lantern 2026 1080p WEB-DL HEVC x265 5.1 GRP', 'Paper Lantern', 2026)
movie('Otto The Tale of Otto Brandt 2026 1080P NF WEB-DL DDP5.1 Atmos. X265 GRP',
      'Otto The Tale of Otto Brandt', 2026)
movie('Midnight.Out.Of.The.Valley.2026.1080p.WEBRip.10Bit.DDP5.1.x265-GRP',
      'Midnight Out of the Valley', 2026)
movie('Moth-Man.Bright.New.Day.2026.1080p.WEBRip.AAC5.1.10bits.x265-GRP', 'Moth-Man Bright New Day', 2026)
movie('The Late Harbor Show (2022)', 'The Late Harbor Show', 2022)
movie('Low Tide (2025)(1080p)', 'Low Tide', 2025)
movie('Iron-Law - Keepers of the Gate - Case.2 First Warden (CR WEB AVC 1080p AAC) [1A2B3C4D]',
      'Iron-Law - Keepers of the Gate - Case.2 First Warden', None)   # whole release group dropped
movie('The.Glass.Door.2026.1080p.WEBRip.x264.AAC-[GRP.AA - GRP.BB]', 'The Glass Door', 2026)   # spaced group tag
# Movies: traps
movie('1931.2019.1080p.BluRay.x264', '1931', 2019)
movie('Night.Harbor.2049.2017.2160p.UHD.BluRay', 'Night Harbor 2049', 2017)
movie('Meteors.1986.Directors.Cut.1080p.BluRay', 'Meteors', 1986, "Director's Cut")
movie('Cold River (Extended) (2004)(1080p)', 'Cold River', 2004, 'Extended')
movie('Cold River (2004) (Extended)(1080p)', 'Cold River', 2004, 'Extended')     # year first, then edition
movie('Some Movie (Live) (2004)(1080p)', 'Some Movie (Live)', 2004)
movie('[GRP.XX] Comet.1988.720p', 'Comet', 1988)
movie('No.Year.Here.1080p.WEB-DL', 'No Year Here', None)
movie('01.01. The Hollow Hill Project [1999] 1080p DVDRip x265 DD 2.0 Grp [ABC]', 'The Hollow Hill Project', 1999)
movie('2044 A Moon Voyage 1968 1080p', '2044 A Moon Voyage', 1968)
movie('14 Quiet Men 1957 1080p', '14 Quiet Men', 1957)

# TV: typical file names
episode('Copper Lake - S01E07 - Sunday...', 1, 'Copper Lake', 1, 7, 'Sunday...')
episode('Copper Lake - S01E06 - Run, Rabbit', 1, 'Copper Lake', 1, 6, 'Run, Rabbit')
episode('Robot Club - 101 - Robot Club[Part 1]', 1, 'Robot Club', 1, 1, 'Robot Club (Part 1)')
episode('Robot Club - 125 - Other Rooms [Part 1]', 1, 'Robot Club', 1, 25, 'Other Rooms (Part 1)')
episode('Robot Club - 213 - The Meeting (Part 3)', 2, 'Robot Club', 2, 13, 'The Meeting (Part 3)')
episode('Robot Club - Rebuilt - S01E01 - Robot Club (Part 1) (480p)', 1,
        'Robot Club - Rebuilt', 1, 1, 'Robot Club (Part 1)')
assert parse_episode('Robot Club - Extra 1 - Interview with the Writer', 1) is None
assert parse_episode('Robot Club - SF1 - Finale Part 2 Deleted Scene', 3) is None
episode("12 - Quiz Night UK - Season 5, Episode 4 - 'Losing a left shoe.'", None,
        '12 - Quiz Night UK', 5, 4, 'Losing a left shoe')
episode("Quiz Night Season 22, Episode 8 - 'The wrong buzzer.' ｜ Full Episode", None,
        'Quiz Night', 22, 8, 'The wrong buzzer')
episode("34 - Quiz Night UK Season 6, Episode 4 - 'Who took my pen？'", None,
        '34 - Quiz Night UK', 6, 4, 'Who took my pen')
episode('Oscar on the Corner (2000) - S01E01 - Pilot (1080p AMZN WEB-DL x265 Grp)', 1,
        'Oscar on the Corner (2000)', 1, 1, 'Pilot')
episode("Oscar on the Corner - Life's Still Busy (2026) - S01E01 - Episode 1 "
        '[WEBDL-1080p][EAC3 5.1][h264]-GRP', 1,
        "Oscar on the Corner - Life's Still Busy (2026)", 1, 1, '')
episode('Show - S01E02 - Title (Part 1) [1080p]-GRP', 1, 'Show', 1, 2, 'Title (Part 1)')
# TV: traps
episode('Robot Club - 103 - The Web', 1, 'Robot Club', 1, 3, 'The Web')          # 'Web' is a title word
episode('Robot Club - 204 - Spider Web', 2, 'Robot Club', 2, 4, 'Spider Web')
episode('The.Kiln.S03E01.Morning.1080p.WEB.h264-GRP', None, 'The Kiln', 3, 1, 'Morning')
episode('Show.S01E02.The.Web.NF.WEB-DL.x264', None, 'Show', 1, 2, 'The Web')
episode('The.Depot.US.S02E08.Annual.Report.1080p.WEB-DL.x264', None, 'The Depot US', 2, 8,
        'Annual Report')
episode('Deep Orbit - S02E08 A Question of Rope', None, 'Deep Orbit', 2, 8, 'A Question of Rope')
episode('2 Lazy Cats - S01E01a - Red [Grp]', None, '2 Lazy Cats', 1, 1, 'Red', seg='a')
episode('Show - S03E01E02 - Double', None, 'Show', 3, 1, 'Double', e2=2)
episode('Show - S03 E01 - Spaced', None, 'Show', 3, 1, 'Spaced')
episode('Show 1x05 Title', None, 'Show', 1, 5, 'Title')
episode('Team Zero 100 - 101 - Storm', 1, 'Team Zero 100', 1, 1, 'Storm')
episode('Paper Dragons - S02E01 - Episode 1', None, 'Paper Dragons', 2, 1, '')
episode('Show - E04 - Bare', 2, 'Show', 2, 4, 'Bare')
episode('[Grp] Lantern Keeper - S02E01v2', 2, 'Lantern Keeper', 2, 1, '')   # v2 is a release version, not a title
episode('Show - S01E05v3 - Real Title', 1, 'Show', 1, 5, 'Real Title')
episode('[Grp] Ballpark - 13v2 [2B3C4D5E]', None, 'Ballpark', None, 13, '')   # absolute numbering
episode('[Grp] Ballpark - 05 [3C4D5E6F]', None, 'Ballpark', None, 5, '')
episode('[Grp] Show - 07 (1080p)', 2, 'Show', 2, 7, '')
assert parse_episode('Robot Club - 1997 Interview', None) is None
episode('BBC.Notes.on.Cinema.2of3.1080p.x265.AAC.GRP.org', None, 'BBC Notes on Cinema', 1, 2, '')   # 'NofM' miniseries
episode('[Grp] Skyline Nine AO - Episode 07 [BD 1080p Dual Audio x265 10bit]', None, 'Skyline Nine AO', None, 7, '')
assert parse_episode('Show of 2 Worlds - Season Finale', None) is None
assert parse_episode('Show - E04 - Bare', None) is None      # no season to put it in

# Folders
assert season_of_folder('Season 1') == (1, None)
assert season_of_folder('Season 2 (1997)') == (2, 1997)
assert season_of_folder('Season 1 - Book 1 - Arrival (2026)') == (1, 2026)
assert season_of_folder('Season 3 - Fire (2007-08)') == (3, None)
assert season_of_folder('Castle Road Season 1') == (1, None)
assert season_of_folder('Specials') == (0, None)
assert season_of_folder('Extras') == (None, None)
assert show_from_folder('Copper Lake - Season 1') == ('Copper Lake', None)
assert show_from_folder('Copper Lake (2026)') == ('Copper Lake', 2026)
assert show_from_folder('Rebuilt Robot Club') == ('Rebuilt Robot Club', None)
assert show_from_folder('The.Kiln.S03.1080p.WEB.h264-GRP') == ('The Kiln', None)
assert collection_name('Harbor Night Collection 1985-2013 1080p BluRay HEVC x265 5.1 GRP') == 'Harbor Night Collection'
assert collection_name('Snapper Collection 1978-2012 1080p BluRay HEVC x265 5.1 GRP') == 'Snapper Collection'
assert collection_name('Snapper Collection') == 'Snapper Collection'
assert collection_name('Comet.Quadrilogy.1979-1997.1080p.BluRay.x264') == 'Comet Quadrilogy Collection'



def end_to_end():
    """Dry run -> answer -> apply -> re-run -> undo on dummy files, in a temp copy so the
    real rulings file is never touched."""
    import glob, shutil, subprocess, sys, tempfile
    tmp = tempfile.mkdtemp()
    shutil.copy(os.path.join(HERE, 'video_rename.py'), tmp)
    files = ['Movies/Some.Film.2021.1080p.WEB-DL.x264-GRP.mkv',
             'Movies/Some.Film.2021.1080p.WEB-DL.x264-GRP.en.srt',
             'Movies/Lone.Film.2020.1080p.WEB-DL.x264-GRP/Lone.Film.2020.1080p.WEB-DL.x264-GRP.mkv',
             'Movies/Duo Collection 2001-2003 1080p BluRay x265/Duo 2001 1080p BluRay x265.mkv',
             'Movies/Duo Collection 2001-2003 1080p BluRay x265/Duo 2 2003 REMASTERED 1080p BluRay x265.mkv',
             'TV/The.Kiln.S03.1080p.WEB.h264-GRP/The.Kiln.S03E01.Morning.1080p.WEB.h264-GRP.mkv',
             'TV/The.Kiln.S03.1080p.WEB.h264-GRP/Interview.720p.mkv']
    for f in files:
        os.makedirs(os.path.dirname(os.path.join(tmp, f)), exist_ok=True)
        open(os.path.join(tmp, f), 'wb').close()

    def run(*args):
        r = subprocess.run([sys.executable, os.path.join(tmp, 'video_rename.py'), '--movies',
                            f'{tmp}/Movies', '--tv', f'{tmp}/TV', *args],
                           capture_output=True, text=True, stdin=subprocess.DEVNULL)
        return r.returncode, r.stdout + r.stderr

    code, out = run()
    assert code == 2 and '[show|The.Kiln.S03.1080p.WEB.h264-GRP]' in out, out
    code, out = run('--answer', 'show|The.Kiln.S03.1080p.WEB.h264-GRP=The Kiln (2022)',
                    '--answer', 'season|The Kiln|3=2024', '--apply')
    assert code == 0, out
    after = sorted(os.path.relpath(p, tmp).replace('\\', '/') for p in glob.glob(f'{tmp}/*/**/*.*', recursive=True) if 'journals' not in p)
    assert after == ['Movies/Duo Collection/Duo (2001)(1080p).mkv', 'Movies/Duo Collection/Duo 2 (2003) (Remastered)(1080p).mkv',
                     'Movies/Lone Film (2020)(1080p).mkv', 'Movies/Some Film (2021)(1080p).en.srt', 'Movies/Some Film (2021)(1080p).mkv',
                     'TV/The Kiln (2022)/Extras/Interview.720p.mkv',
                     'TV/The Kiln (2022)/Season 3 (2024)/The Kiln - S03E01 - Morning (1080p).mkv'], after
    code, out = run()
    assert code == 0 and '0 to rename, 7 already' in out, out
    code, out = run('--undo', glob.glob(f'{tmp}/journals/*.jsonl')[0])
    assert code == 0, out
    for f in files:
        assert os.path.exists(os.path.join(tmp, f)), f
    shutil.rmtree(tmp)


def season_name():
    """A season name from the rulings goes in the season folder, not the file names; an
    episode title from the rulings replaces the filename's."""
    import glob, json, shutil, subprocess, sys, tempfile
    tmp = tempfile.mkdtemp()
    shutil.copy(os.path.join(HERE, 'video_rename.py'), tmp)
    src = 'TV/Sky - Nine Islands - Book 1 - Arrival/Sky - Nine Islands - S01E01 - Over the Water 1080p.mkv'
    os.makedirs(os.path.dirname(os.path.join(tmp, src)))
    open(os.path.join(tmp, src), 'wb').close()
    os.makedirs(f'{tmp}/Movies')

    def run(*args):
        r = subprocess.run([sys.executable, os.path.join(tmp, 'video_rename.py'), '--movies',
                            f'{tmp}/Movies', '--tv', f'{tmp}/TV', *args],
                           capture_output=True, text=True, stdin=subprocess.DEVNULL)
        return r.returncode, r.stdout + r.stderr

    code, out = run('--answer', 'show|Sky - Nine Islands - Book 1 - Arrival=Sky - Nine Islands (2026)')
    assert code == 0, out
    rulings_path = os.path.join(tmp, 'video_rename_rulings.json')
    with open(rulings_path, encoding='utf-8') as f:
        rulings = json.load(f)
    rulings['shows']['Sky - Nine Islands']['season_names'] = {'1': 'Book 1 - Arrival'}
    rulings['shows']['Sky - Nine Islands']['episode_titles'] = {'S01E01': 'Over the Water (Part 1)'}
    with open(rulings_path, 'w', encoding='utf-8') as f:
        json.dump(rulings, f)
    code, out = run('--apply')
    assert code == 0, out
    after = [os.path.relpath(p, tmp).replace('\\', '/') for p in glob.glob(f'{tmp}/TV/**/*.mkv', recursive=True)]
    assert after == ['TV/Sky - Nine Islands (2026)/Season 1 - Book 1 - Arrival (2026)/'
                     'Sky - Nine Islands - S01E01 - Over the Water (Part 1) (1080p).mkv'], after
    code, out = run()
    assert code == 0 and '0 to rename, 1 already' in out, out
    shutil.rmtree(tmp)


HERE = os.path.dirname(os.path.abspath(__file__))
end_to_end()
season_name()
print('all tests passed')
