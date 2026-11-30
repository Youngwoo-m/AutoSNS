"""Windows 작업 스케줄러의 \\AutoSNS\\ 작업을 콘솔이 쓰던 launchd plist 모양으로 읽는다(2026-12-01).

Mac 시절 콘솔은 ~/Library/LaunchAgents/com.smuds.<작업>.plist 를 읽었다. 2026-11-06 부터 Windows PC 만 쓰므로
작업 일정·켜짐·마지막 실행은 Get-ScheduledTask 로 읽고, 화면·감시 코드가 그대로 쓸 수 있게
StartCalendarInterval·StartInterval·ProgramArguments·StandardOutPath 칸을 만들어 준다.

작업 키는 실행 인자에서 정한다:
  run_dept.py <키>              → <키>                 (예: instacards.weekly, 시각별로 .0815 같은 꼬리가 붙은 작업도 하나로)
  run_personal.py claude <키>   → claude.<키>
  run_personal.py <키>          → run_personal.EXTRA[<키>]['axjob'] (예: geoai-morning → geoai.daily)
  run_reports.py <키>           → <키>
실행 시각은 run_dept.py·run_personal.py·run_reports.py 의 작업 정의가 정한다. 콘솔은 켜고 끄기·지금 실행만 한다.
"""
import datetime
import importlib.util
import json
import os
import re
import shlex
import subprocess
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FOLDER = '\\AutoSNS\\'
NEVER = 267011            # SCHED_S_TASK_HAS_NOT_RUN
_CACHE = {'at': 0.0, 'rows': None}
_LOCK = threading.Lock()
TTL = 20

_PS = r"""[Console]::OutputEncoding=[Text.Encoding]::UTF8
$ErrorActionPreference='Stop'
@(Get-ScheduledTask -TaskPath '\AutoSNS\' | % { $i = $_ | Get-ScheduledTaskInfo
 [pscustomobject]@{name=$_.TaskName; state="$($_.State)"
  last=$(if($i.LastRunTime){$i.LastRunTime.ToString('s')}else{''}); result=$i.LastTaskResult
  next=$(if($i.NextRunTime){$i.NextRunTime.ToString('s')}else{''})
  exec=$_.Actions[0].Execute; args=$_.Actions[0].Arguments
  triggers=@($_.Triggers | % { [pscustomobject]@{cls=$_.CimClass.CimClassName; start=$_.StartBoundary; days=$_.DaysOfWeek; interval=$_.Repetition.Interval; enabled=$_.Enabled} }) } }) | ConvertTo-Json -Depth 5 -Compress"""


def _run(args, timeout=60):
    kw = {'creationflags': 0x08000000} if os.name == 'nt' else {}   # CREATE_NO_WINDOW
    return subprocess.run(args, capture_output=True, timeout=timeout, **kw)


def raw(refresh=False):
    """\\AutoSNS\\ 작업 원자료 목록. 20초 동안은 같은 결과를 쓴다(조회에 약 4초)."""
    with _LOCK:
        if not refresh and _CACHE['rows'] is not None and time.time() - _CACHE['at'] < TTL:
            return _CACHE['rows']
        if os.name != 'nt':
            rows = []
        else:
            r = _run(['powershell', '-NoProfile', '-NonInteractive', '-Command', _PS])
            if r.returncode:
                raise RuntimeError('예약 작업 조회 실패: ' + r.stderr.decode('utf-8', 'replace').strip()[:200])
            out = r.stdout.decode('utf-8-sig', 'replace').strip()
            rows = json.loads(out) if out else []
            rows = rows if isinstance(rows, list) else [rows]
        _CACHE.update(at=time.time(), rows=rows)
        return rows


def _load(path, name):
    try:
        s = importlib.util.spec_from_file_location(name, path)
        m = importlib.util.module_from_spec(s)
        s.loader.exec_module(m)
        return m
    except Exception:  # noqa: BLE001
        return None


_MODS = {}


def _mod(which):
    if which not in _MODS:
        path = {'dept': ROOT / 'dept' / 'run_dept.py', 'personal': ROOT / 'personal' / 'run_personal.py'}[which]
        _MODS[which] = _load(path, f'ax_run_{which}')
    return _MODS[which]


def _argv(row):
    try:
        return shlex.split(row.get('args') or '', posix=False)
    except ValueError:
        return (row.get('args') or '').split()


def key_of(row):
    """작업 하나 → (콘솔 작업 키, 로그 파일 목록)."""
    a = [x.strip('"') for x in _argv(row)]
    script = Path(a[0]).name if a else ''
    rest = a[1:]
    logs = []
    if script == 'run_dept.py' and rest:
        key = rest[0]
        m = _mod('dept')
        j = getattr(m, 'JOBS', {}).get(key, {}) if m else {}
        if j.get('claude'):
            logs.append(ROOT / 'personal' / 'claude-jobs' / 'logs' / f"{j['claude']}.log")
        elif j.get('log'):
            d, n = j['log']
            logs.append(Path(d) / n if n.startswith('logs') else Path(d) / 'logs' / n)
        return key, logs
    if script == 'run_personal.py' and rest:
        if rest[0] == 'claude' and len(rest) > 1:
            return f'claude.{rest[1]}', [ROOT / 'personal' / 'claude-jobs' / 'logs' / f'{rest[1]}.log']
        m = _mod('personal')
        e = getattr(m, 'EXTRA', {}).get(rest[0], {}) if m else {}
        if e.get('log'):
            logs.append(Path(e['cwd']) / 'logs' / e['log'])
        return e.get('axjob') or f'personal.{rest[0]}', logs
    if script == 'run_reports.py' and rest:
        return rest[0], [Path(a[0]).parent / 'logs' / f'{rest[0]}.log']
    name = row['name']
    return re.sub(r'^(dept|personal|common)\.|\.\d{4}$', '', name), logs


def _iso_dur(s):
    m = re.fullmatch(r'P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?', s or '')
    if not m:
        return 0
    d, h, mi, se = (int(x or 0) for x in m.groups())
    return ((d * 24 + h) * 60 + mi) * 60 + se


def _intervals(row):
    """트리거 → launchd 모양 일정. (StartCalendarInterval 목록, StartInterval 초, 한 번 실행 시각)"""
    ivs, every, once = [], 0, []
    for t in row.get('triggers') or []:
        if t.get('enabled') is False or not t.get('start'):
            continue
        st = datetime.datetime.fromisoformat(t['start'][:19])
        base = {'Hour': st.hour, 'Minute': st.minute}
        cls = t.get('cls') or ''
        rep = _iso_dur(t.get('interval'))
        if rep:
            every = rep
        elif cls == 'MSFT_TaskDailyTrigger':
            ivs.append(base)
        elif cls == 'MSFT_TaskWeeklyTrigger':
            mask = int(t.get('days') or 0)
            ivs += [{**base, 'Weekday': d} for d in range(7) if mask & (1 << d)]   # 1=일 2=월 … 64=토
        elif cls == 'MSFT_TaskTrigger' and row.get('next'):   # 월간 트리거는 세부 칸이 안 보여 다음 실행일로 날짜를 잡는다
            ivs.append({**base, 'Day': datetime.datetime.fromisoformat(row['next'][:19]).day})
        elif cls == 'MSFT_TaskTimeTrigger':
            once.append(st.isoformat(timespec='minutes'))   # 한 번만 도는 작업(예약 발행)
    return ivs, every, once


def _when_done(row):
    v = row.get('last') or ''
    return '' if not v or v.startswith('1999') or row.get('result') == NEVER else v[:16]


def jobs(refresh=False):
    """{작업 키: {'pl': plist 모양 dict, 'tasks': [전체 이름], 'on', 'disabled', 'running', 'exit', 'last', 'next'}}"""
    out = {}
    for row in raw(refresh):
        key, logs = key_of(row)
        j = out.setdefault(key, {'tasks': [], 'ivs': [], 'every': 0, 'once': [], 'logs': [], 'states': [], 'runs': [], 'next': [],
                                 'args': [row.get('exec', '').strip('"')] + [x.strip('"') for x in _argv(row)]})
        j['tasks'].append(FOLDER + row['name'])
        ivs, every, once = _intervals(row)
        j['ivs'] += ivs
        j['once'] += once
        j['every'] = j['every'] or every
        j['logs'] += [str(p) for p in logs if str(p) not in j['logs']]
        j['states'].append(row.get('state'))
        if _when_done(row):
            j['runs'].append((_when_done(row), row.get('result')))
        if row.get('next') and row.get('state') != 'Disabled':
            j['next'].append(row['next'][:16])
    for key, j in out.items():
        pl = {'Label': key, 'ProgramArguments': j['args']}
        if j['every']:
            pl['StartInterval'] = j['every']
        elif j['ivs']:
            pl['StartCalendarInterval'] = j['ivs'] if len(j['ivs']) > 1 else j['ivs'][0]
        elif j['once']:
            pl['OnceAt'] = sorted(j['once'])   # launchd 에 없던 칸: 한 번만 도는 예약
        if j['logs']:
            pl['StandardOutPath'] = j['logs'][0]
            if len(j['logs']) > 1:
                pl['StandardErrorPath'] = j['logs'][1]
        last = max(j['runs']) if j['runs'] else ('', None)
        res = last[1]
        out[key] = {'pl': pl, 'tasks': j['tasks'],
                    'on': any(s != 'Disabled' for s in j['states']),
                    'disabled': all(s == 'Disabled' for s in j['states']),
                    'running': any(s == 'Running' for s in j['states']),
                    'exit': '' if res in (None, NEVER) else str(res),
                    'last': last[0], 'next': sorted(j['next'])}
    return out


def pl(key):
    return jobs().get(key, {}).get('pl', {})


def runner_note(key):
    """run_dept.py 작업 정의의 note(예: naverjobs 「켜기 전에 사용자에게 확인」). 일부러 꺼 둔 작업 표시로 쓴다."""
    m = _mod('dept')
    return (getattr(m, 'JOBS', {}).get(key, {}).get('note') or '') if m else ''


def _schtasks(*args):
    r = _run(['schtasks', *args], timeout=30)
    if r.returncode:
        msg = (r.stderr or r.stdout).decode('mbcs' if os.name == 'nt' else 'utf-8', 'replace').strip()
        raise ValueError(f'schtasks {args[0]} 실패({r.returncode}): {msg[:200]}')


def set_enabled(key, on):
    j = jobs(refresh=True).get(key)
    if not j:
        raise ValueError(f'Windows 예약 작업이 없습니다: {key}')
    for n in j['tasks']:
        _schtasks('/Change', '/TN', n, '/ENABLE' if on else '/DISABLE')
    raw(refresh=True)


def run_now(key):
    j = jobs(refresh=True).get(key)
    if not j:
        raise ValueError(f'Windows 예약 작업이 없습니다: {key}')
    if not j['on']:
        raise ValueError('꺼진 작업입니다. 먼저 켜세요')
    _schtasks('/Run', '/TN', j['tasks'][0])   # 시각별로 나뉜 작업도 실행 내용은 같다
    raw(refresh=True)
