"""Read-only summary of the most recent controller session; no camera or input."""
import json
from pathlib import Path


def main():
    path=Path(__file__).resolve().parent/'logs'/'controller.jsonl'
    if not path.exists():
        print('No diagnostic log yet. Run the controller first.')
        return
    rows=[]
    for line in path.read_text(encoding='utf-8').splitlines():
        try: row=json.loads(line)
        except ValueError: continue
        if row.get('event')=='session': rows=[]
        rows.append(row)
    print('Latest session (timestamps are UTC):')
    for row in rows:
        if row['event'] in ('session','input_state','gate','modifiers','ime_request','identity_correction','peace_trigger'):
            print(json.dumps(row,ensure_ascii=False))
    from collections import Counter
    for side,label in [('Left','移动'),('Right','射击')]:
        points=[r for r in rows if r['event']=='point' and r['side']==side]
        counts=Counter(r['reason'] for r in points)
        print(label+'诊断样本（状态变化及定时采样，不代表时长）',dict(counts))
        for r in [r for r in points if r.get('failures') and r['raw']=='none'][-3:]:
            print(r.get('time',r.get('ts')),r['reason'],'伸展率', [round(x,3) for x in r['reach']], '食指角度',round(r['pip'],1),'门限',r['limits'],'帧间隔ms',r['gap_ms'])
    timings=[r for r in rows if r['event']=='timing']
    if timings:
        for key in ('capture_fps','processing_fps','infer_ms','arrival_to_submit_ms','frame_wait_ms'):
            values=[r[key] for r in timings]
            print(f'{key}: {len(values)} samples, min={min(values):.1f}, mean={sum(values)/len(values):.1f}, max={max(values):.1f}')
    keys=[r for r in rows if r['event']=='key']
    for row in keys:
        if 'peace_to_key_ms' in row:
            print(row['time'],row['key'],'比耶候选到发键(ms)',row['peace_to_key_ms'])
    held=set(); conflicts=0
    for row in keys:
        if row['down']: held.add(row['key'])
        else: held.discard(row['key'])
        if 'LCTRL' in held and len(held)>1: conflicts+=1
    print(f'Own simulated key events: {len(keys)}; Ctrl-overlap observations: {conflicts}')
    print('This log cannot prove the cause of an IME change by itself; compare input_state changes with nearby key/modifier events.')
    print('Processing times exclude camera exposure/driver buffering and the game render response.')


if __name__=='__main__':
    main()
