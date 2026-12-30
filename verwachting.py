"""Maakt verwachting.json: minuten zon per uur in Amsterdam, voor vandaag en de dagen erna."""
import json, math, os, re, sys, time
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
import eccodes as E, numpy as np, requests

BRON = 'https://api.dataplatform.knmi.nl/open-data/v1/datasets/harmonie_arome_cy43_p1/versions/1.0/files'
LAT, LON, NL = 52.37, 4.90, ZoneInfo('Europe/Amsterdam')
VLAK, U = 5, timedelta(hours=1)          # gemiddelde over 11 x 11 vakjes van 2 km
S = requests.Session()


def zonhoogte(t):
    n = (t-datetime(2000, 1, 1, 12)).total_seconds()/86400
    L = math.radians((280.46+.9856474*n) % 360); g = math.radians((357.528+.9856003*n) % 360)
    l = L+math.radians(1.915*math.sin(g)+.02*math.sin(2*g)); e = math.radians(23.439)
    ra = math.atan2(math.cos(e)*math.sin(l), math.cos(l)); d = math.asin(math.sin(e)*math.sin(l))
    H = math.radians((18.697374558+24.06570982441908*n) % 24*15+LON)-ra; p = math.radians(LAT)
    return math.asin(math.sin(p)*math.sin(d)+math.cos(p)*math.cos(d)*math.cos(H))

def helder(t):
    """Licht bij een blauwe lucht, gemiddeld over het uur na t."""
    w = [math.sin(max(zonhoogte(t+timedelta(minutes=m)), .02)) for m in (10, 30, 50)]
    return sum(1098*s*math.exp(-.057/s) for s in w)/3

def lees(url, van, n):
    for i in range(4):
        try:
            r = S.get(url, headers={'Range': f'bytes={van}-{van+n-1}'}, timeout=60)
            if r.status_code == 206: return r.content
        except requests.RequestException: pass
        time.sleep(2*(i+1))
    raise IOError('het weermodel is niet te lezen')

def straling(url, van):
    """Opgetelde zonnestraling (J/m2) rond Amsterdam uit een uurbestand."""
    b = lees(url, van+760_000, 1_300_000); i = b.find(b'GRIB')
    while 0 <= i < len(b)-8:
        L = int.from_bytes(b[i+4:i+7], 'big')
        if i+L > len(b): break
        if b[i+L-4:i+L] != b'7777': i = b.find(b'GRIB', i+4); continue
        m = E.codes_new_from_message(b[i:i+L]); goed = E.codes_get(m, 'indicatorOfParameter') == 117
        v = E.codes_get_values(m).reshape(390, 390) if goed else None; E.codes_release(m)
        if goed:
            y, x = round((LAT-49)/((56.002-49)/389)), round(LON/(11.281/389))
            return float(v[y-VLAK:y+VLAK+1, x-VLAK:x+VLAK+1].mean())
        i = b.find(b'GRIB', i+L)
    raise IOError('geen straling gevonden')

def main():
    kop = {'Authorization': os.environ['KNMI_KEY'].strip()}
    r = S.get(BRON, params={'maxKeys': 1, 'sorting': 'desc', 'orderBy': 'created'}, headers=kop, timeout=40); r.raise_for_status()
    naam = r.json()['files'][0]['filename']; ronde = datetime.strptime(re.search(r'\d{10}', naam)[0], '%Y%m%d%H')
    r = S.get(f'{BRON}/{naam}/url', headers=kop, timeout=40); r.raise_for_status(); url = r.json()['temporaryDownloadUrl']
    plek, o = {}, 0
    while len(plek) < 61:
        h = lees(url, o, 512); n = h[:100].strip(b'\0').decode()
        if not n: break
        maat = int(h[124:136].strip(b'\0 '), 8)
        if n.endswith('_GB'): plek[int(n.split('_')[-2])//100] = o+512
        o += 512+(maat+511)//512*512
    som = {0: 0.}
    def tot(l):
        if l not in som: som[l] = straling(url, plek[l])
        return som[l]
    ms = lambda t: int(t.replace(tzinfo=timezone.utc).timestamp()*1000)
    vandaag = datetime.now(NL).date(); u, op, af = [], [], []
    for n in range(4):
        begin = datetime.combine(vandaag+timedelta(days=n), datetime.min.time(), NL).astimezone(timezone.utc).replace(tzinfo=None)
        licht = [begin+timedelta(minutes=i) for i in range(1440) if zonhoogte(begin+timedelta(minutes=i)) > -.0145]
        op.append(ms(licht[0])); af.append(ms(licht[-1])); uren = []
        for i in range(24):
            t = begin+i*U; l = int((t-ronde)/U); z = 0.; hoog = zonhoogte(t+U/2) > .087
            if hoog and l >= 0:
                # onder 5 graden zit de zon in de stad achter de huizen
                if l not in plek or l+1 not in plek: break      # zo ver kijkt het model niet
                # ijking op gemeten zon: onder 30% licht geen zon, vanaf 90% een heel uur
                z = min(1, max(0, ((tot(l+1)-tot(l))/3600/helder(t)-.3)/.6))*60
            uren.append([ms(t+U), round(z), int(hoog)])
        else: u += uren
    if len(u) < 24: sys.exit('Te weinig uren, verwachting niet vernieuwd.')
    json.dump(dict(r=ms(ronde), gemaakt=int(time.time()*1000), u=u, op=op, af=af), open('verwachting.json', 'w'), separators=(',', ':'))
    print('ronde', ronde, 'uren', len(u), 'zon per dag:', [sum(z for t, z, _ in u if op[i] < t <= af[i]+3_600_000) for i in range(len(u)//24)])

if __name__ == '__main__': main()
