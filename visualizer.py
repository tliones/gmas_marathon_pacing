from __future__ import annotations

import json
from typing import Optional

import numpy as np
import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

from course_io import parse_time_to_seconds, course_has_lat_lon

DEFAULT_YOUTUBE_ID = "lLwf_fIW0L8"


def load_video_sync_csv(file_or_path) -> pd.DataFrame:
    df = pd.read_csv(file_or_path, dtype=str).fillna("")
    df = df.drop(columns=[c for c in df.columns if str(c).startswith("Unnamed")], errors="ignore")
    if "mile" not in df.columns:
        raise ValueError("Video sync CSV needs a mile column.")

    if "video_second" in df.columns:
        seconds = df["video_second"].apply(parse_time_to_seconds)
    else:
        seconds = pd.Series([np.nan] * len(df), dtype="float64")

    for backup_col in ["time_mmss", "timestamp", "time", "video_seconds", "seconds", "time_seconds"]:
        if backup_col in df.columns:
            mask = seconds.isna()
            if mask.any():
                seconds.loc[mask] = df.loc[mask, backup_col].apply(parse_time_to_seconds)

    df["video_second"] = pd.to_numeric(seconds, errors="coerce").astype("float64")
    df["mile"] = pd.to_numeric(df["mile"], errors="coerce").astype("float64")
    if "landmark_or_note" not in df.columns:
        df["landmark_or_note"] = df.get("notes", "")
    df["landmark_or_note"] = df["landmark_or_note"].fillna("").astype(str).str.strip()
    df = df.dropna(subset=["video_second", "mile"]).sort_values("video_second").reset_index(drop=True)
    return df


def _clean_marker_records(markers: Optional[pd.DataFrame]) -> list[dict]:
    if markers is None or markers.empty:
        return []
    df = markers.copy()
    for col in ["mile", "marker_type", "name", "items", "notes"]:
        if col not in df.columns:
            df[col] = ""
    df["mile"] = pd.to_numeric(df["mile"], errors="coerce")
    df = df.dropna(subset=["mile"])
    for col in ["marker_type", "name", "items", "notes"]:
        df[col] = df[col].fillna("").astype(str)
    return df[["mile", "marker_type", "name", "items", "notes"]].to_dict(orient="records")


def render_video_visualizer(
    course: pd.DataFrame,
    markers: Optional[pd.DataFrame],
    sync: Optional[pd.DataFrame],
    youtube_id: str = DEFAULT_YOUTUBE_ID,
    height: int = 900,
) -> None:
    """Render the video-synced course visualizer from the original app as a reusable component."""
    if course is None or course.empty or not course_has_lat_lon(course):
        st.info("Add a course CSV/GPX with lat/lon to enable the map/video visualizer.")
        return
    if sync is None or len(sync) < 2:
        st.info("Add data/video_mile_sync_template.csv, or upload a sync CSV, to enable video-to-mile syncing.")
        return

    df = course.copy()
    needed = ["mile", "lat", "lon", "elevation_smooth_ft", "grade_smooth_percent"]
    missing = [c for c in needed if c not in df.columns]
    if missing:
        st.warning(f"Visualizer needs these columns: {missing}")
        return

    df = df.dropna(subset=["mile", "lat", "lon"]).sort_values("mile").reset_index(drop=True)
    if len(df) > 2400:
        step = int(np.ceil(len(df) / 2400))
        df = df.iloc[::step].copy()
        if df.iloc[-1]["mile"] != course.iloc[-1]["mile"]:
            df = pd.concat([df, course.tail(1)], ignore_index=True)

    course_records = df[needed].to_dict(orient="records")
    sync_records = sync[["video_second", "mile", "landmark_or_note"]].to_dict(orient="records")
    marker_records = _clean_marker_records(markers)

    html = _HTML.replace("__COURSE_JSON__", json.dumps(course_records))
    html = html.replace("__SYNC_JSON__", json.dumps(sync_records))
    html = html.replace("__MARKERS_JSON__", json.dumps(marker_records))
    html = html.replace("__YOUTUBE_ID__", json.dumps(str(youtube_id).strip()))
    components.html(html, height=height, scrolling=False)


_HTML = r"""
<!DOCTYPE html>
<html>
<head>
  <meta charset="utf-8" />
  <script src="https://cdn.plot.ly/plotly-2.35.2.min.js"></script>
  <link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css" />
  <script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
  <style>
    :root { --bg:#0b1020; --panel:#111827; --panel2:#0f172a; --border:#253047; --text:#f8fafc; --muted:#a7b0c0; --blue:#3b82f6; --orange:#f97316; }
    html, body { margin:0; padding:0; background:var(--bg); color:var(--text); font-family:Arial, Helvetica, sans-serif; overflow:hidden; }
    .app { height:96vh; min-height:820px; display:grid; grid-template-rows:42px 1fr; gap:8px; padding:8px; box-sizing:border-box; }
    .topbar { display:flex; align-items:center; justify-content:space-between; background:linear-gradient(90deg,#111827,#172554); border:1px solid var(--border); border-radius:14px; padding:8px 14px; }
    .title { font-size:20px; font-weight:800; } .subtitle { color:var(--muted); font-size:13px; }
    .dashboard { display:grid; grid-template-columns:38% 26% 36%; grid-template-rows:34% 31% 35%; gap:8px; min-height:0; }
    .panel { background:var(--panel); border:1px solid var(--border); border-radius:14px; padding:10px; box-sizing:border-box; min-height:0; overflow:hidden; }
    .video-panel { grid-column:1/2; grid-row:1/3; display:flex; flex-direction:column; gap:8px; }
    .context-panel { grid-column:2/3; grid-row:1/3; overflow:auto; }
    .map-panel { grid-column:3/4; grid-row:1/3; }
    .elev-panel { grid-column:1/3; grid-row:3/4; } .grade-panel { grid-column:3/4; grid-row:3/4; }
    .video-wrap { position:relative; width:100%; flex:1; min-height:250px; overflow:hidden; border-radius:12px; background:#000; }
    #player { position:absolute; top:0; left:0; width:100% !important; height:100% !important; }
    .metrics { display:grid; grid-template-columns:repeat(2,1fr); gap:8px; margin-bottom:8px; }
    .metric { background:var(--panel2); border:1px solid var(--border); border-radius:12px; padding:8px; }
    .metric-label { color:var(--muted); font-size:12px; margin-bottom:2px; }
    .metric-value { color:#fff; font-size:24px; line-height:1.1; font-weight:800; }
    .subhead { font-size:16px; font-weight:800; margin:8px 0 6px 0; }
    .cue { background:#102a43; border:1px solid #1f4e79; border-radius:12px; padding:9px; line-height:1.35; font-size:13px; margin-bottom:8px; }
    .marker { border-left:4px solid var(--blue); padding:7px 9px; margin:7px 0; background:var(--panel2); border-radius:8px; line-height:1.32; font-size:13px; }
    .small { font-size:12px; color:var(--muted); line-height:1.35; }
    #elevationPlot, #gradePlot, #map { height:calc(100% - 22px); width:100%; }
    .panel-title { font-size:15px; font-weight:800; margin:0 0 4px 0; }
  </style>
</head>
<body>
  <div class="app">
    <div class="topbar"><div><div class="title">Grandma’s Course Visualizer</div><div class="subtitle">Video-synced elevation, grade, aid stations, and live course position</div></div><div class="subtitle" id="statusText">Loading course...</div></div>
    <div class="dashboard">
      <div class="panel video-panel"><div class="video-wrap"><div id="player"></div></div></div>
      <div class="panel context-panel">
        <div class="metrics">
          <div class="metric"><div class="metric-label">Video Time</div><div class="metric-value" id="timeMetric">0:00</div></div>
          <div class="metric"><div class="metric-label">Course Mile</div><div class="metric-value" id="mileMetric">0.00</div></div>
          <div class="metric"><div class="metric-label">Elevation</div><div class="metric-value" id="elevMetric">--</div></div>
          <div class="metric"><div class="metric-label">Smoothed Grade</div><div class="metric-value" id="gradeMetric">--</div></div>
          <div class="metric"><div class="metric-label">Next 1 mi Gain</div><div class="metric-value" id="gainMetric">--</div></div>
          <div class="metric"><div class="metric-label">Next 1 mi Loss</div><div class="metric-value" id="lossMetric">--</div></div>
        </div>
        <div class="subhead" id="cueTitle">Course Cue</div><div class="cue" id="cueText">Loading course context...</div>
        <div class="subhead">Upcoming course markers</div><div id="markerList" class="small">Loading markers...</div>
      </div>
      <div class="panel map-panel"><div class="panel-title">Course Map</div><div id="map"></div></div>
      <div class="panel elev-panel"><div class="panel-title">Elevation Profile</div><div id="elevationPlot"></div></div>
      <div class="panel grade-panel"><div class="panel-title">Smoothed Grade Profile</div><div id="gradePlot"></div></div>
    </div>
  </div>
<script>
const course = __COURSE_JSON__.map(d => ({...d, mile:Number(d.mile), lat:Number(d.lat), lon:Number(d.lon), elevation_smooth_ft:Number(d.elevation_smooth_ft), grade_smooth_percent:Number(d.grade_smooth_percent)}));
const sync = __SYNC_JSON__.map(d => ({...d, video_second:Number(d.video_second), mile:Number(d.mile)}));
const markers = __MARKERS_JSON__.map(d => ({...d, mile:Number(d.mile), marker_type:String(d.marker_type||"marker"), name:String(d.name||""), items:String(d.items||""), notes:String(d.notes||"")})).filter(d => Number.isFinite(d.mile));
const youtubeId = __YOUTUBE_ID__;
let player, map, courseMarker, liveUpdateTimer;
const latLngs = course.map(d => [d.lat, d.lon]);
const elevationX = course.map(d => d.mile), elevationY = course.map(d => d.elevation_smooth_ft), gradeY = course.map(d => d.grade_smooth_percent);
function formatSeconds(seconds){ seconds=Math.round(seconds); const m=Math.floor(seconds/60), s=seconds%60; return String(m)+":"+String(s).padStart(2,"0"); }
function interpolateMileFromVideo(t){ if(t<=sync[0].video_second) return sync[0].mile; if(t>=sync[sync.length-1].video_second) return sync[sync.length-1].mile; for(let i=0;i<sync.length-1;i++){ const a=sync[i], b=sync[i+1]; if(t>=a.video_second && t<=b.video_second){ const r=(t-a.video_second)/(b.video_second-a.video_second); return a.mile+r*(b.mile-a.mile); } } return sync[0].mile; }
function nearestCoursePoint(mile){ let best=course[0], bestDiff=Math.abs(course[0].mile-mile); for(const p of course){ const diff=Math.abs(p.mile-mile); if(diff<bestDiff){ best=p; bestDiff=diff; } } return best; }
function summarizeNextMile(mile){ const window=course.filter(p => p.mile>=mile && p.mile<=mile+1); if(window.length<2) return {gain:0,loss:0}; let gain=0, loss=0; for(let i=1;i<window.length;i++){ const diff=window[i].elevation_smooth_ft-window[i-1].elevation_smooth_ft; if(diff>0) gain+=diff; if(diff<0) loss+=Math.abs(diff); } return {gain,loss}; }
function getCue(mile, grade){ if(mile<5) return {title:"Early control", text:"Settle in. Arrive at mile 5 feeling almost too relaxed."}; if(mile>=20.5 && mile<=21.7) return {title:"Lemon Drop Hill area", text:"Shorten stride, keep cadence, and hold effort rather than chasing pace."}; if(mile>=24) return {title:"Finish setup", text:"Use the crowd, but keep form together. Press only if controlled."}; if(grade>1.5) return {title:"Climbing cue", text:"Hold effort and avoid forcing goal pace uphill."}; if(grade<-1.5) return {title:"Downhill cue", text:"Stay smooth and avoid overstriding."}; return {title:"Rhythm cue", text:"Run relaxed and steady. Keep fueling and hydration on schedule."}; }
function markerLabel(m){ const t=String(m.marker_type||"").toLowerCase(), name=String(m.name||"").toLowerCase(), items=String(m.items||"").toLowerCase(); if(t.includes("aid")||name.includes("aid")||items.includes("water")) return "💧"; if(t.includes("food")||items.includes("fruit")) return "🍌"; if(t.includes("hill")||name.includes("hill")) return "⛰️"; if(t.includes("finish")) return "🏁"; if(t.includes("start")) return "▶"; return "●"; }
function markerColor(m){ const t=String(m.marker_type||"").toLowerCase(), name=String(m.name||"").toLowerCase(), items=String(m.items||"").toLowerCase(); if(t.includes("aid")||name.includes("aid")||items.includes("water")) return "#38bdf8"; if(t.includes("food")||items.includes("fruit")) return "#22c55e"; if(t.includes("hill")||name.includes("hill")) return "#ef4444"; if(t.includes("start")||t.includes("finish")) return "#f97316"; return "#e5e7eb"; }
function updateMarkers(mile){ const upcoming=markers.filter(m => m.mile>=mile-0.02 && m.mile<=mile+1).slice(0,5); const next=markers.find(m => m.mile>=mile-0.02); const el=document.getElementById("markerList"); function html(m){ const away=Math.max(0,m.mile-mile); return `<div class="marker"><b>Mile ${m.mile.toFixed(1)}: ${m.name}</b><div><i>${(m.marker_type||"marker").replaceAll("_"," ")}</i></div><div><b>${away>0.05 ? away.toFixed(1)+" mi ahead" : "Now / very close"}</b></div><div>${m.items||""}</div><div>${m.notes||""}</div></div>`; } if(markers.length===0){el.innerHTML="No course markers loaded."; return;} if(upcoming.length>0){el.innerHTML=upcoming.map(html).join(""); return;} if(next){el.innerHTML="<div class='small'>No marker in the next mile. Next marker:</div>"+html(next); return;} el.innerHTML="No more course markers ahead."; }
function elevationAtMile(mile){ if(mile<=course[0].mile) return course[0].elevation_smooth_ft; if(mile>=course[course.length-1].mile) return course[course.length-1].elevation_smooth_ft; for(let i=0;i<course.length-1;i++){ const a=course[i], b=course[i+1]; if(mile>=a.mile && mile<=b.mile){ const r=(mile-a.mile)/(b.mile-a.mile); return a.elevation_smooth_ft+r*(b.elevation_smooth_ft-a.elevation_smooth_ft); } } return course[0].elevation_smooth_ft; }
function initializePlots(){ const base={paper_bgcolor:"#111827", plot_bgcolor:"#111827", font:{color:"#f8fafc", size:10}, margin:{l:44,r:12,t:5,b:32}, xaxis:{title:"Mile", gridcolor:"#334155", zerolinecolor:"#334155"}, showlegend:false}; const usable=markers.filter(m => Number.isFinite(m.mile)); const markerTrace={x:usable.map(m=>m.mile), y:usable.map(m=>elevationAtMile(m.mile)), mode:"markers+text", text:usable.map(markerLabel), textposition:"top center", marker:{size:10,color:usable.map(markerColor),line:{color:"#0b1020",width:1}}, hovertemplate:"Mile %{x:.1f}<extra></extra>"}; Plotly.newPlot("elevationPlot",[{x:elevationX,y:elevationY,mode:"lines",line:{width:2,color:"#60a5fa"}}, markerTrace, {x:[0],y:[elevationY[0]],mode:"markers",marker:{size:14,color:"#f97316"}}], {...base, yaxis:{title:"Elevation, ft", gridcolor:"#334155", zerolinecolor:"#334155"}}, {responsive:true}); Plotly.newPlot("gradePlot",[{x:elevationX,y:gradeY,mode:"lines",line:{width:2,color:"#a78bfa"}}, {x:[0],y:[gradeY[0]],mode:"markers",marker:{size:14,color:"#f97316"}}], {...base, yaxis:{title:"Grade, %", gridcolor:"#334155", zerolinecolor:"#334155"}, shapes:[{type:"line",x0:0,x1:course[course.length-1].mile,y0:0,y1:0,line:{color:"#94a3b8",width:1,dash:"dash"}}]}, {responsive:true}); }
function initializeMap(){ map=L.map("map", {zoomControl:false}).setView(latLngs[0],12); L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {maxZoom:19, attribution:"&copy; OpenStreetMap"}).addTo(map); const line=L.polyline(latLngs,{color:"#3b82f6",weight:4}).addTo(map); markers.forEach(m => { const p=nearestCoursePoint(m.mile); L.circleMarker([p.lat,p.lon], {radius:5,color:markerColor(m),fillColor:markerColor(m),fillOpacity:0.85,weight:1}).bindPopup(`${markerLabel(m)} <b>Mile ${m.mile.toFixed(1)}: ${m.name}</b><br>${m.items||""}<br>${m.notes||""}`).addTo(map); }); courseMarker=L.circleMarker(latLngs[0], {radius:8,color:"#f97316",fillColor:"#f97316",fillOpacity:1}).addTo(map); map.fitBounds(line.getBounds(), {padding:[8,8]}); }
function renderDisplayAtTime(seconds){ const t=Number.isFinite(Number(seconds)) ? Number(seconds) : 0; const mile=interpolateMileFromVideo(t); const p=nearestCoursePoint(mile); const next=summarizeNextMile(mile); const cue=getCue(mile,p.grade_smooth_percent); document.getElementById("timeMetric").innerText=formatSeconds(t); document.getElementById("mileMetric").innerText=mile.toFixed(2); document.getElementById("elevMetric").innerText=Math.round(p.elevation_smooth_ft)+" ft"; document.getElementById("gradeMetric").innerText=p.grade_smooth_percent.toFixed(1)+"%"; document.getElementById("gainMetric").innerText=Math.round(next.gain)+" ft"; document.getElementById("lossMetric").innerText=Math.round(next.loss)+" ft"; document.getElementById("cueTitle").innerText=cue.title; document.getElementById("cueText").innerText=cue.text; document.getElementById("statusText").innerText="Mile "+mile.toFixed(2)+" • "+formatSeconds(t); try{ Plotly.restyle("elevationPlot", {x:[[mile]], y:[[p.elevation_smooth_ft]]}, [2]); Plotly.restyle("gradePlot", {x:[[mile]], y:[[p.grade_smooth_percent]]}, [1]); }catch(e){} if(courseMarker && map){ const latlng=[p.lat,p.lon]; courseMarker.setLatLng(latlng); map.panTo(latlng, {animate:true, duration:0.25}); } updateMarkers(mile); }
function updateLiveDisplay(){ if(player && typeof player.getCurrentTime === "function") renderDisplayAtTime(Number(player.getCurrentTime())); }
function createYouTubePlayer(){ if(player || !window.YT || typeof YT.Player !== "function") return; player=new YT.Player("player", {videoId:youtubeId, playerVars:{rel:0, modestbranding:1, playsinline:1}, events:{onReady:function(){initializePlots(); initializeMap(); updateLiveDisplay(); if(liveUpdateTimer) clearInterval(liveUpdateTimer); liveUpdateTimer=setInterval(updateLiveDisplay,500);}, onError:function(){document.getElementById("statusText").innerText="Video player failed to load.";}}}); }
window.onYouTubeIframeAPIReady = createYouTubePlayer;
(function loadApi(){ if(window.YT && typeof YT.Player === "function"){ createYouTubePlayer(); return; } const tag=document.createElement("script"); tag.id="youtube-iframe-api"; tag.src="https://www.youtube.com/iframe_api"; tag.async=true; tag.onerror=function(){document.getElementById("statusText").innerText="Could not load YouTube API.";}; document.head.appendChild(tag); const retry=setInterval(function(){ if(player){clearInterval(retry); return;} if(window.YT && typeof YT.Player === "function"){ createYouTubePlayer(); clearInterval(retry); }},250); setTimeout(function(){clearInterval(retry);},10000); })();
</script>
</body>
</html>
"""
