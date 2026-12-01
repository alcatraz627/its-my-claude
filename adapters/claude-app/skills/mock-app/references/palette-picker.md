# Palette picker: choose colors for groups by playing with them

A taste call about color for several groups (table header bands per column
group, tag colors, chart series) is faster to rule on with controls than with
a list of swatches. Build this artifact, let the user play, and take the
summary they copy back as the ruling.

## What it does

- One panel per group, each with a header fill and a body fill. A body fill may
  be "none" (white).
- A live preview of the real thing the colors will style (a table with the
  actual group and column names), not a generic swatch strip.
- The header text color is chosen automatically, white or dark, whichever has
  the higher WCAG contrast against the fill. The panel shows the ratio and turns
  it red below 4.5:1.
- A summary block at the bottom with every group's final values, in a form the
  user can copy and paste back to Claude.
- A dark and light toggle for the page itself. The preview table keeps its own
  light surface, because the thing being styled is not themed by the page.

## Reference build

Plain HTML with no dependencies. Replace the `COLS` rows with the real columns,
and add a palette family list (a `<select>` of named shades) if the user wants
named choices instead of a free color input.

```html
<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Palette picker</title>
<style>
:root{--bg:#0f1115;--surface:#1a1d23;--text:#e6e8eb;--dim:#9aa0a6;--border:#2a2e35}
[data-theme=light]{--bg:#f5f6f8;--surface:#fff;--text:#1a1d23;--dim:#5f6368;--border:#e2e5ea}
body{margin:0;padding:24px;background:var(--bg);color:var(--text);font:14px/1.5 system-ui,sans-serif}
header{display:flex;justify-content:space-between;align-items:center}h1{font-size:19px;margin:0}
button{background:var(--surface);color:var(--text);border:1px solid var(--border);border-radius:8px;padding:7px 13px;cursor:pointer}
.controls{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:16px;margin:16px 0}
.group{background:var(--surface);border:1px solid var(--border);border-radius:12px;padding:14px}
.group label{display:block;font-size:12px;color:var(--dim);margin:8px 0 3px}
.cr{font-size:12px;color:var(--dim);margin-top:8px}.bad{color:#ff8888}
table{border-collapse:collapse;width:100%;color:#1a1d23;table-layout:fixed}
th,td{border:1px solid #c9ccd1;padding:7px 9px;text-align:left;overflow-wrap:anywhere}
.out{margin-top:16px;background:var(--surface);border:1px solid var(--border);border-radius:10px;padding:14px;font:12px ui-monospace,monospace;white-space:pre-wrap}
</style></head><body data-theme="dark">
<header><h1>Pick colors for each group</h1>
<button id="theme">Switch theme</button></header>
<p style="color:var(--dim)">Header text is chosen by contrast. Copy the summary at the bottom and send it back.</p>
<div class="controls" id="controls"></div><table id="preview"></table><div class="out" id="out"></div>
<script>
const COLS=[["Name","identity","Ada"],["Role","identity","Engineer"],["Status","state","Active"],["Notes","other","None"]];
const DEF={identity:{header:"#334155",body:"#f1f5f9"},state:{header:"#2563eb",body:"#eff6ff"},other:{header:"#e2e8f0",body:"#ffffff"}};
const lin=c=>(c/=255)<=.03928?c/12.92:((c+.055)/1.055)**2.4;
const lum=h=>{const n=parseInt(h.slice(1),16);return .2126*lin(n>>16)+.7152*lin((n>>8)&255)+.0722*lin(n&255)};
const ratio=(a,b)=>{const[x,y]=[lum(a),lum(b)].sort((p,q)=>q-p);return(x+.05)/(y+.05)};
const best=bg=>{const w=ratio("#ffffff",bg),d=ratio("#1e293b",bg);return w>=d?["#ffffff",w]:["#1e293b",d]};
const state=JSON.parse(JSON.stringify(DEF));
const $=id=>document.getElementById(id);
Object.keys(DEF).forEach(g=>{const d=document.createElement("div");d.className="group";
 d.innerHTML=`<b>${g}</b><label>header fill</label><input type="color" id="${g}-h" value="${DEF[g].header}">
 <label>body fill</label><input type="color" id="${g}-b" value="${DEF[g].body}"><div class="cr" id="${g}-cr"></div>`;
 $("controls").appendChild(d);
 $(g+"-h").oninput=e=>{state[g].header=e.target.value;render()};$(g+"-b").oninput=e=>{state[g].body=e.target.value;render()};});
function render(){
 $("preview").innerHTML="<tr>"+COLS.map(([n,g])=>`<th style="background:${state[g].header};color:${best(state[g].header)[0]}">${n}</th>`).join("")+"</tr>"+
  [0,1].map(()=>"<tr>"+COLS.map(([n,g,s])=>`<td style="background:${state[g].body}">${s}</td>`).join("")+"</tr>").join("");
 let o="Chosen palette:\n";
 Object.keys(DEF).forEach(g=>{const[t,r]=best(state[g].header);
  $(g+"-cr").innerHTML=`text ${t==="#ffffff"?"white":"dark"} at <span class="${r>=4.5?"":"bad"}">${r.toFixed(1)}:1</span>`;
  o+=`${g.padEnd(10)} header ${state[g].header}  text ${t}  body ${state[g].body}\n`;});
 $("out").textContent=o;}
$("theme").onclick=()=>{const b=document.body;b.dataset.theme=b.dataset.theme==="dark"?"light":"dark"};
render();
</script></body></html>
```

## Using it

1. Fill `COLS` and the starting `DEF` from the user's real columns and current
   colors, measured from their source and not remembered.
2. Publish it as an artifact and ask the user to play, then paste the summary
   back.
3. Treat the pasted summary as the ruling. Record it in the mock's decisions
   list or the design rulings record, with the date.
4. Check the pasted values yourself before building: any header fill under
   4.5:1 against its text color is a defect to raise, not to ship.
