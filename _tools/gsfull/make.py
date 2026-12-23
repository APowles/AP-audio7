"""Gen Essential Phrases MP3s, the whole page (23 Dec 2026; single-language voices only: Henri, Diego, Ryan, Alvaro)

OLDER TEXT: Gen Essential Phrases (Small Talk) MP3s: one MP3 per French item of the A Level VVs page (topic vocabulary, verb structures, sentence drills),
listed in _tools/gsmp3/manifest.json, made into gsaudio/<clip id>.mp3, with gsaudio/index.json (the clips that exist).

Runs on GitHub (workflow .github/workflows/gsmp3.yml): it needs the internet to reach Microsoft's Natural voices (edge-tts).
The speaker is a MAN (Andrew, 2 Dec 2026): Rémy (Henri if Rémy is unavailable). Clips are kept exactly as Microsoft makes them (no squeeze);
the page slows them with Speed & pauses. Clips already made are skipped, so it can be re-run after edits.

    python3 _tools/gsmp3/make.py --max 500      # make up to 500 missing clips; prints "remaining N"
"""
import argparse, asyncio, json, os, re, subprocess, sys, shutil

import edge_tts

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, 'gsaudio')
MAN = os.path.join(ROOT, '_tools', 'gsfull', 'manifest.json')
VOICES = {
    'fr': ['fr-FR-HenriNeural'],   # never a Multilingual voice (Andrew, 23 Dec 2026)
    'en': ['en-GB-RyanNeural'],
    'it': ['it-IT-DiegoNeural'],
    'es': ['es-ES-AlvaroNeural'],   # Spanish: Alvaro (Andrew, 2 Dec 2026; a man's voice everywhere)
}
ORDER = ['fr', 'en', 'it', 'es']
HAS_WORD = re.compile(r'[A-Za-zÀ-ÿ0-9]')

def _load(name):
    try:
        return json.load(open(name, encoding='utf-8'))
    except Exception:
        return {}


# Voice text (2 Dec 2026): for a few clips the voice is given a respelling of the sentence (Andrew's rules: silent "plus", Gestapo, "transports en commun", "plein air", grammar placeholders).
# The clip id stays that of the page's own text. Each such clip is remade once; remade.json records which are done.
VT = _load(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'vt.json'))
HELD = re.compile(r'week-?ends?', re.I)
WEEKEND = 'week-end'   # Andrew chose row A (as written), 2 Dec 2026; applied only to the voice's text


def spoken(text, lang='fr'):
    if lang != 'fr':
        return text
    return HELD.sub(lambda m: WEEKEND + ('s' if m.group(0).lower().endswith('s') else ''), text) if WEEKEND else text


def squeeze(src, dest):
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', src, '-ac', '1', '-ar', '24000', '-b:a', '32k', '-f', 'mp3', dest], check=True)


def short_it(v):   # 3 Dec 2026: Giuseppe (multilingual) guesses the language of a one-word or very short Italian clip and sometimes gets it wrong; those clips are remade once with Diego (Italian only)
    return v['lang'] == 'it' and len(v['text'].split()) <= 3

async def one(cid, clip, sem, stats):
    dest = os.path.join(OUT, cid + '.mp3')
    async with sem:
        last = None
        for voice in VOICES[clip['lang']]:
            for attempt in range(4):
                try:
                    raw = dest + '.raw'
                    await edge_tts.Communicate(spoken(VT.get(cid, clip['text']), clip['lang']), voice).save(raw)
                    if os.path.getsize(raw) < 1500:
                        raise RuntimeError('clip too small')
                    tmp = dest + '.part'
                    os.replace(raw, tmp)   # full quality: kept exactly as Microsoft makes it
                    if os.path.getsize(tmp) < 800:
                        raise RuntimeError('clip too small')
                    os.replace(tmp, dest)
                    stats['done'] += 1
                    stats.setdefault('ok', []).append(cid)
                    return
                except Exception as e:
                    last = e
                    await asyncio.sleep(2 + attempt * 3)
        stats['failed'].append((cid, str(last)[:120]))


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--max', type=int, default=500)
    ap.add_argument('--jobs', type=int, default=4)
    ap.add_argument('--langs', default='fr', help='ONE language: fr, en, it or es')
    ap.add_argument('--weekend', action='store_true', help='also make the held-back week-end sentences (only after the spelling is chosen)')
    a = ap.parse_args()
    if a.weekend and not WEEKEND:
        sys.exit('set WEEKEND first')
    global OUT
    OUT = os.path.join(ROOT, 'gs%saudio' % a.langs)   # one folder per language, so the four languages can be made at the same time
    os.makedirs(OUT, exist_ok=True)
    allc = {k: v for k, v in json.load(open(MAN, encoding='utf-8'))['clips'].items() if HAS_WORD.search(v['text'])}
    LG = a.langs.split(',')
    clips = {k: v for k, v in allc.items() if v['lang'] in LG}   # week-end sentences are made too: Andrew chose the spelling (2 Dec 2026)
    held = len(allc) - len(clips)
    for f in os.listdir(OUT):
        if f.endswith('.part') or f.endswith('.raw'):
            os.remove(os.path.join(OUT, f))
    REM = set(_load(os.path.join(OUT, 'remade.json')) or [])
    todo = [(k, v) for k, v in clips.items() if not os.path.exists(os.path.join(OUT, k + '.mp3')) or (k in VT and k not in REM)]
    todo.sort(key=lambda kv: ORDER.index(kv[1]['lang']))   # French first (Andrew, 2 Dec 2026); the sort is stable, so the order within a language is unchanged
    stats = {'done': 0, 'failed': []}
    sem = asyncio.Semaphore(a.jobs)
    await asyncio.gather(*(one(k, v, sem, stats) for k, v in todo[:a.max]))
    REM |= {k for k in stats.get('ok', []) if k in VT}
    with open(os.path.join(OUT, 'remade.json'), 'w') as fh:
        json.dump(sorted(REM), fh, separators=(',', ':'))
    pending = sum(1 for k in clips if k in VT and k not in REM)
    have = sorted(k for k in allc if os.path.exists(os.path.join(OUT, k + '.mp3')))
    with open(os.path.join(OUT, 'index.json'), 'w') as fh:
        json.dump(have, fh, separators=(',', ':'))
    remaining = len(clips) - sum(1 for k in clips if os.path.exists(os.path.join(OUT, k + '.mp3'))) + pending
    print(f"made {stats['done']}, failed {len(stats['failed'])}, remaining {remaining} (held back: {held})")
    for f in stats['failed'][:20]:
        print('  failed', *f)
    if stats['failed'] and stats['done'] == 0:
        sys.exit(1)


asyncio.run(main())
