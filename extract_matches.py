#!/usr/bin/env python3
"""
JFATV 全日本U-12アーカイブ 字幕取得 & 戦術ポイント自動照合スクリプト

使い方:
  python extract_matches.py                  # match_videos.json の全動画を照合（未取得のみ字幕取得）
  python extract_matches.py --offline        # キャッシュ済み字幕のみで再照合
  python extract_matches.py --refresh        # 全動画の字幕を再取得して照合
  python extract_matches.py --points T01,T07 # 特定の戦術ポイントのみ照合

設計方針:
  - 動画本体はダウンロードせず、YouTube字幕（手動／自動生成）のみを取得します。
  - match_videos.json に試合動画URLを追加して再実行するだけで自動拡張できます。
  - 解説はプレー直後に語られるため、クリップ区間は原則
    「開始＝字幕ヒット時刻の12秒前」「終了＝解説終了の5秒後」（最大30秒）で自動補正します。
"""

import argparse
import concurrent.futures
import html
import json
import re
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
RULES_PATH = BASE_DIR / "tactics_rules.json"
VIDEOS_PATH = BASE_DIR / "match_videos.json"
CACHE_DIR = BASE_DIR / "subtitles_cache"
OUTPUT_JSON = BASE_DIR / "matched_clips.json"
OUTPUT_MD = BASE_DIR / "match_report.md"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "ja-JP,ja;q=0.9,en-US;q=0.8,en;q=0.7",
}

# プロ解説者がプレーを評価・解説・称賛している文脈を示す語句
ANALYST_CONTEXT_CUES = [
    "ですよね",
    "ますよね",
    "と思います",
    "ポイント",
    "見事",
    "うまい",
    "素晴らしい",
    "すごい",
    "冷静",
    "大事",
    "重要",
    "狙い",
    "考え方",
    "意識",
    "判断",
    "コントロール",
    "対応",
    "しっかり",
    "意図的",
    "いい距離感",
    "いい守備",
    "いいです",
    "よかった",
    "良かった",
    "ですね",
    "んですよね",
    "からね",
]

# 試合プレー解説ではない定型アナウンスを除外
GLOBAL_BOILERPLATE_PATTERNS = [
    r"スターティングメンバー",
    r"サブのメンバー",
    r"8人制サッカーを導入",
    r"1人審判で行われます",
    r"交代選手の再入場",
    r"本日の主審",
    r"放送の解説は",
]


def fmt_mmss(sec: float) -> str:
    sec_i = max(0, int(round(sec)))
    m, s = divmod(sec_i, 60)
    return f"{m:02d}:{s:02d}"


def extract_video_id(url: str) -> str:
    parsed = urllib.parse.urlparse(url)
    if parsed.hostname in ("youtu.be",):
        return parsed.path.lstrip("/")
    qs = urllib.parse.parse_qs(parsed.query)
    if "v" in qs:
        return qs["v"][0]
    m = re.search(r"([A-Za-z0-9_-]{11})", url)
    return m.group(1) if m else ""


def post_json(url: str, payload: dict, extra_headers=None) -> dict:
    data = json.dumps(payload).encode("utf-8")
    headers = dict(HEADERS)
    headers["Content-Type"] = "application/json"
    if extra_headers:
        headers.update(extra_headers)
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=25) as resp:
        return json.loads(resp.read().decode("utf-8", errors="replace"))


def fetch_watch_meta(video_id: str):
    url = f"https://www.youtube.com/watch?v={video_id}"
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=25) as resp:
        page = resp.read().decode("utf-8", errors="replace")
    api_key_m = re.search(r'"INNERTUBE_API_KEY":"([^"]+)"', page)
    api_key = api_key_m.group(1) if api_key_m else ""
    pr = {}
    marker = "var ytInitialPlayerResponse = "
    idx = page.find(marker)
    if idx != -1:
        dec = json.JSONDecoder()
        pr, _ = dec.raw_decode(page, idx + len(marker))
    return api_key, pr


def fetch_innertube_android(video_id: str, api_key: str) -> dict:
    url = f"https://www.youtube.com/youtubei/v1/player?key={api_key}"
    payload = {
        "context": {
            "client": {
                "clientName": "ANDROID",
                "clientVersion": "20.10.38",
                "hl": "ja",
                "gl": "JP",
            }
        },
        "videoId": video_id,
    }
    return post_json(
        url,
        payload,
        {"User-Agent": "com.google.android.youtube/20.10.38 (Linux; U; Android 14)"},
    )


def parse_caption_xml(xml_text: str):
    root = ET.fromstring(xml_text)
    segs = []
    for el in root.findall(".//text"):
        start = float(el.attrib.get("start", "0"))
        dur = float(el.attrib.get("dur", "0"))
        txt = html.unescape("".join(el.itertext())).replace("\n", " ").strip()
        if txt:
            segs.append({"start": round(start, 2), "duration": round(dur, 2), "text": txt})
    if segs:
        return segs
    for el in root.findall(".//p"):
        t = int(el.attrib.get("t", "0")) / 1000.0
        d = int(el.attrib.get("d", "0")) / 1000.0
        txt = html.unescape("".join(el.itertext())).replace("\n", " ").strip()
        if txt:
            segs.append({"start": round(t, 2), "duration": round(d, 2), "text": txt})
    return segs


def pick_ja_track(pr: dict):
    tracks = (
        pr.get("captions", {})
        .get("playerCaptionsTracklistRenderer", {})
        .get("captionTracks", [])
    )
    ja_manual = [
        t for t in tracks if t.get("languageCode", "").startswith("ja") and t.get("kind") != "asr"
    ]
    ja_asr = [
        t for t in tracks if t.get("languageCode", "").startswith("ja") and t.get("kind") == "asr"
    ]
    if ja_manual:
        return ja_manual[0], "manual_ja"
    if ja_asr:
        return ja_asr[0], "asr_ja"
    return None, "no_ja_track"


def fetch_subtitles_for_video(
    video_entry: dict, force_refresh: bool = False, offline: bool = False
) -> dict:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    vid = extract_video_id(video_entry["url"])
    cache_file = CACHE_DIR / f"{vid}.json"

    if cache_file.exists() and not force_refresh:
        with open(cache_file, "r", encoding="utf-8") as f:
            cached = json.load(f)
        cached["match_name"] = video_entry.get("match_name", cached.get("match_name", ""))
        cached["tournament"] = video_entry.get("tournament", cached.get("tournament", ""))
        cached["format"] = video_entry.get("format", cached.get("format", ""))
        return cached

    result = {
        "video_id": vid,
        "url": f"https://www.youtube.com/watch?v={vid}",
        "tournament": video_entry.get("tournament", ""),
        "match_name": video_entry.get("match_name", ""),
        "format": video_entry.get("format", ""),
        "youtube_title": "",
        "channel": "",
        "length_sec": 0,
        "status": "skipped",
        "skip_reason": "",
        "caption_type": "",
        "segment_count": 0,
        "speech_chars": 0,
        "segments": [],
    }

    if offline:
        result["skip_reason"] = "オフラインモードのため未キャッシュ動画をスキップ"
        return result

    try:
        api_key, web_pr = fetch_watch_meta(vid)
        playability = web_pr.get("playabilityStatus", {})
        if playability.get("status") not in ("OK", None):
            result["skip_reason"] = (
                f"再生不可 ({playability.get('status')}: {playability.get('reason', '')})"
            )
            with open(cache_file, "w", encoding="utf-8") as f:
                json.dump(result, f, ensure_ascii=False, indent=2)
            return result

        vd = web_pr.get("videoDetails", {})
        result["youtube_title"] = vd.get("title", "")
        result["channel"] = vd.get("author", "")
        result["length_sec"] = int(vd.get("lengthSeconds", "0") or 0)

        pr_android = fetch_innertube_android(vid, api_key) if api_key else {}
        track, kind = pick_ja_track(pr_android)
        if not track:
            track, kind = pick_ja_track(web_pr)

        if not track:
            result["skip_reason"] = "日本語字幕なし（手動・自動生成とも利用不可）"
        else:
            req = urllib.request.Request(track["baseUrl"], headers=HEADERS)
            with urllib.request.urlopen(req, timeout=25) as resp:
                xml_text = resp.read().decode("utf-8", errors="replace")
            segs = parse_caption_xml(xml_text) if xml_text.strip() else []
            if not segs:
                req2 = urllib.request.Request(track["baseUrl"] + "&fmt=json3", headers=HEADERS)
                with urllib.request.urlopen(req2, timeout=25) as resp2:
                    jtxt = resp2.read().decode("utf-8", errors="replace")
                if jtxt.strip():
                    j = json.loads(jtxt)
                    for ev in j.get("events", []):
                        if "segs" in ev:
                            txt = "".join(s.get("utf8", "") for s in ev["segs"]).replace("\n", " ").strip()
                            if txt:
                                segs.append({
                                    "start": round(ev.get("tStartMs", 0) / 1000.0, 2),
                                    "duration": round(ev.get("dDurationMs", 0) / 1000.0, 2),
                                    "text": txt,
                                })

            speech_segs = [
                s for s in segs
                if not re.fullmatch(r"(\[.*?\]|\s|♪|拍手|音楽)+", s["text"])
            ]
            speech_chars = sum(len(re.sub(r"\[.*?\]|\s+", "", s["text"])) for s in speech_segs)

            result["caption_type"] = kind
            result["segments"] = segs
            result["segment_count"] = len(segs)
            result["speech_chars"] = speech_chars

            if len(speech_segs) < 5 or speech_chars < 80:
                result["skip_reason"] = f"解説・実況音声が不足（発話文字数={speech_chars}）"
            else:
                result["status"] = "ok"

    except Exception as e:
        result["skip_reason"] = f"字幕取得エラー: {e}"

    with open(cache_file, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    return result


def clean_text(text: str) -> str:
    t = re.sub(r"\[.*?\]", "", text)
    t = re.sub(r"\s+", " ", t).strip()
    return t


def match_pattern(pattern: str, text: str):
    """正規表現または部分文字列としてマッチを返す。"""
    try:
        return re.search(pattern, text)
    except re.error:
        idx = text.find(pattern)
        if idx != -1:
            return re.search(re.escape(pattern), text)
        return None


def char_bigrams(text: str) -> set:
    t = re.sub(r"[\s、。！？・,.!?]", "", text)
    return {t[i : i + 2] for i in range(len(t) - 1)} if len(t) >= 2 else set()


def text_similarity(a: str, b: str) -> float:
    sa, sb = char_bigrams(a), char_bigrams(b)
    if not sa or not sb:
        return 0.0
    return len(sa & sb) / len(sa | sb)


def estimate_exact_hit_time(win_segs, joined_text: str, match_span):
    """スライディングウィンドウ内のマッチ文字位置から正確な発話開始・終了時刻を推定する。"""
    if not win_segs:
        return 0.0, 0.0
    start_char, end_char = match_span
    cursor = 0
    hit_start = win_segs[0]["start"]
    hit_end = win_segs[-1]["start"] + win_segs[-1]["duration"]
    found_start = False

    for seg in win_segs:
        seg_txt = clean_text(seg["text"])
        seg_len = max(1, len(seg_txt))
        seg_s = seg["start"]
        seg_e = seg["start"] + max(seg["duration"], 2.0)

        if not found_start and cursor <= start_char < cursor + seg_len + 1:
            frac = max(0.0, min(1.0, (start_char - cursor) / seg_len))
            hit_start = seg_s + (seg_e - seg_s) * frac
            found_start = True

        if cursor <= end_char <= cursor + seg_len + 1:
            frac_e = max(0.0, min(1.0, (end_char - cursor) / seg_len))
            # 解説文の終わりまで含めるため、最低でも該当セグメント終了または+4秒を確保
            hit_end = max(seg_s + (seg_e - seg_s) * frac_e + 4.0, seg_e)
            break

        cursor += len(seg_txt)

    return hit_start, hit_end


def build_summary_snippet(joined_text: str, match_span, max_len: int = 115) -> str:
    """ヒット箇所を中心に読みやすい抜粋（要約テキスト）を作る。"""
    if len(joined_text) <= max_len:
        return joined_text
    s, e = match_span
    center = (s + e) // 2
    half = max_len // 2
    left = max(0, center - half)
    right = min(len(joined_text), left + max_len)
    left = max(0, right - max_len)
    snippet = joined_text[left:right].strip()
    if left > 0:
        snippet = "…" + snippet
    if right < len(joined_text):
        snippet = snippet + "…"
    return snippet


def compute_confidence(raw_score: float, has_primary: bool, has_analyst: bool):
    """スコアを一致度（0-100%）とラベル（高／中／参考）に変換。"""
    pct = min(98, int(round(45 + raw_score * 5.2)))
    if (has_primary and has_analyst and raw_score >= 6.5) or raw_score >= 9.0:
        return "高（★★★）", max(pct, 85)
    if (has_primary and raw_score >= 4.0) or (has_analyst and raw_score >= 5.5):
        return "中（★★☆）", min(84, max(pct, 68))
    return "参考（★☆☆）", min(67, max(pct, 52))


def match_point_in_video(point: dict, video_data: dict) -> list:
    if video_data["status"] != "ok":
        return []

    segs = video_data["segments"]
    length_sec = video_data["length_sec"] or 3600
    kw = point["search_keywords"]
    primary_list = kw.get("primary", [])
    synonym_list = kw.get("synonyms_and_phrases", [])
    context_list = kw.get("context", [])
    exclude_list = kw.get("exclude", [])

    candidates = []
    n = len(segs)

    for i in range(n):
        t0 = segs[i]["start"]
        win_segs = []
        for j in range(i, n):
            if segs[j]["start"] - t0 <= 13.0 or len(win_segs) == 0:
                win_segs.append(segs[j])
                if len(win_segs) >= 5:
                    break
            else:
                break

        joined = "".join(clean_text(s["text"]) for s in win_segs)
        if not joined:
            continue

        # 定型アナウンス・除外パターン判定
        if any(re.search(bp, joined) for bp in GLOBAL_BOILERPLATE_PATTERNS):
            continue
        if any(match_pattern(ex, joined) for ex in exclude_list):
            continue

        matched_primary = []
        matched_spans = []
        for p in primary_list:
            m = match_pattern(p, joined)
            if m:
                matched_primary.append(m.group(0))
                matched_spans.append(m.span())

        matched_syn = []
        for s_pat in synonym_list:
            m = match_pattern(s_pat, joined)
            if m:
                matched_syn.append(m.group(0))
                matched_spans.append(m.span())

        if not matched_primary and not matched_syn:
            continue

        matched_ctx = [c for c in context_list if match_pattern(c, joined)]
        matched_analyst = [cue for cue in ANALYST_CONTEXT_CUES if cue in joined]

        # 重複表現をユニーク化
        matched_primary = list(dict.fromkeys(matched_primary))
        matched_syn = list(dict.fromkeys(matched_syn))
        matched_ctx = list(dict.fromkeys(matched_ctx))
        matched_analyst = list(dict.fromkeys(matched_analyst))

        # 単なる同義語1語のみ＆解説文脈なしはノイズとして弾く
        if not matched_primary:
            if len(matched_syn) < 2 and not (matched_ctx and matched_analyst):
                continue

        raw_score = (
            len(matched_primary) * 4.0
            + len(matched_syn) * 2.2
            + min(len(matched_ctx), 3) * 1.0
            + (2.0 if matched_analyst else 0.0)
            + (0.8 if len(matched_analyst) >= 2 else 0.0)
        )
        # フルマッチ映像は12秒前の流れが切れないためわずかに優先
        if video_data.get("format") == "full":
            raw_score += 0.5

        if raw_score < 4.5:
            continue

        # 最も重要なヒット位置（primary優先）
        anchor_span = matched_spans[0]
        hit_start, comment_end = estimate_exact_hit_time(win_segs, joined, anchor_span)

        # 【重要】解説ズレ補正：開始=ヒット12秒前、終了=解説終了5秒後（最大30秒）
        clip_start = max(0, int(round(hit_start - 12)))
        clip_end_raw = int(round(comment_end + 5))
        clip_end = min(length_sec, clip_end_raw, clip_start + 30)
        # 最低でも18秒は確保（動画末尾を超えない範囲で）
        if clip_end - clip_start < 18:
            clip_end = min(length_sec, clip_start + 22)

        conf_label, conf_pct = compute_confidence(
            raw_score, bool(matched_primary), bool(matched_analyst)
        )
        snippet = build_summary_snippet(joined, anchor_span, max_len=118)

        candidates.append({
            "point_id": point["id"],
            "point_name": point["name"],
            "phase": point["phase"],
            "video_id": video_data["video_id"],
            "match_name": video_data["match_name"],
            "tournament": video_data["tournament"],
            "format": video_data["format"],
            "url": video_data["url"],
            "jump_url": f"https://www.youtube.com/watch?v={video_data['video_id']}&t={clip_start}s",
            "hit_sec": round(hit_start, 1),
            "comment_end_sec": round(comment_end, 1),
            "clip_start_sec": clip_start,
            "clip_end_sec": clip_end,
            "clip_duration_sec": clip_end - clip_start,
            "clip_range_label": f"{fmt_mmss(clip_start)}–{fmt_mmss(clip_end)}",
            "confidence_label": conf_label,
            "confidence_pct": conf_pct,
            "raw_score": round(raw_score, 2),
            "matched_keywords": {
                "primary": matched_primary,
                "synonyms": matched_syn,
                "context": matched_ctx,
                "analyst_cues": matched_analyst[:4],
            },
            "commentary_excerpt": snippet,
        })

    # 同一動画内で近接（35秒以内）するヒットを最もスコアの高い1件に統合
    candidates.sort(key=lambda x: (-x["raw_score"], x["hit_sec"]))
    deduped = []
    for cand in candidates:
        if any(abs(cand["hit_sec"] - kept["hit_sec"]) < 35 for kept in deduped):
            continue
        deduped.append(cand)
    return deduped


def deduplicate_across_videos(clips: list, max_per_point: int) -> list:
    """フルマッチとハイライトで同一解説シーンが重複した場合に整理し、上位N件を抽出する。"""
    # スコア順（同点ならフルマッチ優先）
    clips.sort(
        key=lambda x: (
            -x["raw_score"],
            0 if x["format"] == "full" else 1,
            x["video_id"],
            x["clip_start_sec"],
        )
    )
    kept = []
    for c in clips:
        is_dup = False
        for k in kept:
            # 同じ大会・カードで解説文が酷似している場合（フルマッチ vs ハイライト重複）
            if text_similarity(c["commentary_excerpt"], k["commentary_excerpt"]) >= 0.45:
                is_dup = True
                break
        if not is_dup:
            kept.append(c)
        if len(kept) >= max_per_point:
            break
    return kept


def generate_markdown_report(rules: dict, video_logs: list, clips_by_point: dict) -> str:
    total_ok = sum(1 for v in video_logs if v["status"] == "ok")
    total_skip = sum(1 for v in video_logs if v["status"] != "ok")
    total_clips = sum(len(v) for v in clips_by_point.values())

    lines = [
        "# 全日本U-12 解説付きアーカイブ 戦術シーン照合レポート（Step 3）",
        "",
        f"- **作成日時**：{datetime.now().strftime('%Y-%m-%d %H:%M')}",
        f"- **照合対象動画**：全 {len(video_logs)} 本（字幕取得成功：{total_ok} 本 ／ スキップ：{total_skip} 本）",
        f"- **抽出クリップ総数**：{total_clips} シーン（全 {len(rules['tactical_points'])} 戦術ポイント）",
        "- **解説ズレ補正ルール**：開始 ＝ 字幕ヒット時刻の **12秒前** ／ 終了 ＝ 解説終了の **5秒後**（最大30秒）",
        "",
        "---",
        "",
        "## 1. 戦術ポイント別 抽出件数サマリー",
        "",
        "| ID | 局面 | 戦術ポイント名 | 抽出数 | 最高一致度 |",
        "|---|---|---|---:|:---:|",
    ]

    for pt in rules["tactical_points"]:
        pid = pt["id"]
        plist = clips_by_point.get(pid, [])
        top_conf = f"{plist[0]['confidence_label']} ({plist[0]['confidence_pct']}%)" if plist else "該当なし"
        lines.append(f"| **{pid}** | {pt['phase']} | {pt['name']} | {len(plist)} 件 | {top_conf} |")

    lines.extend([
        "",
        "---",
        "",
        "## 2. 抽出シーン一覧（戦術ポイント別）",
        "",
    ])

    for pt in rules["tactical_points"]:
        pid = pt["id"]
        plist = clips_by_point.get(pid, [])
        src = pt["source_video"]
        lines.append(f"### {pid}. {pt['name']}（{pt['phase']}）")
        lines.append(
            f"- **小2合言葉**：「{pt['u8_slogan']}」"
        )
        lines.append(
            f"- **理論動画（お手本）**：[MAESTRO LESSONS #{src['step1_no']} ({src['start_label']}–{src['end_label']})]"
            f"(https://www.youtube.com/watch?v={src['video_id']}&t={src['start_sec']}s)"
        )
        lines.append("")

        if not plist:
            lines.append("> 今回の動画セットの字幕からは十分な一致度の解説シーンが見つかりませんでした。")
            lines.append("")
            continue

        lines.append("| # | 試合名 | 開始〜終了（尺） | ヒットした解説の要約 | 一致度 | 確認リンク |")
        lines.append("|---:|---|:---:|---|:---:|:---:|")
        for idx, c in enumerate(plist, 1):
            excerpt_escaped = c["commentary_excerpt"].replace("|", "｜")
            kw_tags = ", ".join(
                (c["matched_keywords"]["primary"] + c["matched_keywords"]["synonyms"])[:3]
            )
            summary_cell = f"「{excerpt_escaped}」<br><sub>ヒット語：{kw_tags}</sub>"
            range_cell = f"`{c['clip_range_label']}`<br>({c['clip_start_sec']}s–{c['clip_end_sec']}s / {c['clip_duration_sec']}秒)"
            conf_cell = f"{c['confidence_label']}<br>{c['confidence_pct']}%"
            link_cell = f"[▶ 再生]({c['jump_url']})"
            lines.append(
                f"| {idx} | {c['match_name']} | {range_cell} | {summary_cell} | {conf_cell} | {link_cell} |"
            )
        lines.append("")

    lines.extend([
        "---",
        "",
        "## 3. 字幕取得・スキップログ（全対象動画）",
        "",
        "| 状態 | 動画ID | 試合名 | 動画尺 | 字幕種別 | 発話文字数 | 備考・スキップ理由 |",
        "|:---:|---|---|---:|:---:|---:|---|",
    ])

    for v in video_logs:
        status_badge = "✅ 取得済" if v["status"] == "ok" else "⏭ スキップ"
        note = v["skip_reason"] if v["skip_reason"] else "プロ実況・解説字幕あり"
        lines.append(
            f"| {status_badge} | `{v['video_id']}` | {v['match_name']} | {fmt_mmss(v['length_sec'])} "
            f"| `{v['caption_type'] or '-'}` | {v['speech_chars']:,} | {note} |"
        )

    lines.append("")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description="JFATV全日本U-12 字幕照合ツール")
    parser.add_argument("--offline", action="store_true", help="キャッシュ済み字幕のみ使用")
    parser.add_argument("--refresh", action="store_true", help="全動画の字幕を再取得")
    parser.add_argument("--max-per-point", type=int, default=4, help="各戦術ポイントあたりの最大抽出件数")
    parser.add_argument("--points", type=str, default="", help="対象IDをカンマ区切りで指定 (例: T01,T07)")
    args = parser.parse_args()

    with open(RULES_PATH, "r", encoding="utf-8") as f:
        rules = json.load(f)
    with open(VIDEOS_PATH, "r", encoding="utf-8") as f:
        videos = json.load(f)

    if args.points.strip():
        allowed = {x.strip() for x in args.points.split(",") if x.strip()}
        rules["tactical_points"] = [p for p in rules["tactical_points"] if p["id"] in allowed]

    print(f"[1/3] 字幕データ準備中（対象 {len(videos)} 本）...")
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
        video_data_list = list(
            ex.map(
                lambda v: fetch_subtitles_for_video(v, force_refresh=args.refresh, offline=args.offline),
                videos,
            )
        )

    ok_count = sum(1 for v in video_data_list if v["status"] == "ok")
    print(f"      -> 成功: {ok_count} 本 / スキップ: {len(video_data_list) - ok_count} 本")

    print(f"[2/3] 戦術ルール照合中（対象 {len(rules['tactical_points'])} ポイント）...")
    clips_by_point = {}
    all_clips_flat = []

    for pt in rules["tactical_points"]:
        pid = pt["id"]
        raw_hits = []
        for vd in video_data_list:
            raw_hits.extend(match_point_in_video(pt, vd))
        best_clips = deduplicate_across_videos(raw_hits, max_per_point=args.max_per_point)
        clips_by_point[pid] = best_clips
        all_clips_flat.extend(best_clips)
        print(f"      -> {pid} ({pt['name'][:18]}...): 候補 {len(raw_hits):2d} 件 -> 厳選 {len(best_clips)} 件")

    video_logs = [
        {
            "video_id": v["video_id"],
            "url": v["url"],
            "tournament": v["tournament"],
            "match_name": v["match_name"],
            "format": v["format"],
            "youtube_title": v["youtube_title"],
            "length_sec": v["length_sec"],
            "status": v["status"],
            "caption_type": v["caption_type"],
            "segment_count": v["segment_count"],
            "speech_chars": v["speech_chars"],
            "skip_reason": v["skip_reason"],
        }
        for v in video_data_list
    ]

    output_payload = {
        "schema_version": "1.0",
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "offset_rule": {
            "lead_before_hit_sec": 12,
            "trail_after_comment_sec": 5,
            "max_clip_duration_sec": 30,
        },
        "processing_log": video_logs,
        "clips_by_point": clips_by_point,
        "all_clips": all_clips_flat,
    }

    with open(OUTPUT_JSON, "w", encoding="utf-8") as f:
        json.dump(output_payload, f, ensure_ascii=False, indent=2)

    report_md = generate_markdown_report(rules, video_logs, clips_by_point)
    with open(OUTPUT_MD, "w", encoding="utf-8") as f:
        f.write(report_md)

    print(f"[3/3] 出力完了:")
    print(f"      - {OUTPUT_JSON}")
    print(f"      - {OUTPUT_MD}")


if __name__ == "__main__":
    main()
