"""Страница разбора сессии: весь ролик со звуком, отметки, заикания, сохранения — в одном окне браузера.

  py -3 scripts/review_page.py sessions/<id> [--ffmpeg путь]

Делает:
  F:\\sublustrum-video\\<id>\\review.mp4 — ролик без перекодирования картинки + системный звук FLAC (без потерь; PCM браузер в mp4 не играет),
      звук сдвинут по started_at из clock.json и audio.json; faststart, чтобы браузер перематывал сразу;
  sessions/<id>/review.html — открыть двойным щелчком.

На странице: плеер; список отметок (F12 и чат) с кадром Steam, временем в ролике, сохранением перед ней
и сводкой кадров/потоков; кнопка «смотреть» ставит ролик за 30 с до отметки. Заикания дольше 100 мс
из hitches.json — кнопками на ленте. «Отметить здесь» добавляет свою отметку на текущую секунду ролика.
Фразы пишутся в поле у отметки и хранятся в браузере (localStorage); «Скопировать для чата» собирает
их в текст — его вставляешь в чат, я переношу в marks.jsonl и тикеты.
"""
from __future__ import annotations

import argparse
import html
import json
import subprocess
from datetime import datetime
from pathlib import Path


def load_json(p: Path):
    return json.loads(p.read_text(encoding="utf-8-sig")) if p.exists() else None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("session")
    ap.add_argument("--ffmpeg", default=str(Path.home() / "tools/ffmpeg/bin/ffmpeg.exe"))
    ap.add_argument("--force", action="store_true", help="пересобрать review.mp4")
    args = ap.parse_args()
    sess = Path(args.session).resolve()
    video_dir = sess / "video"
    clock = load_json(video_dir / "clock.json")
    if not clock:
        print("нет clock.json — ролика нет")
        return 2
    src = Path(clock["video"])
    zero = datetime.fromisoformat(clock["started_at"])
    mp4 = src.with_name("review.mp4")

    if args.force or not mp4.exists():
        cmd = [args.ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-i", str(src)]
        audio = Path(clock["audio"]) if clock.get("audio") else None
        meta = load_json(audio.with_name("audio.json")) if audio else None
        if audio and audio.exists() and meta:
            off = (zero - datetime.fromisoformat(meta["started_at"])).total_seconds()
            if off >= 0:
                cmd += ["-ss", f"{off:.3f}"]
            else:
                cmd += ["-itsoffset", f"{-off:.3f}"]
            cmd += ["-f", "s16le", "-ar", str(meta["rate"]), "-ac", str(meta["channels"]), "-i", str(audio),
                    "-map", "0:v", "-map", "1:a", "-c:a", "flac", "-strict", "experimental"]
        cmd += ["-c:v", "copy", "-movflags", "+faststart", str(mp4)]
        print("собираю", mp4)
        if subprocess.run(cmd).returncode != 0:
            return 1

    def vt(wall: str) -> float:
        return round((datetime.fromisoformat(wall) - zero).total_seconds(), 1)

    index = load_json(video_dir / "clips" / "index.json") or []
    marks = []
    for e in index:
        ps, cs = e.get("pmcap_summary") or {}, e.get("cpu_summary") or {}
        info = []
        if ps:
            info.append(f"кадров {ps['frames']}, худший {ps['frame_ms_max']:.0f} мс, >33 мс: {ps['frames_over_33ms']}")
        if cs:
            info.append(f"поток max {cs['thread_max']:.0f}% (#{cs['thread_max_id']}), Tctl {cs.get('cpu_tctl_max')}")
        marks.append({"id": e["clip"], "t": vt(e["wall"]), "wall": e["wall"][11:19], "source": e.get("source"),
                      "text": e.get("text", ""), "save": e.get("save"), "info": "; ".join(info),
                      "shot": next((json.loads(l).get("shot") for l in (video_dir / "marks.jsonl").read_text(
                          encoding="utf-8-sig").splitlines() if l.strip() and json.loads(l)["wall"] == e["wall"]), None)})
    hitches = []
    hj = load_json(video_dir / "hitches.json")
    if hj:
        for ev in hj["events"]:
            if ev["worst_ms"] > 100 and not ev["load"]:
                hitches.append({"t": vt(ev["start"]), "ms": ev["worst_ms"]})
    saves = []
    si = sess / "saves" / "index.jsonl"
    if si.exists():
        for l in si.read_text(encoding="utf-8-sig").splitlines():
            if l.strip():
                s = json.loads(l)
                saves.append({"t": vt(s["wall"]), "dir": s["dir"], "reason": s["reason"],
                              "what": ", ".join(c.split(".")[0] for c in s["changed"] if c.endswith(".sub"))})

    data = {"session": sess.name, "marks": marks, "hitches": hitches, "saves": saves}
    page = PAGE.replace("__VIDEO__", html.escape(mp4.as_uri())).replace("__TITLE__", sess.name) \
               .replace("__DATA__", json.dumps(data, ensure_ascii=False))
    (sess / "review.html").write_text(page, encoding="utf-8")
    print(sess / "review.html")
    return 0


PAGE = r"""<!doctype html><html lang="ru"><head><meta charset="utf-8"><title>Разбор __TITLE__</title>
<style>
body{font:14px system-ui,Segoe UI,sans-serif;margin:0;background:#15171c;color:#e6e8ee;display:flex;height:100vh}
#left{flex:1;display:flex;flex-direction:column;min-width:0;padding:10px}
video{width:100%;max-height:72vh;background:#000}
#lane{position:relative;height:34px;background:#23262e;margin-top:6px;border-radius:4px;cursor:pointer}
#lane i{position:absolute;top:0;width:2px;height:100%}
#cur{background:#fff}
.lm{background:#f5c542}.lh{background:#e5484d;opacity:.7}.ls{background:#3fb6a8}
#legend{font-size:12px;color:#9aa0ab;margin-top:4px}
#bar{margin-top:8px;display:flex;gap:8px}
#right{width:460px;overflow:auto;border-left:1px solid #2c3038;padding:10px}
.m{border:1px solid #2c3038;border-radius:6px;padding:8px;margin-bottom:8px}
.m.on{border-color:#f5c542}
.m img{width:100%;margin-top:6px;border-radius:3px;cursor:zoom-in}
.m textarea{width:100%;box-sizing:border-box;margin-top:6px;background:#0f1115;color:#e6e8ee;border:1px solid #2c3038;border-radius:4px;min-height:40px;font:inherit}
.small{font-size:12px;color:#9aa0ab}
button{background:#2c3038;color:#e6e8ee;border:0;border-radius:4px;padding:5px 10px;cursor:pointer}
button:hover{background:#3a3f4a}
h3{margin:4px 0 8px}
</style></head><body>
<div id="left">
 <video id="v" src="__VIDEO__" controls preload="metadata"></video>
 <div id="lane"><i id="cur"></i></div>
 <div id="legend">жёлтые — отметки, красные — заикания &gt;100 мс, бирюзовые — сохранения игры. Щелчок по ленте — перемотка. Стрелки ←/→ — 5 с, пробел — пауза.</div>
 <div id="bar"><button id="add">Отметить здесь</button><button id="copy">Скопировать для чата</button><span id="msg" class="small"></span></div>
 <div class="small" id="saves" style="margin-top:8px"></div>
</div>
<div id="right"><h3>Отметки __TITLE__</h3><div id="list"></div></div>
<script>
const D=__DATA__, v=document.getElementById('v'), lane=document.getElementById('lane'), key='review-'+D.session;
let notes=JSON.parse(localStorage.getItem(key)||'{"text":{},"extra":[]}');
const save=()=>localStorage.setItem(key,JSON.stringify(notes));
const fmt=s=>{s=Math.max(0,Math.round(s));return String(Math.floor(s/60)).padStart(2,'0')+':'+String(s%60).padStart(2,'0')};
function all(){return D.marks.concat(notes.extra).sort((a,b)=>a.t-b.t)}
function render(){
 const L=document.getElementById('list'); L.innerHTML='';
 for(const m of all()){
  const d=document.createElement('div'); d.className='m'; d.dataset.t=m.t;
  d.innerHTML=`<b>${m.id}</b> · ${fmt(m.t)} в ролике${m.wall?' · '+m.wall:''} · ${m.source||'своя'}
   <button style="float:right">смотреть</button>
   <div class="small">${m.save?'сохранение перед отметкой: '+m.save:''}${m.info?'<br>'+m.info:''}</div>
   ${m.shot?`<img src="${m.shot}" loading="lazy">`:''}
   <textarea placeholder="что это было">${notes.text[m.id]??m.text??''}</textarea>`;
  d.querySelector('button').onclick=()=>{v.currentTime=Math.max(0,m.t-(m.source==='f12'?30:m.source==='chat'?60:10));v.play()};
  d.querySelector('textarea').oninput=e=>{notes.text[m.id]=e.target.value;save()};
  const img=d.querySelector('img'); if(img) img.onclick=()=>window.open(m.shot);
  L.appendChild(d);
 }
}
function pins(){
 const dur=v.duration||1; lane.querySelectorAll('i:not(#cur)').forEach(x=>x.remove());
 const add=(t,c,title,go)=>{const i=document.createElement('i');i.className=c;i.style.left=(100*t/dur)+'%';i.title=title;i.onclick=e=>{e.stopPropagation();v.currentTime=go};lane.appendChild(i)};
 D.hitches.forEach(h=>add(h.t,'lh',`заикание ${h.ms} мс, ${fmt(h.t)}`,Math.max(0,h.t-3)));
 D.saves.forEach(s=>add(s.t,'ls',`сохранение ${s.dir} ${s.what}`,Math.max(0,s.t-10)));
 all().forEach(m=>add(m.t,'lm',`${m.id} ${fmt(m.t)}`,Math.max(0,m.t-30)));
 document.getElementById('saves').textContent='Сохранения: '+D.saves.map(s=>`${fmt(s.t)} ${s.reason==='change'?s.what||'?':s.reason} (saves/${s.dir})`).join(' · ');
}
lane.onclick=e=>{const r=lane.getBoundingClientRect();v.currentTime=(e.clientX-r.left)/r.width*(v.duration||0)};
v.addEventListener('loadedmetadata',pins);
v.addEventListener('timeupdate',()=>{document.getElementById('cur').style.left=(100*v.currentTime/(v.duration||1))+'%';
 document.querySelectorAll('.m').forEach(d=>d.classList.toggle('on',Math.abs(d.dataset.t-v.currentTime)<20))});
document.getElementById('add').onclick=()=>{const n=notes.extra.length+1;notes.extra.push({id:'n'+String(n).padStart(2,'0'),t:Math.round(v.currentTime*10)/10,source:'своя'});save();render();pins()};
document.getElementById('copy').onclick=()=>{const t=all().map(m=>`${m.id} ${fmt(m.t)}${m.wall?' ('+m.wall+')':''}: ${(notes.text[m.id]??m.text??'').trim()||'—'}`).join('\n');
 navigator.clipboard.writeText(t).then(()=>document.getElementById('msg').textContent='скопировано, вставь в чат')};
document.addEventListener('keydown',e=>{if(e.target.tagName==='TEXTAREA')return;if(e.key==='ArrowRight')v.currentTime+=5;if(e.key==='ArrowLeft')v.currentTime-=5;if(e.key===' '){e.preventDefault();v.paused?v.play():v.pause()}});
render();
</script></body></html>
"""

if __name__ == "__main__":
    raise SystemExit(main())
