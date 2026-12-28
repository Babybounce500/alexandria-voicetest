# -*- coding: utf-8 -*-
"""Eine einzelne, eigenstaendige HTML5-Datei pro Folien-Deck (16:9, Sprechertext, Untertitel, Autoplay).
  py tools/alex_deck_html.py --out <ordner> --ids a,b,c      (Decks aus web/slides oder work/slides-haiku/out)
Keine Netzaufrufe, keine externen Dateien. Texte werden nur per textContent gesetzt.
Sprecher: Sprachausgabe des Browsers (speechSynthesis); Videoaufnahme z. B. per Bildschirmaufnahme oder alex_video.py."""
import argparse, json, pathlib, sys

R = pathlib.Path(__file__).resolve().parent.parent

PAGE = r"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex"><title>__TITLE__ - Slides</title><style>
:root{--bg:#0b1220;--fg:#e8eefc;--mut:#9fb0d0;--ac:#6ea8ff;--card:#141d33;--ok:#58d68d}
*{box-sizing:border-box}html,body{margin:0;height:100%;background:#000;color:var(--fg);font-family:system-ui,Segoe UI,Roboto,sans-serif}
#wrap{position:fixed;inset:0;display:flex;align-items:center;justify-content:center}
#stage{width:min(100vw,177.78vh);height:min(56.25vw,100vh);background:radial-gradient(1200px 700px at 20% 0%,#16254a,var(--bg));position:relative;overflow:hidden;font-size:min(1.9vw,3.4vh)}
#slide{position:absolute;inset:6% 7% 17% 7%;display:flex;flex-direction:column;justify-content:center;animation:in .5s ease}
@keyframes in{from{opacity:0;transform:translateY(1.2em)}to{opacity:1;transform:none}}
h1{font-size:2.6em;margin:0 0 .4em;line-height:1.1}h2{font-size:1.9em;margin:0 0 .6em;color:var(--ac)}
.hook{font-size:1.35em;color:var(--mut);max-width:34em;line-height:1.4}.tag{color:var(--mut);letter-spacing:.14em;text-transform:uppercase;font-size:.7em;margin-bottom:1em}
.grid{display:grid;gap:.9em}.c3{grid-template-columns:repeat(3,1fr)}.c2{grid-template-columns:repeat(2,1fr)}
.card{background:var(--card);border:1px solid #243256;border-radius:.7em;padding:.8em 1em;animation:in .6s ease backwards}
.big{font-size:2.3em;font-weight:700;color:var(--ac);line-height:1}.lbl{margin-top:.4em;color:var(--fg);line-height:1.3}
.tl{border-left:.18em solid var(--ac);margin-left:.4em;padding-left:1.1em}.tl div{margin:.55em 0}.tl b{color:var(--ac);margin-right:.7em}
.steps{counter-reset:s}.steps .card{display:flex;gap:.8em;align-items:baseline}.steps .card:before{counter-increment:s;content:counter(s);color:var(--ac);font-weight:700;font-size:1.4em}
ul{margin:0;padding-left:1.1em;line-height:1.5}li{margin:.3em 0}.term{color:var(--ac);font-weight:700}
.q button{display:block;width:100%;text-align:left;margin:.45em 0;padding:.55em .9em;border-radius:.6em;border:1px solid #243256;background:var(--card);color:var(--fg);font:inherit;cursor:pointer}
.q button.ok{border-color:var(--ok);background:#12301f}.ans{color:var(--ok);margin-top:.8em;visibility:hidden}.show .ans{visibility:visible}
#cap{position:absolute;left:7%;right:7%;bottom:9%;font-size:.95em;color:#d7e2fa;background:rgba(0,0,0,.45);padding:.45em .8em;border-radius:.5em;text-align:center;min-height:2.2em}
#bar{position:absolute;left:0;right:0;bottom:0;height:7%;display:flex;gap:.6em;align-items:center;justify-content:center;opacity:.85}
#bar button{background:#1b2a4d;color:var(--fg);border:1px solid #30467c;border-radius:.5em;padding:.25em .8em;font:inherit;font-size:.8em;cursor:pointer}
#n{position:absolute;right:2.5%;top:3%;color:var(--mut);font-size:.7em}
body.clean #bar,body.clean #n{display:none}
</style></head><body><div id="wrap"><div id="stage"><div id="n"></div><div id="slide"></div><div id="cap"></div>
<div id="bar"><button id="b0">Back</button><button id="b1">Play with voice</button><button id="b2">Next</button><button id="b3">Fullscreen</button><button id="b4">Clean view</button></div></div></div>
<script id="deck" type="application/json">__DATA__</script>
<script>
(function(){
var D=JSON.parse(document.getElementById('deck').textContent),S=D.slides.slice(),i=0,auto=false,tmr=null;
S.unshift({type:'title'});
var root=document.getElementById('slide'),cap=document.getElementById('cap'),num=document.getElementById('n');
function E(t,c,x){var e=document.createElement(t);if(c)e.className=c;if(x!==undefined)e.textContent=x;return e}
function A(p,k){k.forEach(function(c){p.appendChild(c)});return p}
function card(i){var c=E('div','card');c.style.animationDelay=(i*0.18)+'s';return c}
function render(){
 var s=S[i];root.textContent='';root.className='';
 if(s.type==='title'){A(root,[E('div','tag','Alexandria'),E('h1','',D.title),E('div','hook',D.hook||'')]);}
 else{
  if(s.title)root.appendChild(E('h2','',s.title));
  if(s.type==='keyfacts'){var g=E('div','grid c3');(s.facts||[]).forEach(function(f,k){var c=card(k);A(c,[E('div','big',f.value),E('div','lbl',f.label)]);g.appendChild(c)});root.appendChild(g)}
  else if(s.type==='timeline'){var t=E('div','tl');(s.events||[]).forEach(function(e,k){var d=E('div');d.style.animation='in .6s ease backwards';d.style.animationDelay=(k*.2)+'s';A(d,[E('b','',e.when),E('span','',e.what)]);t.appendChild(d)});root.appendChild(t)}
  else if(s.type==='process'){var p=E('div','grid steps');(s.steps||[]).forEach(function(e,k){var c=card(k);A(c,[E('span','term',e.head+': '),E('span','',e.text)]);p.appendChild(c)});root.appendChild(p)}
  else if(s.type==='bullets'){var u=E('ul');(s.bullets||[]).forEach(function(b){var l=E('li');A(l,[E('span','term',b.term+': '),E('span','',b.text)]);u.appendChild(l)});root.appendChild(u)}
  else if(s.type==='list'){var g2=E('div','grid c2');(s.items||[]).forEach(function(b,k){var c=card(k);A(c,[E('div','term',b.label),E('div','lbl',b.text)]);g2.appendChild(c)});root.appendChild(g2)}
  else if(s.type==='compare'){var g3=E('div','grid c'+Math.min(3,(s.columns||[]).length||2));(s.columns||[]).forEach(function(cl,k){var c=card(k);c.appendChild(E('div','term',cl.head));var u2=E('ul');(cl.points||[]).forEach(function(x){u2.appendChild(E('li','',x))});c.appendChild(u2);g3.appendChild(c)});root.appendChild(g3)}
  else if(s.type==='quiz'){root.className='q';root.appendChild(E('h2','',s.question));(s.choices||[]).forEach(function(c){var b=E('button','',c);b.onclick=function(){root.classList.add('show')};root.appendChild(b)});root.appendChild(E('div','ans',s.answer||''))}
  else if(s.type==='summary'){var u3=E('ul');(s.points||[]).forEach(function(x){u3.appendChild(E('li','',x))});root.appendChild(u3)}
  else if(s.type==='definition'){var c4=card(0);A(c4,[E('div','big',s.term||''),E('div','lbl',s.text||'')]);if(s.example)c4.appendChild(E('div','hook','e.g. '+s.example));root.appendChild(c4)}
  else if(s.type==='callout'){var c5=card(0);c5.appendChild(E('div','hook',s.text||''));root.appendChild(c5)}
  else{root.appendChild(E('div','hook',s.narration||''))}
 }
 num.textContent=(i+1)+' / '+S.length;
 var nar=s.type==='title'?(D.title+'. '+(D.hook||'')):(s.narration||'');cap.textContent=nar;
}
function stopV(){try{speechSynthesis.cancel()}catch(e){}clearTimeout(tmr)}
function speak(){
 stopV();var s=S[i],txt=s.type==='title'?(D.title+'. '+(D.hook||'')):(s.narration||'');
 var go=function(){if(auto&&i<S.length-1){i++;render();speak()}else if(auto){auto=false;document.getElementById('b1').textContent='Play with voice'}};
 if(!('speechSynthesis' in window)){tmr=setTimeout(go,Math.max(4000,txt.split(' ').length*380));return}
 var u=new SpeechSynthesisUtterance(txt);u.lang='en-US';u.rate=0.95;
 var v=speechSynthesis.getVoices().filter(function(x){return /^en/i.test(x.lang)});if(v.length){var best=v.filter(function(x){return /natural|online|neural/i.test(x.name)})[0]||v[0];u.voice=best}
 u.onend=function(){tmr=setTimeout(go,700)};u.onerror=function(){tmr=setTimeout(go,Math.max(4000,txt.split(' ').length*380))};speechSynthesis.speak(u)
}
function go(d){stopV();auto=false;document.getElementById('b1').textContent='Play with voice';i=Math.max(0,Math.min(S.length-1,i+d));render()}
document.getElementById('b0').onclick=function(){go(-1)};document.getElementById('b2').onclick=function(){go(1)};
document.getElementById('b1').onclick=function(){if(auto){auto=false;stopV();this.textContent='Play with voice'}else{auto=true;this.textContent='Pause';speak()}};
document.getElementById('b3').onclick=function(){var e=document.documentElement;(document.fullscreenElement?document.exitFullscreen():e.requestFullscreen&&e.requestFullscreen())};
document.getElementById('b4').onclick=function(){document.body.classList.toggle('clean')};
document.addEventListener('keydown',function(e){if(e.key==='ArrowRight'||e.key===' '){e.preventDefault();go(1)}else if(e.key==='ArrowLeft')go(-1);else if(e.key==='f')document.getElementById('b3').onclick();else if(e.key==='c')document.body.classList.toggle('clean');else if(e.key==='p')document.getElementById('b1').onclick()});
render();
window.__count=function(){return S.length};
window.__narration=function(k){var x=S[k];return x.type==='title'?(D.title+'. '+(D.hook||'')):(x.narration||'')};
window.__show=function(k,t){document.body.classList.add('clean');stopV();i=k;render();document.getAnimations().forEach(function(a){a.pause();a.currentTime=t*1000})};
})();
</script></body></html>"""


def load(i):
    import os
    dd = os.environ.get("DECK_DIR")
    for f in ((pathlib.Path(dd) / f"{i}.json",) if dd else ()) + (R / "web/slides" / f"{i}.json", R / "work/slides-haiku/out" / f"{i}.json"):
        if f.exists():
            return json.loads(f.read_text(encoding="utf-8"))
    raise FileNotFoundError(i)


def build(i, out):  # gibt den Pfad zurueck
    d = load(i)
    data = json.dumps(d, ensure_ascii=False).replace("</", "<\\/").replace("<!--", "<\\!--")
    title = d.get("title", i).replace("&", "&amp;").replace("<", "&lt;")
    (out / f"{i}.html").write_text(PAGE.replace("__TITLE__", title).replace("__DATA__", data), encoding="utf-8")
    return out / f"{i}.html"


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--out", required=True); ap.add_argument("--ids", required=True)
    a = ap.parse_args(); out = pathlib.Path(a.out); out.mkdir(parents=True, exist_ok=True)
    for i in a.ids.split(","):
        build(i.strip(), out); print("ok", i)


if __name__ == "__main__":
    main()
