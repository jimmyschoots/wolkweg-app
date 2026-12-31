"""Schrijft elke paar minuten nu.json op de tak 'stand': schijnt de zon op dit moment bij Amsterdam?"""
import json, math, os, re, subprocess, sys, time
from datetime import datetime, timedelta, timezone
import netCDF4, numpy as np, requests
from verwachting import zonhoogte

BRON = 'https://api.dataplatform.knmi.nl/open-data/v1/datasets/10-minute-in-situ-meteorological-observations/versions/1.0/files'
STATION, LAAG = '06240', math.radians(2)
nu = lambda: datetime.now(timezone.utc).replace(tzinfo=None)
klein = lambda s: 1098*s*math.exp(-.057/s)


def is_zon(h, k, wolken, minuten):
    """h: hoogte van de zon in graden. Hoe lager de zon, hoe strenger: dan lijkt grijze lucht al snel licht."""
    if minuten >= 7: return True
    return (h >= 2.5 and k >= .7 and wolken <= 4) or (h >= 3.5 and k >= .9) or (h >= 6 and k >= .8)

def meting():
    """Nieuwste meting: (einde van de tien minuten, deel van het licht bij blauwe lucht, schijnt de zon)."""
    kop = {'Authorization': os.environ['KNMI_KEY'].strip()}
    r = requests.get(BRON, params={'maxKeys': 1, 'sorting': 'desc', 'orderBy': 'created'}, headers=kop, timeout=30); r.raise_for_status()
    f = r.json()['files'][0]['filename']; t = datetime.strptime(re.search(r'\d{12}', f)[0], '%Y%m%d%H%M')
    r = requests.get(f'{BRON}/{f}/url', headers=kop, timeout=30); r.raise_for_status()
    d = netCDF4.Dataset('meting', memory=requests.get(r.json()['temporaryDownloadUrl'], timeout=60).content)
    i = [str(s) for s in d['station'][:]].index(STATION); g = lambda k: float(np.ma.filled(d[k][i, 0].astype(float), np.nan))
    licht, zon, wolken = g('qg'), g('ss'), g('nc'); d.close(); h = zonhoogte(t-timedelta(minutes=5))
    if h < LAAG or licht != licht: return t, None, False
    k = licht/klein(math.sin(h)); return t, k, is_zon(math.degrees(h), k, wolken, zon)

def stand():
    t, k, z = meting(); ms = int(t.replace(tzinfo=timezone.utc).timestamp()*1000)
    return dict(t=ms, k=None if k is None else round(k, 2), zon=bool(z), laag=math.degrees(zonhoogte(nu())) < 9)

def bewaar(s):
    os.makedirs('stand', exist_ok=True); json.dump(s, open('stand/nu.json', 'w'))
    c = lambda *a: subprocess.run(['git', '-C', 'stand', *a], check=True)
    c('add', 'nu.json'); c('commit', '-q', '--amend', '--allow-empty', '-m', 'Stand van nu'); c('push', '-q', '-f', 'origin', 'stand')

if __name__ == '__main__':
    begin, oud = time.time(), None
    while time.time()-begin < 335*60:
        try:
            s = stand()
            if s['t'] != oud: bewaar(s); oud = s['t']; print(datetime.now(timezone.utc).strftime('%H:%M'), s, flush=True)
        except Exception as e: print('lukt nu niet:', repr(e)[:120], flush=True)
        if zonhoogte(nu()) < 0 and zonhoogte(nu()+timedelta(hours=1)) < 0: break     # donker
        time.sleep(90)
