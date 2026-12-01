from __future__ import annotations

import html as _html
import json
import threading
import time
import traceback
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from . import credentials, groups, identity, local_store, oecd, team
from .config import DB_PATH, VERSION
from .llm import resolve_model, set_activity
from .model_catalog import list_models
from .pipeline import run_pipeline
from .sources import search_all

TASKS: dict[str, dict] = {}
LOCK = threading.Lock()

_VIEW_PAGE = """<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<title>%s · 题眼 LitRadar</title>
<style>
html,body{margin:0;background:#f6f7f9;color:#14181d}
.bar{position:sticky;top:0;display:flex;align-items:center;gap:12px;padding:10px 18px;background:#fff;border-bottom:1px solid rgba(0,0,0,.10);font:13px/1.6 system-ui,"Microsoft YaHei",sans-serif}
.bar b{font-weight:600}
.bar .sp{flex:1}
.bar button{border:1px solid rgba(0,0,0,.16);background:#fff;border-radius:6px;padding:4px 12px;font:inherit;cursor:pointer}
.bar button:hover{background:#f1f3f5}
.doc{max-width:900px;margin:22px auto 60px;background:#fff;border:1px solid rgba(0,0,0,.08);border-radius:10px;padding:34px 40px}
pre{margin:0;white-space:pre-wrap;word-break:break-word;font:15px/1.85 "Songti SC",SimSun,"Microsoft YaHei",serif}
</style></head><body>
<div class="bar"><b>%s</b><span class="sp"></span><button onclick="closeSelf()">关闭</button></div>
<div class="doc"><pre>%s</pre></div>
<script>function closeSelf(){window.close();setTimeout(function(){document.querySelector('.bar b').textContent='可以直接关闭这个标签页';},150);}</script>
</body></html>"""


def _derive_team(payload: dict) -> tuple[dict, dict, str]:
    """把页面填的条件与研究群档案合起来推算五维。

    研究群只认本地权威目录：单位、院系、负责人、方向、平台都从目录带入；
    不按姓名猜人，不按论文数推职称，不替用户认定作者身份。
    """
    profile = team.quick_derive(payload.get("profile") or {})
    evidence: dict = {}
    note = ""
    try:
        identity_row = profile.get("identity") or {}
        group = groups.resolve(identity_row)
        if group:
            patch = groups.identity_patch(group)
            for key, value in patch.items():
                if key in ("unit", "department", "unit_ror", "unit_official") or not identity_row.get(key):
                    identity_row[key] = value
            evidence = groups.evidence(group)
            note = (f"已带入研究群档案：{group['name']}；"
                    "职级不在目录里猜，五维按平台、队伍、项目与公开成果核对")
            profile = team.quick_derive(profile, evidence)
        else:
            note = "未选中研究群；输入简称如“草微中心”，或按单位、院系、研究群手填"
    except Exception as exc:  # noqa: BLE001 - 目录读取失败退回规则推算
        note = f"研究群目录读取失败，已按填写推算：{str(exc)[:120]}"
        profile = team.quick_derive(payload.get("profile") or {})
    return profile, evidence, note


PAGE = """<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>题眼 LitRadar</title>
<style>
:root{--ink:#14181d;--sub:#5b6672;--line:#dfe4ea;--bg:#f6f7f9;--accent:#1f6f5c;--warn:#a4552a}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.6 -apple-system,"Segoe UI","Microsoft YaHei",sans-serif}
.wrap{max-width:1080px;margin:0 auto;padding:28px 20px 60px}
header{display:flex;align-items:baseline;gap:12px;border-bottom:2px solid var(--ink);padding-bottom:12px;margin-bottom:22px}
h1{font-size:26px;margin:0;letter-spacing:1px}
.tag{color:var(--sub);font-size:13px}
.grid{display:grid;grid-template-columns:repeat(3,1fr);gap:14px}
.field{display:flex;flex-direction:column;gap:6px}
.field select{width:100%;max-width:100%;min-width:0}
.field.full{grid-column:1/-1}
.field.span2{grid-column:span 2}
.range{display:flex;align-items:center;gap:10px}
.range input[type=date]{flex:1 1 0;min-width:0}
.range .dash{color:var(--sub);flex:none}
@media (max-width:760px){.grid{grid-template-columns:repeat(2,1fr)}.field.span2,.field.full{grid-column:1/-1}}
@media (max-width:520px){.grid{grid-template-columns:1fr}}
label{font-size:13px;color:var(--sub)}
input,select,textarea{font:inherit;padding:9px 11px;border:1px solid var(--line);background:#fff;border-radius:6px;color:var(--ink)}
textarea{min-height:76px;resize:vertical}
button{font:inherit;padding:11px 26px;border:0;border-radius:6px;background:var(--ink);color:#fff;cursor:pointer}
button:disabled{opacity:.45;cursor:not-allowed}
.actions{display:flex;gap:12px;align-items:center;margin-top:20px}
.hint{color:var(--sub);font-size:13px}
.panel{margin-top:26px;background:#fff;border:1px solid var(--line);border-radius:8px;padding:20px}
.bar{height:6px;background:#e8ebef;border-radius:4px;overflow:hidden}
.bar>i{display:block;height:100%;width:0;background:var(--accent);transition:width .3s}
.log{margin-top:10px;max-height:200px;overflow:auto;background:#f7f8fa;border:1px solid var(--line);border-radius:6px;padding:9px 11px;font:12px/1.65 "Cascadia Mono",Consolas,monospace;color:#3d4650;white-space:pre-wrap;word-break:break-all}
.log:empty{display:none}
.log .hit{color:var(--warn)}
.live{margin-top:8px;font-size:12px;color:var(--sub)}
.step{display:flex;justify-content:space-between;margin-top:10px;font-size:13px;color:var(--sub)}
.tabs{display:flex;flex-wrap:wrap;gap:8px;margin:18px 0 14px}
.tabs button{padding:7px 14px;background:#eef1f4;color:var(--ink);font-size:13px}
.tabs button.on{background:var(--ink);color:#fff}
.md{font-size:14px}
.md h2{font-size:19px;margin:22px 0 10px}
.md h3{font-size:15px;margin:16px 0 6px}
.md ul{margin:6px 0 6px 18px;padding:0}
.md li{margin:3px 0}
.md table{border-collapse:collapse;width:100%;font-size:13px;margin:10px 0}
.md th,.md td{border:1px solid var(--line);padding:6px 8px;text-align:left;vertical-align:top}
.md th{background:#f0f2f5}
.err{color:var(--warn);white-space:pre-wrap}
.sect{font-size:15px;margin:0 0 8px;padding-left:9px;border-left:3px solid var(--accent)}
.src{display:flex;align-items:center;gap:10px;padding:9px 0;border-bottom:1px dashed var(--line);flex-wrap:wrap}
.src input[type=checkbox]{width:16px;height:16px}
.src .name{min-width:150px;font-weight:600}
.badge{font-size:12px;padding:1px 8px;border-radius:10px;border:1px solid var(--line);color:var(--sub)}
.badge.ok{color:var(--accent);border-color:var(--accent)}
.badge.bad{color:var(--warn);border-color:var(--warn)}
.mini{padding:5px 12px;font-size:12px;background:#eef1f4;color:var(--ink)}
#teamderive{flex:0 0 auto;white-space:nowrap;padding:8px 16px;font-size:13px;background:var(--accent);color:#fff}
.ghost{background:#fff;color:var(--sub);border:1px solid var(--line)}
.cred{margin-top:12px;padding-top:12px;border-top:1px solid var(--line)}
.credhead{display:flex;justify-content:space-between;align-items:center;margin-bottom:8px}
.dim{border:1px solid var(--line);border-radius:6px;padding:10px 12px;margin-bottom:9px;background:#fbfbfc}
.dim .top{display:flex;justify-content:space-between;gap:10px;flex-wrap:wrap}
.dim .top b{font-size:13px}
.dim .top span{font-size:12px;color:var(--sub)}
.dim select{width:100%;margin-top:6px}
.dim .crit{margin-top:5px;font-size:12px;color:var(--sub)}
.lookup{border:1px solid var(--line);background:#fbfbfc;border-radius:8px;padding:12px;margin:12px 0}
.lookup .grid{grid-template-columns:repeat(2,1fr)}
.profilebox{margin:0 0 6px}
.profilebox .match{margin:0}
.suggest{position:relative;margin-top:5px}
.suggest .item{border:1px solid var(--line);border-radius:6px;padding:8px 10px;margin:5px 0;background:#fff;cursor:pointer}
.suggest .item:hover{border-color:var(--accent);background:#f7fbf9}
.suggest .item b{font-size:13px}
.suggest .item .meta{font-size:12px;color:var(--sub);margin-top:3px}
.suggest .item .pick{float:right;font-size:12px;color:var(--accent)}
.linetabs{display:flex;gap:6px;flex-wrap:wrap}
.linetabs button{padding:4px 10px;font-size:12px;border:1px solid var(--line);background:#fff;color:var(--sub);border-radius:12px;cursor:pointer}
.linetabs button.on{border-color:var(--accent);background:#eaf5ef;color:var(--accent);font-weight:600}
.linetabs .hint{font-size:11px;color:var(--sub);align-self:center}
.localimport{display:none;align-items:center;gap:8px;flex-wrap:wrap;margin-top:2px}
.localimport.on{display:flex}
.localimport button{padding:4px 10px;font-size:12px;background:#eef1f4;color:var(--ink);border:1px solid var(--line);border-radius:6px;cursor:pointer}
.localimport .stat{font-size:11px;color:var(--sub)}
.localimport .cover{flex-basis:100%;font-size:11px;line-height:1.55;color:var(--sub);padding:4px 0 0}
.match{border:1px solid var(--line);border-radius:6px;padding:9px 11px;margin:8px 0;background:#fff}
.match .row{display:flex;align-items:flex-start;gap:9px}
.match input[type=radio]{margin-top:5px}
.match b{font-size:14px}
.match .orglogo{float:right;width:34px;height:34px;object-fit:contain;border-radius:4px;background:#f2f4f6;margin-left:8px}
.match .meta{font-size:12px;color:var(--sub);margin-top:4px}
.match .acts{display:flex;flex-wrap:wrap;gap:7px;margin-top:7px}
.match .acts button{padding:4px 10px;font-size:12px;background:#eef1f4;color:var(--ink)}
.chip{display:inline-block;border:1px solid var(--line);background:#fff;border-radius:12px;padding:2px 9px;margin:3px 4px 0 0;font-size:12px;cursor:pointer}
.chip:hover{border-color:var(--accent);color:var(--accent)}
.work{padding:7px 0;border-bottom:1px dashed var(--line);font-size:13px}
.work:last-child{border-bottom:0}
.work .tagline{font-size:12px;color:var(--sub)}
.good{color:var(--accent)} .bad{color:var(--warn)}
.foot{margin-top:34px;color:var(--sub);font-size:12px}
</style>
</head>
<body>
<div class="wrap">
<header><h1>题眼 LitRadar</h1><span class="tag">一个方向进去，一套能开题的证据包出来</span></header>

<div class="panel">
<div class="grid">
  <div class="field full">
    <label>研究方向（必填，按“研究对象 + 科学问题 + 目标/方法”写一句话）</label>
    <textarea id="direction" placeholder="例：高温合金涡轮盘的组织演化与疲劳寿命预测
例：城市热岛的形成机制与调控路径
例：平台经济中算法定价的福利效应与监管设计"></textarea>
  </div>
  <div class="field span2"><label>OECD 学科大类（Frascati 2007，必选）</label><select id="oecd_major"><option value="">请选择</option></select></div>
  <div class="field"><label>OECD 子类（必选，决定检索口径与卡片语义）</label><select id="oecd_sub"><option value="">先选大类</option></select></div>
  <div class="field span2"><label>年份范围（起 — 止）</label>
    <div class="range">
      <input id="year_from" type="date" value="2015-01-01" min="1900-01-01" max="2100-12-31">
      <span class="dash">—</span>
      <input id="year_to" type="date" value="2026-12-31" min="1900-01-01" max="2100-12-31">
    </div></div>
  <div class="field"><label>检索上限（篇）</label><input id="search" type="number" value="40" min="5" max="200"></div>
  <div class="field"><label>精读上限（篇）</label><input id="fetch" type="number" value="8" min="1" max="30"></div>
  <div class="field"><label>卡片上限（篇）</label><input id="cards" type="number" value="8" min="1" max="30"></div>
  <div class="field span2"><label>申请人（写在开题报告封面）</label><input id="owner" placeholder="姓名，可留空"></div>
  <div class="field"><label>报告结构</label><select id="proposal_mode">
    <option value="cn" selected>国内开题报告（九节）</option>
    <option value="intl">国际 Research Proposal</option>
  </select></div>
  <div class="field"><label>模型（读取自 DSH）</label><select id="model"><option value="">正在读取 DSH 模型…</option></select></div>
</div>
<div class="field"><label>开题报告 Word 排版</label><select id="docx_style">
    <option value="c" selected>开题报告式（小四宋体，中文层级）</option>
    <option value="b">学位论文式（封面 + 页眉页码，左侧装订）</option>
    <option value="a">GB/T 7713.2 学术论文式（五号宋体，三线表）</option>
    <option value="d">国际 Proposal 式（Times New Roman）</option>
    <option value="none">不出 Word，只要 Markdown</option>
  </select></div>
</div>
<div class="actions"><button id="run">开始分析</button><span class="hint">全程自动跑：检索 → 抓全文 → 抽卡片 → 聚合 → 出简报与正式 Word</span></div>
</div>

<div class="panel">
<h2 class="sect">检索源与账号</h2>
<p class="hint">按权威程度排序：一级索引（WOS、Scopus）→ 中文核心平台（CNKI、CSCD、CSSCI）→ 中文全文库（万方、维普）→ 专业文摘（PubMed、Europe PMC）→ 开放元数据（Crossref、OpenAlex、Semantic Scholar）→ 预印本（arXiv）。WOS/Scopus 填 API Key；CNKI 等走校园网/VPN，不保存账号密码。</p>
<div id="sources"></div>
<div id="credform" class="cred" style="display:none">
  <div class="credhead"><b id="credtitle"></b><button class="mini" id="credclose">收起</button></div>
  <div id="credfields" class="grid"></div>
  <div class="actions"><button id="credsave">保存到本机</button><button class="ghost" id="credtest">测试连接</button><button class="ghost" id="credclear">清除</button><span class="hint" id="credmsg"></span></div>
</div>
</div>

<div class="panel">
<h2 class="sect">研究群条件（组织单元 + 基金评审五维）</h2>
<p class="hint">按“单位 → 院系 → 研究群”选：单位走 ROR，院系与研究群按学院官网机构设置页维护。输入“草微中心”等简称可直接选正式研究群；职级不自动推断，负责人以官网为准。</p>
<div class="grid" id="teamquick"></div>
<div class="actions" style="margin:14px 0 8px">
  <button class="mini" id="teamderive">生成研究群画像</button>
  <span class="hint" id="teamhint">五维随研究群、平台与条件填写更新；本次填写只在页面内，刷新后恢复默认</span>
</div>
<div class="hint" id="lookmsg" style="margin:4px 0 8px"></div>
<div id="lookbox" class="profilebox"></div>
<h3 class="sect" style="margin-top:16px">五维画像</h3>
<div id="teamdims" style="margin-top:14px"></div>
<h3 class="sect" style="margin-top:16px">研究条件</h3>
<p class="hint">研究类型、数据来源、平台使用、经费与周期、伦理合规、报告规范和数据管理逐项核对；判据写进开题报告。这些条件只用于本次运行，不落盘。</p>
<div class="grid" id="teamcond"></div>
<div class="actions"><span class="hint" id="teamscore"></span></div>
</div>

<div class="panel" id="progress" style="display:none">
  <div class="bar"><i id="fill"></i></div>
  <div class="step"><span id="step">准备中</span><span id="pct">0%</span></div>
  <div class="hint" id="detail" style="margin-top:8px"></div>
  <div class="live" id="live"></div>
  <div class="log" id="log"></div>
  <div class="err" id="error"></div>
</div>

<div class="panel" id="result" style="display:none">
  <div class="step"><span id="meta"></span>
    <span><a id="dlreport" href="#" onclick="return popupLink(this)" style="color:var(--accent)">证据简报</a>
    <a id="dlproposal" href="#" onclick="return popupLink(this)" style="color:var(--accent);margin-left:12px">开题报告</a>
    <a id="dlmeta" href="#" onclick="return popupLink(this)" style="color:var(--accent);margin-left:12px">交接元数据</a>
    <a id="dldocx" href="#" target="_blank" rel="noopener" style="color:var(--accent);margin-left:12px">开题报告 Word</a></span></div>
  <div class="tabs" id="tabs"></div>
  <div class="md" id="md"></div>
</div>

<div class="foot">结论均要求原文引句定位；标“待核”表示未找到可核对证据。只抓开放获取文献，不绕过付费墙。</div>
</div>

<script>
let taskId=null,timer=null;
/* 结果链接一律走独立窗口：不在 iframe 内跳转，关掉窗口后原页面原样保留。 */
function popupLink(a){
  const href=a.getAttribute("href")||"";
  if(!href||href==="#")return false;
  const w=window.open(href,"litradar_view","width=1040,height=880,menubar=no,toolbar=no,noopener");
  if(w)w.focus();
  return false;
}
const $=id=>document.getElementById(id);
let CRED=null, DIMS=[], SCHEMA=null, TEAM=null, VERIFIED={}, STALE=[];
let teamTimer=null, teamSeq=0, suggestTimer=null, suggestSeq=0;
let GROUP_LINE=(localStorage.getItem("litradarGroupLine")==="local"?"local":"global");
let LOCAL_STATS=null;
function loadSettings(){
  fetch("/api/settings").then(r=>r.json()).then(d=>{
    buildOecd(d.oecd||[]);
    STALE=(d.expired_sources||[]).map(x=>x.source);
    renderSources(d.sources||[]);
    SCHEMA=d.team.schema||{identity:[],dimensions:[],conditions:[]};
    DIMS=SCHEMA.dimensions||[];
    TEAM=d.team.profile||{identity:{},dims:{},conditions:{}};
    VERIFIED=syncVerified(TEAM.identity||{});
    renderTeam();
    if(STALE.length){
      const src=(d.sources||[]).find(x=>x.source===STALE[0]);
      if(src){
        openCred(src);
        $("credmsg").textContent="登录信息已过期，旧凭据已自动清除；请重新填写并保存。";
      }
    }
  }).catch(e=>{$("sources").textContent="读取配置失败："+e;});
}
function buildOecd(rows){
  const major=$("oecd_major");major.innerHTML='<option value="">请选择</option>';
  rows.forEach(m=>{const o=document.createElement("option");o.value=m.code;o.textContent=m.label;major.appendChild(o);});
  major.onchange=()=>{
    const sub=$("oecd_sub");sub.innerHTML='<option value="">请选择子类</option>';
    const row=rows.find(m=>m.code===major.value);
    (row?row.children:[]).forEach(c=>{const o=document.createElement("option");o.value=c.code;o.textContent=c.label;sub.appendChild(o);});
  };
}
function renderSources(list){
  const box=$("sources");box.innerHTML="";
  list.forEach(s=>{
    const row=document.createElement("div");row.className="src";
    if(s.direct){
      const cb=document.createElement("input");cb.type="checkbox";cb.id="src_"+s.source;
      cb.checked=["openalex","crossref","pubmed","europepmc"].includes(s.source);
      row.append(cb);
    }else{
      const lock=document.createElement("span");lock.className="badge";lock.textContent="机构订阅";
      row.append(lock);
    }
    const name=document.createElement("span");name.className="name";name.textContent=s.label;
    const tier=document.createElement("span");tier.className="badge";tier.textContent=s.tier||"";
    const badge=document.createElement("span");badge.className="badge";
    if(s.access==="subscription"){badge.textContent="校园网/VPN";badge.classList.add("ok");}
    else if(s.access==="open"){badge.textContent="免登录";badge.classList.add("ok");}
    else if(STALE.includes(s.source)){badge.textContent="待重新登录";}
    else if(s.expired){badge.textContent="已过期，需重新配置";badge.classList.add("bad");}
    else if(s.configured){badge.textContent="已连接";badge.classList.add("ok");}
    else {badge.textContent="未配置";badge.classList.add("bad");}
    const help=document.createElement("span");help.className="hint";
    help.textContent=(s.scope?("覆盖："+s.scope+"；"):"")+(s.help||"");
    const btn=document.createElement("button");btn.className="mini";
    btn.textContent=s.direct?(s.access==="open"?"说明":"配置"):"机构入口";
    btn.onclick=()=>{
      if(!s.direct&&s.url){window.open(s.url,"_blank","noopener");return;}
      openCred(s);
    };
    const note=document.createElement("div");note.className="hint";note.style.width="100%";
    note.textContent=s.note||"";
    row.append(name,tier,badge,help,btn,note);box.appendChild(row);
  });
}
function openCred(s){
  CRED=s;const form=$("credform");form.style.display="block";
  $("credtitle").textContent=s.label+" · 凭据";
  $("credmsg").textContent="";
  const fields=$("credfields");fields.innerHTML="";
  (s.fields||[]).forEach(f=>{
    const wrap=document.createElement("div");wrap.className="field";
    const lab=document.createElement("label");lab.textContent=f.label;
    const input=document.createElement("input");input.id="cred_"+f.key;
    input.type=(f.key==="api_key")?"password":"text";
    input.autocomplete="off";
    input.placeholder=(f.key==="expires")?"YYYY-MM-DD":"";
    wrap.append(lab,input);fields.appendChild(wrap);
  });
  form.scrollIntoView({behavior:"smooth",block:"center"});
}
$("credclose").onclick=()=>{$("credform").style.display="none";};
$("credsave").onclick=()=>{
  if(!CRED)return;
  const values={};(CRED.fields||[]).forEach(f=>{const el=$("cred_"+f.key);if(el)values[f.key]=el.value;});
  fetch("/api/credentials",{method:"POST",headers:{"Content-Type":"application/json"},
    body:JSON.stringify({source:CRED.source,values})}).then(r=>r.json()).then(d=>{
      if(d.error){$("credmsg").textContent=d.error;return;}
      (CRED.fields||[]).forEach(f=>{const el=$("cred_"+f.key);if(el)el.value="";});
      $("credmsg").textContent="已保存到本机（长期有效；过期会自动清除，不回显明文）";
      loadSettings();
    }).catch(e=>{$("credmsg").textContent=String(e);});
};
$("credclear").onclick=()=>{
  if(!CRED)return;
  fetch("/api/credentials/clear",{method:"POST",headers:{"Content-Type":"application/json"},
    body:JSON.stringify({source:CRED.source})}).then(()=>{
      (CRED.fields||[]).forEach(f=>{const el=$("cred_"+f.key);if(el)el.value="";});
      $("credmsg").textContent="已清除";
      loadSettings();
    });
};
$("credtest").onclick=()=>{
  if(!CRED)return;
  $("credmsg").textContent="正在用当前保存的 Key 请求一次…";
  fetch("/api/credentials/test",{method:"POST",headers:{"Content-Type":"application/json"},
    body:JSON.stringify({source:CRED.source})}).then(r=>r.json()).then(d=>{
      $("credmsg").textContent=d.ok?("连接正常，返回 "+d.count+" 条"):("连接未通过："+(d.error||"未知原因"));
    }).catch(e=>{$("credmsg").textContent=String(e);});
};
function esc(s){
  return String(s==null?"":s).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;");
}
function syncVerified(id){
  const keys=["unit_ror","unit_official","group_id","group_name","group_short","group_type",
    "group_leader","group_directions","group_platform","group_source","group_verified","group_line"];
  const out={};keys.forEach(k=>{if(id&&id[k])out[k]=id[k];});return out;
}
function deptFromUnit(original, official, zh){
  const candidates=[official,zh].filter(Boolean).sort((a,b)=>b.length-a.length);
  const text=String(original||"").trim();
  for(const c of candidates){
    const at=text.indexOf(c);
    if(at>=0){
      const rest=text.slice(at+c.length).replace(/^[\\s,，;；/、\\-]+/,"").trim();
      if(rest)return rest;
    }
  }
  return "";
}
function hideSuggest(key){
  const el=$("sug_"+key);if(el)el.innerHTML="";
}
function scheduleSuggest(key){
  clearTimeout(suggestTimer);
  const box=$("sug_"+key);
  if(box)box.innerHTML='<div class="meta">'+(key==="group"?lineBusyText():"正在检索…")+'</div>';
  suggestTimer=setTimeout(()=>loadSuggestions(key),380);
}
function lineBusyText(){
  return GROUP_LINE==="local"?"正在国内本地库检索…":"正在全球公开库检索 ROR / OpenAlex / Wikidata…";
}
function lineHint(){
  return GROUP_LINE==="local"
    ?'<div class="meta">国内本地库：学校层覆盖教育部全国高校名单 3196 所；院内单元已导入兰州大学校级科研机构与各学院院所（含马克思主义学院、草科院、管理学院等）。其他高校院内单元暂未全量导入，可在下方用 CSV/JSON 补充。</div>'
    :'<div class="meta">全球公开库：输入研究所、实验室、中心或大学名称，检索 ROR / OpenAlex / Wikidata。大学内部院系若不收录，请切到“国内本地库”或手填。</div>';
}
function setGroupLine(line,silent){
  GROUP_LINE=line==="local"?"local":"global";
  try{localStorage.setItem("litradarGroupLine",GROUP_LINE);}catch(e){}
  document.querySelectorAll(".linetabs button[data-line]").forEach(btn=>{
    btn.classList.toggle("on",btn.dataset.line===GROUP_LINE);
  });
  const input=$("id_research_group");
  if(input)input.placeholder=GROUP_LINE==="local"?"例：草微中心、数智供应链管理研究所、马克思主义学院":"例：Max Planck Institute for Biogeochemistry、Chinese Academy of Sciences";
  const imp=$("localimport");if(imp)imp.classList.toggle("on",GROUP_LINE==="local");
  if(GROUP_LINE==="local")loadLocalStats();
  hideSuggest("group");
  if(input&&input.value.trim()&&!silent)loadSuggestions("group");
  else if(input&&!input.value.trim()){const box=$("sug_group");if(box)box.innerHTML=lineHint();}
}
function loadLocalStats(){
  const apply=(d)=>{
    LOCAL_STATS=d;const el=$("localstats");
    if(el)el.textContent="本地库 "+d.total+" 条 · 学校层 "+(d.school_units||0)+" · 兰大院内 "+(d.lzu_units||0)+" 条";
    const cov=$("localcover");
    if(cov)cov.textContent=d.coverage_note||"";
  };
  if(LOCAL_STATS){apply(LOCAL_STATS);return;}
  fetch("/api/groups/local/stats").then(r=>r.json()).then(apply).catch(()=>{});
}
function downloadLocalTemplate(){
  const csv="编号,名称,简称,别名,英文名,类型,单位,院系,省份,上级单元,负责人,副主任,首席科学家,成员,研究方向,平台名称,平台层级,来源,核验日期,备注\\n"
    +",示例研究所,示例所,示例研究所；示例中心,Example Institute,研究所,示例大学,示例学院,甘肃,示例大学,,,,,方向示例一；方向示例二,示例重点实验室,省部级重点实验室/平台,https://example.edu.cn/institute,2026-11-22,整行仅为示例，导入前请删除\\n";
  const blob=new Blob(["\ufeff"+csv],{type:"text/csv;charset=utf-8"});
  const a=document.createElement("a");a.href=URL.createObjectURL(blob);
  a.download="litradar-local-units-template.csv";a.click();URL.revokeObjectURL(a.href);
}
function importLocalFile(file){
  if(!file)return;
  const reader=new FileReader();
  reader.onload=()=>{
    fetch("/api/groups/import",{method:"POST",headers:{"Content-Type":"application/json"},
      body:JSON.stringify({text:String(reader.result||""),source_label:"用户导入 · "+file.name})})
      .then(r=>r.json()).then(d=>{
        const msg=$("localmsg");
        if(d.error){if(msg)msg.innerHTML='<span class="bad">'+esc(d.error)+'</span>';return;}
        LOCAL_STATS=d.stats||null;
        if(msg)msg.innerHTML='<span class="good">导入完成：新增 '+d.added+' 条，更新 '+d.updated+' 条，本地库共 '+d.total+' 条。</span>';
        const el=$("localstats");
        if(el&&LOCAL_STATS)el.textContent="本地库 "+LOCAL_STATS.total+" 条 · 学校层 "+(LOCAL_STATS.school_units||0)+" · 兰大院内 "+(LOCAL_STATS.lzu_units||0)+" 条";
        const cov=$("localcover");
        if(cov&&LOCAL_STATS)cov.textContent=LOCAL_STATS.coverage_note||"";
        loadSuggestions("group");
      }).catch(e=>{const msg=$("localmsg");if(msg)msg.textContent="导入失败："+e;});
  };
  reader.readAsText(file,"utf-8");
}
function groupFallback(q){
  const item=document.createElement("div");item.className="item";
  const lineLabel=GROUP_LINE==="local"?"国内本地库未收录":"全球公开库未收录";
  item.innerHTML='<b>使用当前输入：'+esc(q)+'</b><span class="pick">自定义 · 采用</span>'+
    '<div class="meta">'+lineLabel+'也能用；单位、院系请自己补，官网请回填核对。</div>';
  item.onclick=()=>useCurrentGroup();
  return item;
}
function loadSuggestions(key){
  const box=$("sug_"+(key==="group"?"group":key));
  if(!box)return;
  const unit=($("id_unit")&&$("id_unit").value||"").trim();
  const groupQ=($("id_research_group")&&$("id_research_group").value||"").trim();
  const q=key==="unit"?unit:groupQ;
  if(key==="unit"&&q.length<2){box.innerHTML="";return;}
  const seq=++suggestSeq;
  if(key==="group"){
    const line=GROUP_LINE;
    if(q.length<2){box.innerHTML=lineHint();if(line==="local")loadLocalStats();return;}
    box.innerHTML='<div class="meta">'+lineBusyText()+'</div>';
    fetch("/api/groups?line="+encodeURIComponent(line)+"&q="+encodeURIComponent(q)).then(r=>r.json()).then(d=>{
      if(seq!==suggestSeq||line!==GROUP_LINE)return;
      if(d.error){box.innerHTML='<div class="bad">'+esc(d.error)+'</div>';return;}
      const rows=(d.groups||[]).map(g=>{
        const meta=(g.line==="local")
          ? [g.type_label,g.unit&&g.unit!==g.name?g.unit:"",g.department,g.source_label,
             g.leader?("负责人 "+g.leader):"",
             g.school_code?("标识码 "+g.school_code):"",
             g.province||g.region?("所在地 "+(g.province||g.region)):"",
             g.verified?("核验 "+g.verified):""]
          : [g.source_label,g.type_label,g.country_name||g.country,
             g.leader?("负责人 "+g.leader):"档案未列负责人",
             (g.directions||[]).slice(0,2).join("；"),g.verified?("核验 "+g.verified):""];
        return {
          html:'<b>'+esc(g.name)+'</b><span class="pick">'+esc(g.short||g.type_label||"")+' · 采用</span>'+
            '<div class="meta">'+esc(meta.filter(Boolean).join(" · "))+'</div>',
          click:()=>selectGroup(g)
        };
      });
      box.innerHTML="";
      if(!rows.length){
        box.innerHTML='<div class="meta">'+(line==="local"?"国内本地库没有匹配。换全称/简称，或用当前输入兜底；也可导入本院研究所名单。":"全球公开库没有匹配。换英文全称，或切到国内本地库；也可用当前输入兜底。")+'</div>';
        box.appendChild(groupFallback(q));
        return;
      }
      rows.forEach(r=>{
        const item=document.createElement("div");item.className="item";item.innerHTML=r.html;
        item.onclick=r.click;box.appendChild(item);
      });
      box.appendChild(groupFallback(q));
    }).catch(e=>{if(seq===suggestSeq&&line===GROUP_LINE)box.innerHTML='<div class="bad">研究单元目录读取失败：'+esc(e)+'</div>';});
    return;
  }
  fetch("/api/identity",{method:"POST",headers:{"Content-Type":"application/json"},
    body:JSON.stringify({action:"search",unit:unit,name:"",orcid:"",doi:"",ror:VERIFIED.unit_ror||""})}).then(r=>r.json()).then(d=>{
    if(seq!==suggestSeq)return;
    if(d.error){box.innerHTML='<div class="bad">'+esc(d.error)+'</div>';return;}
    const rows=(d.institutions||[]).slice(0,5).map(inst=>({
      html:'<b>'+esc(inst.name||inst.name_zh)+'</b><span class="pick">采用</span>'+
        '<div class="meta">'+esc([inst.name_zh,inst.country_name,inst.type,
        inst.ror?("ROR "+inst.ror):""].filter(Boolean).join(" · "))+'</div>',
      click:()=>selectInstitution(inst)
    }));
    box.innerHTML="";
    if(!rows.length){box.innerHTML='<div class="meta">ROR 没匹配到单位，补官方英文名或直接手填。</div>';return;}
    rows.forEach(r=>{
      const item=document.createElement("div");item.className="item";item.innerHTML=r.html;
      item.onclick=r.click;box.appendChild(item);
    });
  }).catch(e=>{if(seq===suggestSeq)box.innerHTML='<div class="bad">检索失败：'+esc(e)+'</div>';});
}
function clearGroupVerified(){
  ["group_id","group_name","group_short","group_type","group_leader","group_directions",
   "group_platform","group_source","group_verified","group_line"].forEach(k=>{VERIFIED[k]="";});
}
function selectInstitution(inst){
  const original=$("id_unit").value.trim();
  const dept=deptFromUnit(original,inst.name,inst.name_zh);
  const newRor=inst.id||"";
  let msg="已采用单位："+(inst.name||inst.name_zh);
  if(VERIFIED.unit_ror&&VERIFIED.unit_ror!==newRor){
    clearGroupVerified();
    msg="单位已更新；请重新选择研究群。";
  }
  $("id_unit").value=inst.name||inst.name_zh||original;
  if(dept&&$("id_department"))$("id_department").value=dept;
  VERIFIED.unit_ror=newRor;
  VERIFIED.unit_official=inst.name||inst.name_zh||"";
  $("lookmsg").textContent=msg;
  $("lookmsg").classList.add("good");
  hideSuggest("unit");
  $("lookbox").innerHTML='<div class="match"><b>研究单元画像 · 单位</b><div class="meta">'+
    esc(inst.name||inst.name_zh)+' · ROR '+esc(inst.ror||"")+
    (dept?(' · 院系 '+esc(dept)):'')+'</div><div class="meta">下一步：输入研究所/实验室/中心名，全球检索 ROR、OpenAlex、Wikidata；院系内部单元可手填。</div></div>';
}
function useCurrentGroup(){
  const q=($("id_research_group")&&$("id_research_group").value||"").trim();
  if(!q)return;
  const unit=($("id_unit")&&$("id_unit").value||"").trim();
  const dept=($("id_department")&&$("id_department").value||"").trim();
  clearGroupVerified();
  VERIFIED.group_name=q;
  VERIFIED.group_short="";
  VERIFIED.group_type="自定义科研单元（公开库未收录）";
  VERIFIED.group_line=GROUP_LINE;
  hideSuggest("group");
  $("lookmsg").textContent="已采用自定义研究单元："+q+"（"+(GROUP_LINE==="local"?"国内本地库自定义":"全球库自定义")+"）；请补单位、院系与官网核对。";
  $("lookmsg").classList.add("good");
  $("lookbox").innerHTML='<div class="match"><b>研究单元档案 · '+esc(q)+'</b>'+
    '<div class="meta">自定义 · 公开库未收录 · '+esc(unit||"单位待填")+(dept?(" · "+esc(dept)):"")+'</div>'+
    '<div class="meta">下一步：在单位、院系里补上级机构；负责人与方向按课题组官网核对。</div></div>';
  scheduleTeam();
}
function selectGroup(g){
  const unit=g.unit||g.institution||"";
  const prevUnit=($("id_unit")&&$("id_unit").value||"").trim();
  if(g.type==="university"){
    if($("id_unit"))$("id_unit").value=g.name||"";
    if($("id_department"))$("id_department").value="";
    if($("id_research_group"))$("id_research_group").value="";
    if($("id_group_leader"))$("id_group_leader").value="";
    clearGroupVerified();
    VERIFIED.unit_ror=g.unit_ror||"";
    VERIFIED.unit_official=g.name||"";
    $("lookmsg").textContent="已采用单位："+(g.name||"")+"（学校层档案）；请继续在“国内本地库”里搜院内研究所/中心，或手填研究单元。";
    $("lookmsg").classList.add("good");
    hideSuggest("group");
    $("lookbox").innerHTML='<div class="match"><b>单位档案 · '+esc(g.name||"")+'</b>'+
      '<div class="meta">'+esc([g.type_label,g.province||g.region,g.authority,g.school_code?("标识码 "+g.school_code):""].filter(Boolean).join(" · "))+'</div>'+
      '<div class="meta">这是学校层记录，不含校内研究所；下一步搜“草微中心”“数智供应链管理研究所”这类单元名。</div></div>';
    scheduleTeam();
    return;
  }
  if(unit&&unit!==prevUnit){
    $("id_unit").value=unit;
    $("id_department").value=g.department||"";
  }else if(g.department){
    $("id_department").value=g.department;
  }
  $("id_research_group").value=g.name||"";
  if($("id_group_leader"))$("id_group_leader").value=g.leader||"";
  if(g.platform_level&&$("id_org"))$("id_org").value=g.platform_level;
  VERIFIED.group_id=g.id||"";
  VERIFIED.group_name=g.name||"";
  VERIFIED.group_short=g.short||"";
  VERIFIED.group_type=g.type_label||"";
  VERIFIED.group_leader=g.leader||"";
  VERIFIED.group_directions=(g.directions||[]).join("；");
  VERIFIED.group_platform=g.platform||"";
  VERIFIED.group_source=g.source||"";
  VERIFIED.group_verified=g.verified||"";
  VERIFIED.group_line=g.line||GROUP_LINE;
  VERIFIED.unit_ror=g.unit_ror||"";
  VERIFIED.unit_official=unit;
  const src=g.source_label||"公开记录";
  $("lookmsg").textContent="已采用研究单元："+g.name+"（"+src+"）；"+
    (g.line==="local"?"来自国内本地库，请按来源页核对负责人/方向。":"来自全球公开库，负责人/方向需回官网核对。");
  $("lookmsg").classList.add("good");
  hideSuggest("group");
  renderGroup(g);
  scheduleTeam();
}
function renderGroup(g){
  const dirs=(g.directions||[]);
  const members=(g.members||[]);
  const src=g.source_label||"公开记录";
  const img=g.image?('<img class="orglogo" src="'+esc(g.image)+'" alt="">'):"";
  let html='<div class="match">'+img+'<b>研究单元档案 · '+esc(g.name)+'</b>'+
    '<div class="meta">'+esc([g.short||g.type_label,src,g.unit,g.department,g.country_name||g.country].filter(Boolean).join(" · "))+'</div>'+
    '<div class="meta">负责人：'+esc(g.leader||"公开记录未提供")+'</div>'+
    '<div class="meta">研究方向：'+esc(dirs.length?dirs.join("；"):"公开记录未提供，需按官网核对")+'</div>'+
    '<div class="meta">平台：'+esc(g.platform||"公开记录未提供")+'</div>'+
    '<div class="meta">成员：'+esc(members.length?members.join("、"):"公开记录未提供")+'</div>'+
    '<div class="meta">来源：'+esc(g.source||"")+' · 核验 '+esc(g.verified||"公开记录未核验")+'</div>';
  if(g.note)html+='<div class="meta">'+esc(g.note)+'</div>';
  html+='</div>';
  $("lookbox").innerHTML=html;
}


function renderTeam(){
  const quick=$("teamquick");quick.innerHTML="";
  (SCHEMA.identity||[]).forEach(f=>{
    const wrap=document.createElement("div");wrap.className="field";
    const lab=document.createElement("label");lab.textContent=f.label;
    let input;
    if(f.type==="select"){
      input=document.createElement("select");
      (f.options||[]).forEach(v=>{const o=document.createElement("option");o.value=v;o.textContent=v;input.appendChild(o);});
      input.value=(TEAM.identity||{})[f.key]||f.options[0];
    }else{
      input=document.createElement("input");input.type="text";input.placeholder=f.placeholder||"";
      input.value=(TEAM.identity||{})[f.key]||"";
    }
    input.id="id_"+f.key;
    if(f.key==="unit"||f.key==="research_group"){
      const sKey=f.key==="research_group"?"group":f.key;
      input.autocomplete="off";
      input.oninput=()=>scheduleSuggest(sKey);
      if(f.key==="research_group"){
        input.placeholder=GROUP_LINE==="local"?"例：草微中心、数智供应链管理研究所、马克思主义学院":"例：Max Planck Institute for Biogeochemistry、Chinese Academy of Sciences";
        input.onfocus=()=>{if(!input.value.trim())loadSuggestions("group");};
        const tabs=document.createElement("div");tabs.className="linetabs";
        tabs.innerHTML='<button type="button" data-line="global">全球机构库</button>'+
          '<button type="button" data-line="local">国内本地库</button>'+
          '<span class="hint">两条线独立检索，选哪条都行</span>';
        tabs.querySelectorAll("button").forEach(btn=>{btn.onclick=()=>setGroupLine(btn.dataset.line);});
        const imp=document.createElement("div");imp.className="localimport";imp.id="localimport";
        imp.innerHTML='<button type="button" id="localtemplate">下载导入模板</button>'+
          '<button type="button" id="localpick">导入 CSV / JSON</button>'+
          '<input type="file" id="localfile" accept=".csv,.json,.txt" style="display:none">'+
          '<span class="stat" id="localstats">本地库读取中…</span>'+
          '<span class="stat" id="localmsg"></span>'+
          '<div class="cover" id="localcover"></div>';
        const sug=document.createElement("div");sug.className="suggest";sug.id="sug_"+sKey;
        wrap.append(lab,tabs,input,imp,sug);quick.appendChild(wrap);
        setTimeout(()=>{
          tabs.querySelectorAll("button").forEach(btn=>{btn.classList.toggle("on",btn.dataset.line===GROUP_LINE);});
          imp.classList.toggle("on",GROUP_LINE==="local");
          const tpl=$("localtemplate"),pick=$("localpick"),file=$("localfile");
          if(tpl)tpl.onclick=downloadLocalTemplate;
          if(pick&&file)pick.onclick=()=>file.click();
          if(file)file.onchange=()=>{importLocalFile(file.files&&file.files[0]);file.value="";};
          if(GROUP_LINE==="local")loadLocalStats();
        },0);
        return;
      }
      const sug=document.createElement("div");sug.className="suggest";sug.id="sug_"+sKey;
      wrap.append(lab,input,sug);quick.appendChild(wrap);
      return;
    }
    input.onchange=scheduleTeam;
    wrap.append(lab,input);quick.appendChild(wrap);
  });
  const dims=$("teamdims");dims.innerHTML="";
  DIMS.forEach(d=>{
    const item=(TEAM.dims||{})[d.key]||{level:3,source:"auto",note:""};
    const div=document.createElement("div");div.className="dim";
    const top=document.createElement("div");top.className="top";
    const name=document.createElement("b");name.textContent=d.label+"（权重 "+d.weight.toFixed(2)+"）";
    const src=document.createElement("span");src.id="src_"+d.key;
    src.textContent=(item.source==="auto"?"自动推算":"手工填写")+" · "+d.hint;
    top.append(name,src);
    const sel=document.createElement("select");sel.id="dim_"+d.key;
    d.options.forEach(o=>{
      const opt=document.createElement("option");opt.value=o.level;
      opt.textContent=o.level+" 级 · "+o.label;sel.appendChild(opt);
    });
    sel.value=item.level;
    sel.dataset.source=item.source||"auto";
    const crit=document.createElement("div");crit.className="crit";crit.id="crit_"+d.key;
    const show=()=>{
      const o=d.options.find(x=>+x.level===+sel.value)||d.options[2];
      crit.textContent="判据："+o.criteria;
      src.textContent=(sel.dataset.source==="auto"?"自动推算":"手工填写")+" · "+d.hint;
      scoreTeam();
    };
    sel.onchange=()=>{sel.dataset.source="manual";show();};
    show();
    const note=document.createElement("input");note.type="text";note.id="note_"+d.key;
    note.placeholder="补充说明（可空）";note.value=item.note||"";
    div.append(top,sel,crit,note);dims.appendChild(div);
  });
  const cond=$("teamcond");cond.innerHTML="";
  let lastGroup="";
  (SCHEMA.conditions||[]).forEach(c=>{
    if(c.group&&c.group!==lastGroup){
      lastGroup=c.group;
      const head=document.createElement("div");head.className="field full";
      head.innerHTML='<label style="font-weight:600;color:var(--ink)">'+c.group+'</label>';
      cond.appendChild(head);
    }
    const wrap=document.createElement("div");wrap.className="field";
    const lab=document.createElement("label");lab.textContent=c.label;
    const sel=document.createElement("select");sel.id="cond_"+c.key;
    c.options.forEach(v=>{const o=document.createElement("option");o.value=v;o.textContent=v;sel.appendChild(o);});
    sel.value=(TEAM.conditions||{})[c.key]||c.options[0];
    sel.onchange=()=>{scoreTeam();scheduleTeam();};
    wrap.append(lab,sel);cond.appendChild(wrap);
  });
  scoreTeam();
}
function teamIdentity(){
  const out={};(SCHEMA.identity||[]).forEach(f=>{out[f.key]=($("id_"+f.key)||{}).value||"";});
  if(VERIFIED.unit_official&&out.unit!==VERIFIED.unit_official){
    VERIFIED.unit_ror="";VERIFIED.unit_official="";
    clearGroupVerified();
  }
  if(VERIFIED.group_name&&out.research_group!==VERIFIED.group_name){
    clearGroupVerified();
  }
  Object.assign(out,VERIFIED);
  return out;
}
function teamConditions(){
  const out={};(SCHEMA.conditions||[]).forEach(c=>{out[c.key]=($("cond_"+c.key)||{}).value||c.options[0];});return out;
}
function teamProfile(){
  const dims={};DIMS.forEach(d=>{
    const sel=$("dim_"+d.key);
    dims[d.key]={level:+sel.value,source:sel.dataset.source||"manual",
      note:($("note_"+d.key)||{}).value||""};
  });
  return {mode:"quick",identity:teamIdentity(),dims,conditions:teamConditions()};
}
function scoreTeam(){
  let s=0;DIMS.forEach(d=>{const sel=$("dim_"+d.key);if(sel)s+=(+sel.value||3)*d.weight;});
  const band=s>=4.2?"强":(s>=3.0?"中":"弱");
  $("teamscore").textContent="当前五维综合 "+s.toFixed(2)+" / 5（"+band+"）";
}
function scheduleTeam(){
  clearTimeout(teamTimer);
  teamTimer=setTimeout(()=>deriveTeam(false),650);
}
function deriveTeam(manual){
  const seq=++teamSeq;
  if(manual)$("teamhint").textContent="正在按研究群目录核对单位、平台、队伍与五维判据…";
  fetch("/api/team/derive",{method:"POST",headers:{"Content-Type":"application/json"},
    body:JSON.stringify({profile:teamProfile()})}).then(r=>r.json()).then(d=>{
      if(seq!==teamSeq)return;
      if(d.error){if(manual)$("teamhint").textContent=d.error;return;}
      TEAM=d.profile;VERIFIED=syncVerified(TEAM.identity||{});renderTeam();
      $("teamhint").textContent=d.note||"已按填写重新推算（手动改过的档位保留）";
    }).catch(e=>{if(manual)$("teamhint").textContent=String(e);});
}
$("teamderive").onclick=()=>deriveTeam(true);
loadSettings();
function loadModels(){
  fetch("/api/models").then(r=>r.json()).then(data=>{
    const sel=$("model");sel.innerHTML="";
    (data.providers||[]).forEach(p=>{
      const group=document.createElement("optgroup");
      group.label=p.label+(p.key?"":"（未配 Key）");
      (p.models||[]).forEach(m=>{
        const opt=document.createElement("option");
        opt.value=m.id;opt.textContent=m.label;
        if(m.id===data.default)opt.selected=true;
        group.appendChild(opt);
      });
      if(group.children.length)sel.appendChild(group);
    });
    if(!sel.options.length)sel.innerHTML='<option value="deepseek-flash">deepseek-flash</option>';
  }).catch(()=>{$("model").innerHTML='<option value="deepseek-flash">deepseek-flash</option>';});
}
loadModels();
function splitSections(md){
  const out=[];let cur={title:"总览",body:[]};
  md.split(/\\r?\\n/).forEach(line=>{
    if(/^##\\s+/.test(line)){out.push(cur);cur={title:line.replace(/^##\\s+/,""),body:[]};}
    else cur.body.push(line);
  });
  out.push(cur);return out.filter(s=>s.body.join("").trim());
}
function inline(s){
  s=s.replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;");
  s=s.replace(/\\*\\*(.+?)\\*\\*/g,"<b>$1</b>");
  return s;
}
function render(md){
  const lines=md.split(/\\r?\\n/);const out=[];
  for(let i=0;i<lines.length;i++){
    const line=lines[i];
    if(/^###\\s+/.test(line)){out.push("<h3>"+inline(line.slice(4))+"</h3>");continue;}
    if(/^##\\s+/.test(line)){out.push("<h2>"+inline(line.slice(3))+"</h2>");continue;}
    if(/^#\\s+/.test(line)){out.push("<h2>"+inline(line.slice(2))+"</h2>");continue;}
    if(/^\\s*[-*]\\s+/.test(line)){
      const items=[];
      while(i<lines.length&&/^\\s*[-*]\\s+/.test(lines[i])){items.push("<li>"+inline(lines[i].replace(/^\\s*[-*]\\s+/,""))+"</li>");i++;}
      i--;out.push("<ul>"+items.join("")+"</ul>");continue;
    }
    if(/^\\s*\\|/.test(line)){
      const rows=[];
      while(i<lines.length&&/^\\s*\\|/.test(lines[i])){
        const cells=lines[i].split("|").slice(1,-1).map(c=>c.trim());
        if(!cells.every(c=>/^[-: ]*$/.test(c))){rows.push(cells);}
        i++;
      }
      i--;
      if(rows.length){
        let html="<table>";
        rows.forEach((cells,idx)=>{const tag=idx===0?"th":"td";html+="<tr>"+cells.map(c=>"<"+tag+">"+inline(c)+"</"+tag+">").join("")+"</tr>";});
        out.push(html+"</table>");
      }
      continue;
    }
    if(!line.trim()){continue;}
    out.push("<p>"+inline(line)+"</p>");
  }
  return out.join("\\n");
}
function showResult(res){
  $("result").style.display="block";
  const src=(res.sources||[]).map(s=>s.label+" "+s.count).join(" · ");
  const modeLabel=res.proposal_mode==="intl"?"国际 Research Proposal":"国内九节";
  $("meta").textContent=`检索 ${res.found} 篇（${src||"Europe PMC"}） · 同域 ${res.kept??res.found} 篇 · 挡掉 ${res.dropped??0} 篇 · 全文 ${res.fetched} 篇 · 卡片 ${res.cards} 张 · 结构 ${modeLabel} · tokens ${res.tokens}`;
  $("dlreport").href="/api/view?kind=report&id="+taskId;
  $("dlproposal").href="/api/view?kind=proposal&id="+taskId;
  $("dlmeta").href="/api/view?kind=meta&id="+taskId;
  $("dlmeta").style.display=res.proposal_meta?"inline":"none";
  $("dldocx").href="/api/proposal.docx?id="+taskId;
  $("dldocx").style.display=res.proposal_docx?"inline":"none";
  Promise.all([
    fetch("/api/proposal?id="+taskId).then(r=>r.text()).catch(()=>""),
    fetch("/api/report?id="+taskId).then(r=>r.text()).catch(()=>"")
  ]).then(([pmd,rmd])=>{
    const prefix=res.proposal_mode==="intl"?"Proposal · ":"开题 · ";
    const secs=splitSections(pmd).map(s=>({title:prefix+s.title,body:s.body}))
      .concat(splitSections(rmd).map(s=>({title:"证据 · "+s.title,body:s.body})));
    const tabs=$("tabs");tabs.innerHTML="";
    secs.forEach((s,i)=>{
      const b=document.createElement("button");b.textContent=s.title;
      b.onclick=()=>{[...tabs.children].forEach(x=>x.classList.remove("on"));b.classList.add("on");$("md").innerHTML=render(s.body.join("\\n"));};
      tabs.appendChild(b);if(i===0)b.click();
    });
  });
}
let liveBase=null;
function fmtSec(n){
  n=Math.max(0,Math.floor(n));
  const h=Math.floor(n/3600),m=Math.floor(n%3600/60),s=n%60;
  return h?`${h}:${String(m).padStart(2,"0")}:${String(s).padStart(2,"0")}`:`${m}:${String(s).padStart(2,"0")}`;
}
function tickLive(){
  if(!liveBase)return;
  const d=(Date.now()-liveBase.at)/1000;
  const waited=liveBase.step_age+d;
  const hint=waited>25?"（模型还在返回，页面没死）":"";
  $("live").textContent=`已运行 ${fmtSec(liveBase.elapsed+d)} · 本步已等 ${fmtSec(waited)}${hint}`;
}
setInterval(tickLive,1000);
function renderLogs(lines){
  const box=$("log");
  const nearBottom=box.scrollTop+box.clientHeight>=box.scrollHeight-24;
  box.innerHTML="";
  (lines||[]).forEach(t=>{
    const d=document.createElement("div");
    if(t.indexOf("×")>=0||t.indexOf("失败")>=0)d.className="hit";
    d.textContent=t;
    box.appendChild(d);
  });
  if(nearBottom)box.scrollTop=box.scrollHeight;
}
function poll(){
  fetch("/api/status?id="+taskId).then(r=>r.json()).then(s=>{
    $("fill").style.width=s.percent+"%";$("pct").textContent=s.percent+"%";
    $("step").textContent=s.step;$("detail").textContent=s.detail;
    liveBase={elapsed:s.elapsed||0,step_age:s.step_age||0,at:Date.now()};
    tickLive();
    renderLogs(s.logs);
    if(s.error){liveBase=null;$("error").textContent=s.error;clearInterval(timer);$("run").disabled=false;return;}
    if(s.done){liveBase=null;clearInterval(timer);$("run").disabled=false;showResult(s.result);}
  }).catch(e=>{$("error").textContent=String(e);clearInterval(timer);$("run").disabled=false;});
}
$("run").onclick=()=>{
  const direction=$("direction").value.trim();
  if(!direction){alert("请先写一个研究方向");return;}
  if(!$("oecd_sub").value){alert("请选择 OECD 子类：它决定检索口径与卡片字段");return;}
  const from=$("year_from").value, to=$("year_to").value;
  if(!from||!to){alert("请选择年份范围的起止日期");return;}
  const fy=+from.slice(0,4), ty=+to.slice(0,4);
  if(fy>ty){alert("起始年份不能晚于结束年份");return;}
  $("run").disabled=true;$("result").style.display="none";$("error").textContent="";
  $("progress").style.display="block";$("fill").style.width="0";$("pct").textContent="0%";$("step").textContent="提交中";
  $("log").innerHTML="";$("live").textContent="";liveBase=null;
  const sources=[].slice.call($("sources").querySelectorAll("input[type=checkbox]"))
    .filter(c=>c.checked).map(c=>c.id.replace("src_",""));
  if(!sources.length){alert("至少勾一个可直接检索的源；CNKI 等机构订阅源请在校园网/VPN 入口核对题录");$("run").disabled=false;return;}
  const cond=teamConditions();
  const payload={direction,domain_key:"auto",platform:cond.experiment,budget:cond.budget,period:cond.period,
    wet_lab:cond.wet,years:`${fy}-${ty}`,search_limit:+$("search").value,
    fetch_limit:+$("fetch").value,card_limit:+$("cards").value,model_name:$("model").value,
    proposal_mode:$("proposal_mode").value,
    docx_style:$("docx_style").value,
    sources,oecd:$("oecd_sub").value,team_profile:teamProfile(),owner:$("owner").value};
  fetch("/api/run",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(payload)})
    .then(r=>r.json()).then(d=>{taskId=d.id;timer=setInterval(poll,1200);poll();})
    .catch(e=>{$("error").textContent=String(e);$("run").disabled=false;});
};
</script>
</body>
</html>
"""


class Handler(BaseHTTPRequestHandler):
    server_version = "LitRadar/0.13"

    def log_message(self, fmt: str, *args) -> None:  # 静默，避免刷屏
        return

    def _send(self, code: int, body: bytes, content_type: str = "application/json; charset=utf-8") -> None:
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        # 面板跑在 DSH（另一个端口）里，健康探针需要跨域放行；服务只绑 127.0.0.1。
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self) -> None:  # noqa: N802
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def _json(self, data: dict, code: int = 200) -> None:
        self._send(code, json.dumps(data, ensure_ascii=False).encode("utf-8"))

    def do_GET(self) -> None:  # noqa: N802
        route = urlparse(self.path)
        query = parse_qs(route.query)
        if route.path == "/":
            self._send(200, PAGE.encode("utf-8"), "text/html; charset=utf-8")
            return
        if route.path == "/api/models":
            try:
                self._json(list_models())
            except Exception as exc:  # noqa: BLE001
                self._json({"error": f"读取 DSH 模型配置失败：{exc}"}, 500)
            return
        if route.path == "/api/health":
            try:
                _, api_key, model = resolve_model("deepseek")
                has_key = bool(api_key)
            except Exception:
                model, has_key = "", False
            self._json({"ok": True, "app": "litradar", "version": VERSION,
                        "model": model, "key": has_key})
            return
        if route.path == "/api/groups":
            q = (query.get("q") or [""])[0]
            line = (query.get("line") or ["global"])[0].lower()
            if line not in ("global", "local"):
                line = "global"
            rows = groups.search_local(q) if line == "local" else groups.search_global(q)
            self._json({"groups": [groups.as_json(g) for g in rows],
                        "line": line, "count": len(rows)})
            return
        if route.path == "/api/groups/local/stats":
            self._json(local_store.stats())
            return
        if route.path == "/api/groups/profile":
            gid = (query.get("id") or [""])[0]
            group = groups.get(gid)
            if not group:
                self._json({"error": "研究群不在目录里"}, 404)
                return
            self._json({"group": groups.as_json(group),
                        "identity": groups.identity_patch(group),
                        "evidence": groups.evidence(group)})
            return
        if route.path == "/api/status":
            task_id = (query.get("id") or [""])[0]
            with LOCK:
                task = TASKS.get(task_id)
            if not task:
                self._json({"error": "任务不存在"}, 404)
                return
            self._json({k: task[k] for k in ("step", "detail", "percent", "done", "error", "result")}
                       | {"logs": task.get("logs", [])[-80:],
                          "elapsed": int(time.time() - task.get("t0", time.time())),
                          "step_age": int(time.time() - task.get("last", time.time()))})
            return
        if route.path == "/api/view":
            task_id = (query.get("id") or [""])[0]
            kind = (query.get("kind") or ["report"])[0]
            with LOCK:
                task = TASKS.get(task_id)
            result = (task or {}).get("result") or {}
            if not result:
                self._json({"error": "还没有结果"}, 404)
                return
            label = {"report": "证据简报", "proposal": "开题报告", "meta": "交接元数据"}.get(kind, "结果")
            text = ""
            if kind == "meta":
                path = result.get("proposal_meta") or ""
                if path and Path(path).exists():
                    text = json.dumps(json.loads(Path(path).read_text(encoding="utf-8")),
                                      ensure_ascii=False, indent=2)
            else:
                key = "proposal" if kind == "proposal" else "report"
                path = result.get(key) or ""
                if path and Path(path).exists():
                    text = Path(path).read_text(encoding="utf-8")
            if not text:
                self._json({"error": "还没有" + label}, 404)
                return
            page = _VIEW_PAGE % (label, label, _html.escape(text))
            self._send(200, page.encode("utf-8"), "text/html; charset=utf-8")
            return
        if route.path == "/api/report":
            task_id = (query.get("id") or [""])[0]
            with LOCK:
                task = TASKS.get(task_id)
            if not task or not task.get("result"):
                self._json({"error": "还没有结果"}, 404)
                return
            path = Path(task["result"]["report"])
            self._send(200, path.read_bytes(), "text/markdown; charset=utf-8")
            return
        if route.path == "/api/download":
            task_id = (query.get("id") or [""])[0]
            with LOCK:
                task = TASKS.get(task_id)
            if not task or not task.get("result"):
                self._json({"error": "还没有结果"}, 404)
                return
            path = Path(task["result"]["report"])
            body = path.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/markdown; charset=utf-8")
            self.send_header("Content-Disposition", 'attachment; filename="litradar-report.md"')
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if route.path == "/api/settings":
            stale = credentials.clear_expired()
            base_team = team.defaults()
            self._json({"sources": credentials.all_status(),
                        "expired_sources": stale,
                        "team": {"profile": base_team, "schema": team.schema(),
                                 "evaluation": team.evaluate(base_team)},
                        "oecd": oecd.as_json()})
            return
        if route.path == "/api/proposal":
            task_id = (query.get("id") or [""])[0]
            with LOCK:
                task = TASKS.get(task_id)
            if not task or not task.get("result") or not task["result"].get("proposal"):
                self._json({"error": "还没有开题报告"}, 404)
                return
            self._send(200, Path(task["result"]["proposal"]).read_bytes(),
                       "text/markdown; charset=utf-8")
            return
        if route.path == "/api/proposal.meta":
            task_id = (query.get("id") or [""])[0]
            with LOCK:
                task = TASKS.get(task_id)
            path = (task or {}).get("result", {}).get("proposal_meta") if task else ""
            if not path or not Path(path).exists():
                self._json({"error": "还没有交接元数据"}, 404)
                return
            self._send(200, Path(path).read_bytes(), "application/json; charset=utf-8")
            return
        if route.path == "/api/proposal.docx":
            task_id = (query.get("id") or [""])[0]
            with LOCK:
                task = TASKS.get(task_id)
            path = (task or {}).get("result", {}).get("proposal_docx") if task else ""
            if not path or not Path(path).exists():
                self._json({"error": "没有生成 Word：检查排版权限或选择“不出 Word”"}, 404)
                return
            body = Path(path).read_bytes()
            self.send_response(200)
            self.send_header("Content-Type",
                             "application/vnd.openxmlformats-officedocument.wordprocessingml.document")
            self.send_header("Content-Disposition",
                             "attachment; filename=\"litradar-proposal.docx\"; "
                             "filename*=UTF-8''%E5%BC%80%E9%A2%98%E6%8A%A5%E5%91%8A.docx")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        self._json({"error": "not found"}, 404)

    def do_POST(self) -> None:  # noqa: N802
        path = urlparse(self.path).path
        origin = self.headers.get("Origin") or ""
        if origin and not any(h in origin for h in ("127.0.0.1", "localhost")):
            self._json({"error": "只接受本机页面调用"}, 403)
            return
        length = int(self.headers.get("Content-Length") or 0)
        payload = json.loads(self.rfile.read(length) or b"{}")
        if path == "/api/credentials":
            source = str(payload.get("source") or "")
            if source not in credentials.SPECS:
                self._json({"error": "未知检索源"}, 400)
                return
            try:
                self._json({"status": credentials.save(source, payload.get("values") or {})})
            except Exception as exc:  # noqa: BLE001
                self._json({"error": str(exc)}, 500)
            return
        if path == "/api/credentials/clear":
            source = str(payload.get("source") or "")
            self._json({"status": credentials.clear(source)})
            return
        if path == "/api/credentials/test":
            source = str(payload.get("source") or "")
            try:
                papers, stats = search_all("machine learning", ["machine learning"],
                                           "2024-2026", 3, [source])
                ok = bool(stats and stats[0]["ok"])
                self._json({"ok": ok, "count": len(papers),
                            "error": "" if ok else (stats[0]["error"] if stats else "无响应")})
            except Exception as exc:  # noqa: BLE001
                self._json({"ok": False, "count": 0, "error": str(exc)[:160]})
            return
        if path == "/api/identity":
            try:
                self._json(identity.lookup(str(payload.get("action") or "search"), payload))
            except Exception as exc:  # noqa: BLE001
                self._json({"error": f"身份检索失败：{str(exc)[:200]}"}, 500)
            return
        if path == "/api/team":
            profile = team.quick_derive(payload.get("profile") or {})
            self._json({"profile": profile, "evaluation": team.evaluate(profile)})
            return
        if path == "/api/team/derive":
            profile, evidence, note = _derive_team(payload)
            self._json({"profile": profile, "evaluation": team.evaluate(profile),
                        "evidence": evidence, "note": note})
            return
        if path == "/api/groups/import":
            try:
                if isinstance(payload.get("rows"), list):
                    result = local_store.import_rows(payload["rows"],
                                                     source_label=str(payload.get("source_label") or "用户导入"))
                else:
                    result = local_store.import_text(str(payload.get("text") or ""),
                                                     source_label=str(payload.get("source_label") or "用户导入"))
                result["stats"] = local_store.stats()
                self._json(result)
            except Exception as exc:  # noqa: BLE001
                self._json({"error": f"本地库导入失败：{str(exc)[:200]}"}, 400)
            return
        if path != "/api/run":
            self._json({"error": "not found"}, 404)
            return
        direction = str(payload.get("direction") or "").strip()
        if not direction:
            self._json({"error": "缺少研究方向"}, 400)
            return
        task_id = uuid.uuid4().hex[:12]
        now = time.time()
        with LOCK:
            TASKS[task_id] = {"step": "排队中", "detail": "", "percent": 0,
                              "done": False, "error": "", "result": None,
                              "logs": [], "t0": now, "last": now}

        def _log(text: str) -> None:
            line = f"{time.strftime('%H:%M:%S')}  {text}"
            with LOCK:
                task = TASKS.get(task_id)
                if task is None:
                    return
                task["logs"].append(line)
                del task["logs"][:-200]

        def progress(step: str, detail: str, percent: int) -> None:
            with LOCK:
                task = TASKS[task_id]
                changed = (task["step"], task["detail"], task["percent"]) != (step, detail, percent)
                task.update(step=step, detail=detail, percent=percent, last=time.time())
            if changed:
                _log(f"[{step}] {detail}")

        def note(text: str) -> None:
            _log(text)

        def worker() -> None:
            set_activity(note)
            try:
                result = run_pipeline(
                    direction,
                    platform=payload.get("platform", "不限"),
                    budget=payload.get("budget", "不限"),
                    period=payload.get("period", "不限"),
                    wet_lab=payload.get("wet_lab", "接受"),
                    years=payload.get("years", ""),
                    search_limit=int(payload.get("search_limit", 40)),
                    fetch_limit=int(payload.get("fetch_limit", 8)),
                    card_limit=int(payload.get("card_limit", 8)),
                    model_name=payload.get("model_name", "deepseek"),
                    db_path=DB_PATH,
                    domain_key=payload.get("domain_key", "auto"),
                    sources_list=payload.get("sources") or ["europepmc"],
                    oecd_code=str(payload.get("oecd") or ""),
                    team_profile=payload.get("team_profile") or team.defaults(),
                    owner=str(payload.get("owner") or ""),
                    proposal_mode=str(payload.get("proposal_mode") or "cn"),
                    docx_style=str(payload.get("docx_style") or "c"),
                    progress=progress,
                    note=note,
                )
                with LOCK:
                    TASKS[task_id].update(done=True, result=result, percent=100, step="完成")
                _log("完成：简报与 CSV 已写入 runs 目录")
            except Exception as exc:  # noqa: BLE001
                with LOCK:
                    TASKS[task_id].update(error=f"{exc}\n{traceback.format_exc(limit=3)}",
                                          done=True, step="失败")
                _log(f"× 失败：{str(exc)[:120]}")
            finally:
                set_activity(None)

        threading.Thread(target=worker, daemon=True).start()
        self._json({"id": task_id})


def serve(host: str = "127.0.0.1", port: int = 8899) -> None:
    httpd = ThreadingHTTPServer((host, port), Handler)
    print(f"LitRadar 界面已启动：http://{host}:{port}")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()


if __name__ == "__main__":
    serve()
