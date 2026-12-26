#!/usr/bin/env python3
"""
tactics_rules.json と matched_clips.json を組み込んで、
1ファイル完結型のテレビ投影用プレイヤー (tactics_study_player.html) を生成するスクリプト。
"""

import json
import math
import re
import struct
import zlib
from datetime import datetime
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
RULES_PATH = BASE_DIR / "tactics_rules.json"
CLIPS_PATH = BASE_DIR / "matched_clips.json"
OUTPUT_HTML = BASE_DIR / "tactics_study_player.html"
OUTPUT_INDEX = BASE_DIR / "index.html"
OUTPUT_ICON = BASE_DIR / "apple-touch-icon.png"
OUTPUT_MANIFEST = BASE_DIR / "manifest.json"

# 自動字幕の典型的な誤認識をテレビ表示用に読みやすく整える辞書（元の抜粋も保持）
ASR_CLEANUP = [
    ("サガントスアンダー12", "サガン鳥栖U-12"),
    ("サガンタスアンダー12", "サガン鳥栖U-12"),
    ("サガンタスアンダー", "サガン鳥栖U-12"),
    ("サガントスアンダー", "サガン鳥栖U-12"),
    ("サガントスU12", "サガン鳥栖U-12"),
    ("サガントス", "サガン鳥栖"),
    ("サガンタス", "サガン鳥栖"),
    ("ソレソ熊本", "ソレッソ熊本"),
    ("ソレスと熊本", "ソレッソ熊本"),
    ("そ熊本", "ソレッソ熊本"),
    ("トリアネードロ町田", "FCトリアネーロ町田"),
    ("トリアネード町田", "FCトリアネーロ町田"),
    ("トリアネロ町田先生です", "FCトリアネーロ町田先制です"),
    ("トリアネロ", "トリアネーロ"),
    ("レジスターFC", "レジスタFC"),
    ("レジスター", "レジスタ"),
    ("ディフェンス内すっかりコントロール", "ディフェンスラインしっかりコントロール"),
    ("フェンスラインの間", "ディフェンスラインの間"),
    ("ファーストクリーナーともねセカンドアクションにつれてますし", "ファーストクリアの後もね、セカンドアクションにつなげていますし"),
    ("縦入れてワツ3人絡み", "縦に入れてワンツー、3人絡み"),
    ("ダイレクトで裏え", "ダイレクトで裏へ"),
    ("10番が足です", "10番が網代（あじろ）です"),
    ("左サイドから足中に入って", "左サイドから網代が中に入って"),
    ("フリーでアロに持たせると", "フリーで網代に持たせると"),
    ("10番の足は現在この位置", "10番の網代は現在この位置"),
    ("11番のや中央には", "11番の選手、中央には"),
    ("やのシュートカットイン", "シュート！カットイン"),
    ("いや君の持ち方うまい", "いや、ボールの持ち方がうまい"),
    ("竹引き込み方ね", "引き込み方ね"),
    ("姑に切り替える", "シュートに切り替える"),
    ("最高激辛ディフェンスへの切り替え", "攻撃からディフェンスへの切り替え"),
    ("受信があるってこと", "自信があるってこと"),
    ("高い血を取ります", "高い位置を取ります"),
    ("相前半の5分", "前半5分"),
    ("とりバみたいな守備", "鳥かご（バラバラ）みたいな守備"),
    ("取りに行ってる糸が", "取りに行ってる意図が"),
    ("ネ色", "選手"),
]

# テレビ表示用に「解説者が褒めた・指摘したポイント」を小学生＆コーチ向けに簡潔化
CURATED_PRAISE = {
    ("T01", "1srti9TNhF4", 1361): "相手がボール側に寄るので、キープした後に空いている逆サイドへ展開する狙いがGOOD！",
    ("T01", "6KClWe3WUQs", 1187): "あえて相手を引き寄せてスペースを空け、中へ入ってから逆サイドへ展開する賢いプレー！",
    ("T01", "1srti9TNhF4", 1502): "冷静にボールを持ち直し、縦のスペースを見ながら逆サイドへ大きく展開！",
    ("T01", "1srti9TNhF4", 1656): "味方とのコンビネーションから一気に逆サイドへ展開して攻撃を広げるプレー！",
    ("T02", "6KClWe3WUQs", 3114): "試合終盤でも足元ミスなし！相手を外す「ボールの引き込み方・トラップ」を解説が絶賛！",
    ("T02", "6KClWe3WUQs", 473): "速いプレッシャーと狭いピッチでも、タッチが伸びずに奪われないトラップ調整が見事！",
    ("T02", "9DfVVZ1zNrs", 58): "寄せられても見事なターンで一気に入れ替わり、そのままシュートまで持ち込む突破！",
    ("T02", "6KClWe3WUQs", 1314): "厳しい対人プレッシャーの中でも落ち着いて前を向くファーストタッチ！",
    ("T03", "Dpd0bICWadY", 1089): "「持ち方がうまい！」外から中へのカットイン＋スピードアップでシュートまで完結！",
    ("T03", "1srti9TNhF4", 752): "サイドから内側にカットインして中央の選手を使い、チャンスを生み出す運び方！",
    ("T03", "1srti9TNhF4", 1281): "サイドで高い位置を取り、縦を警戒されたところから中へカットインして攻撃を加速！",
    ("T03", "6KClWe3WUQs", 2946): "うまい背負い方から相手をかわし、空いた内側へ持ち出す勇気ある判断！",
    ("T04", "1srti9TNhF4", 1522): "両サイドバックが積極的に上がり、サイドからのワンツー・コンビネーションで崩す狙い！",
    ("T04", "uclej78Doos", 188): "3人が連動して絡み、ダイレクトパスで相手の裏へ一気に抜け出す見事な先制点！",
    ("T04", "6KClWe3WUQs", 1592): "丁寧なコントロールから縦の味方に当てて狭いエリアを崩すコンビネーション！",
    ("T04", "Dpd0bICWadY", 576): "サイドにボールが入ってから縦に当ててワンツー、3人連動で中央を鮮やかに突破！",
    ("T05", "Dpd0bICWadY", 1145): "いい距離感で空いている選手を作り、10番がディフェンスラインの「間」に顔を出して受ける！",
    ("T05", "6KClWe3WUQs", 1596): "【反面教師にも】2人で挟まれると奪われやすい！だからこそ2人の間に顔を出す味方が大事！",
    ("T05", "Dpd0bICWadY", 719): "2枚のプレスをうまくかわし、ダイレクトパスで味方へつないで一気に局面を打開！",
    ("T05", "Dpd0bICWadY", 1882): "高い位置に顔を出した味方へ、迷わず通した素晴らしいダイレクトパスが得点に直結！",
    ("T06", "6KClWe3WUQs", 1492): "慌てずにゆっくり後ろから繋ぎ直し、強弱をつけて一気に逆サイド突破へつなげる組み立て！",
    ("T06", "Dpd0bICWadY", 685): "前が固められたら無理せず「やり直し・組み立て」を選び、広く展開してシュートまで！",
    ("T06", "6KClWe3WUQs", 1599): "2人に囲まれて詰まったあと、焦らず後ろから作り直してリズムを整える判断！",
    ("T06", "6KClWe3WUQs", 936): "最終ラインから落ち着いて組み立てる場所を自分で判断して選べるのが大きな強み！",
    ("T07", "6KClWe3WUQs", 1104): "4番を中心にディフェンスラインをしっかりコントロールして、見事にオフサイドを奪取！",
    ("T07", "6KClWe3WUQs", 1900): "最終ラインで「ラインの高さ」と「相手の位置」の両方を見ながら見事にコントロール！",
    ("T07", "Dpd0bICWadY", 411): "思い切って大きくクリアし、自分たちの守備エリアをグッと押し上げる重要性を解説が強調！",
    ("T07", "1srti9TNhF4", 818): "守りに転じた瞬間、ベンチからも「戻れ、ラインを上げろ！」と声がかかる徹底したライン意識！",
    ("T08", "6KClWe3WUQs", 862): "相手の仕掛けに対して、常にディフェンスラインと背後を気にしながら冷静に対応する守備！",
    ("T08", "6KClWe3WUQs", 3167): "裏へ通されそうなピンチにも、味方が素早くカバーに入ってシュートを防ぐ粘り強い対応！",
    ("T08", "6KClWe3WUQs", 1765): "「フリーで前を向かせると一気にチャンスを作られる」──だからこそ寄せの有無の確認が重要！",
    ("T08", "Dpd0bICWadY", 262): "相手が背後を狙って走ってくるシーン！フリーにさせない・背後をケアする意識が大切！",
    ("T09", "Dpd0bICWadY", 410): "ピンチで思い切って大きくクリアし、全員でエリアを引き上げる切り替えの重要性を解説！",
    ("T09", "9qT2fFRbp8Y", 1202): "攻撃から守備への切り替えが圧倒的に速く、相手に余裕を与えない全国トップのプレス！",
    ("T09", "1srti9TNhF4", 1557): "ファーストクリアで終わらず、そのまま次のセカンドアクションへ素早くつなげる連動！",
    ("T09", "6KClWe3WUQs", 530): "1人だけのバラバラな守備ではなく、全員が連動して最前線からボールを奪いに行くプレス！",
    ("T10", "6KClWe3WUQs", 2602): "「自分で判断してポジションを取り直し、相手を見てプレーを変えられる」とプロ解説が大絶賛！",
    ("T10", "1srti9TNhF4", 1882): "「ボールをもらう前ずっとチラチラ全体を見ている！」──お手本通りの事前認知！",
    ("T10", "9qT2fFRbp8Y", 2324): "トラップだけで精一杯にならず、周りを見渡して次のプレーへ切り替える頭の速さがすごい！",
    ("T10", "9qT2fFRbp8Y", 1662): "ボールを受ける前にしっかり周りを見て状況確認する姿が、プロ選手のように落ち着いている！",
}


# コーチ評価マーク（目印：〇＝ハマっている / △＝部分的に使える）
COACH_MARKS = {
    ("T01", 2): "〇",
    ("T01", 4): "△",
    ("T02", 1): "△",
    ("T02", 3): "△",
    ("T03", 3): "△",
    ("T04", 1): "〇",
    ("T05", 3): "△",
    ("T06", 1): "△",
}


def clean_asr_text(text: str) -> str:
    out = text
    for bad, good in ASR_CLEANUP:
        out = out.replace(bad, good)
    out = re.sub(r"\s+", " ", out).strip()
    return out


def build_embedded_data():
    rules = json.loads(RULES_PATH.read_text(encoding="utf-8"))
    matched = json.loads(CLIPS_PATH.read_text(encoding="utf-8"))

    points = []
    for pt in rules["tactical_points"]:
        pid = pt["id"]
        src = pt["source_video"]
        clips_raw = matched.get("clips_by_point", {}).get(pid, [])
        examples = []
        for idx, c in enumerate(clips_raw, 1):
            key = (pid, c["video_id"], c["clip_start_sec"])
            cleaned_excerpt = clean_asr_text(c["commentary_excerpt"])
            praise = CURATED_PRAISE.get(key, f"解説ポイント：{cleaned_excerpt}")
            examples.append({
                "clip_uid": f"{pid}_ex_{idx}",
                "rank": idx,
                "coach_mark": COACH_MARKS.get((pid, idx), ""),
                "video_id": c["video_id"],
                "match_name": c["match_name"],
                "tournament": c["tournament"],
                "format": c["format"],
                "start_sec": int(c["clip_start_sec"]),
                "end_sec": int(c["clip_end_sec"]),
                "hit_sec": c["hit_sec"],
                "confidence_label": c["confidence_label"],
                "confidence_pct": c["confidence_pct"],
                "praise_point": praise,
                "commentary_excerpt": cleaned_excerpt,
                "matched_keywords": (c["matched_keywords"]["primary"] + c["matched_keywords"]["synonyms"])[:4],
            })

        bonus_clips = []
        if "ng_clip" in src:
            bonus_clips.append({
                "type": "ng",
                "label": "⚠ よくあるNG例を見る",
                "video_id": src["video_id"],
                "start_sec": int(src["ng_clip"]["start_sec"]),
                "end_sec": int(src["ng_clip"]["end_sec"]),
            })
        if "quiz_clip" in src:
            bonus_clips.append({
                "type": "quiz",
                "label": "❓ クイズを見る",
                "video_id": src["video_id"],
                "start_sec": int(src["quiz_clip"]["start_sec"]),
                "end_sec": int(src["quiz_clip"]["end_sec"]),
            })

        points.append({
            "id": pid,
            "phase": pt["phase"],
            "name": pt["name"],
            "purpose": pt["purpose"],
            "actions": pt["actions_and_conditions"],
            "common_ng": pt["common_ng"],
            "u8_slogan": pt["u8_slogan"],
            "video_slogan": pt["video_slogan"],
            "theory": {
                "step1_no": src["step1_no"],
                "video_id": src["video_id"],
                "title": f"MAESTRO LESSONS 動画#{src['step1_no']}",
                "start_sec": int(src["start_sec"]),
                "end_sec": int(src["end_sec"]),
            },
            "bonus_clips": bonus_clips,
            "examples": examples,
        })

    return {
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "title": "U-8 サッカー戦術 理論×実例 比較プレイヤー",
        "source_channel": rules["source_channel"]["name"],
        "points": points,
    }


HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="ja">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0, viewport-fit=cover" />
  <meta name="apple-mobile-web-app-capable" content="yes" />
  <meta name="apple-mobile-web-app-status-bar-style" content="black-translucent" />
  <meta name="apple-mobile-web-app-title" content="U-8戦術" />
  <meta name="theme-color" content="#070d19" />
  <link rel="apple-touch-icon" sizes="180x180" href="apple-touch-icon.png" />
  <link rel="manifest" href="manifest.json" />
  <title>U-8 サッカー戦術 理論×実例 比較プレイヤー</title>
  <style>
    :root {
      --bg-base: #070d19;
      --bg-panel: #10192b;
      --bg-card: #162238;
      --bg-card-hover: #1d2d4a;
      --border: #263654;
      --text-main: #f8fafc;
      --text-sub: #cbd5e1;
      --text-muted: #94a3b8;
      --accent-green: #22c55e;
      --accent-green-dark: #15803d;
      --accent-amber: #fbbf24;
      --accent-blue: #38bdf8;
      --accent-rose: #fb7185;
      --accent-purple: #a78bfa;
      --radius: 14px;
      --shadow: 0 10px 30px rgba(0, 0, 0, 0.45);
    }

    * { box-sizing: border-box; margin: 0; padding: 0; }

    html, body {
      background: var(--bg-base);
      color: var(--text-main);
      font-family: "Hiragino Kaku Gothic ProN", "Yu Gothic UI", "Meiryo", system-ui, -apple-system, sans-serif;
      line-height: 1.5;
      min-height: 100vh;
    }

    button {
      font-family: inherit;
      cursor: pointer;
      border: none;
      color: inherit;
      transition: transform 0.1s ease, background 0.15s ease, border-color 0.15s ease, opacity 0.15s ease;
    }
    button:active { transform: scale(0.97); }
    button:disabled { opacity: 0.45; cursor: not-allowed; }

    /* File protocol warning */
    .file-warning {
      display: none;
      background: #7c2d12;
      color: #ffedd5;
      border-bottom: 2px solid #f97316;
      padding: 12px 20px;
      font-size: 0.95rem;
      text-align: center;
    }
    .file-warning code {
      background: rgba(0,0,0,0.35);
      padding: 2px 6px;
      border-radius: 5px;
      color: #fde68a;
    }

    /* Top Header */
    .topbar {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 10px;
      padding: max(12px, env(safe-area-inset-top)) max(20px, env(safe-area-inset-right)) 12px max(20px, env(safe-area-inset-left));
      background: linear-gradient(90deg, #0d1629 0%, #111f38 100%);
      border-bottom: 1px solid var(--border);
      position: sticky;
      top: 0;
      z-index: 40;
    }
    .brand {
      display: flex;
      align-items: center;
      gap: 10px;
    }
    .brand-icon {
      width: 38px;
      height: 38px;
      border-radius: 10px;
      background: linear-gradient(135deg, var(--accent-green), #0ea5e9);
      display: grid;
      place-items: center;
      font-size: 1.35rem;
      font-weight: 800;
      box-shadow: 0 4px 12px rgba(34, 197, 94, 0.35);
    }
    .brand h1 {
      font-size: clamp(1rem, 1.8vw, 1.25rem);
      font-weight: 800;
      letter-spacing: 0.02em;
    }
    .brand-sub {
      font-size: 0.78rem;
      color: var(--text-muted);
    }
    .top-actions {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 8px;
    }

    .btn {
      display: inline-flex;
      align-items: center;
      justify-content: center;
      gap: 6px;
      padding: 8px 14px;
      border-radius: 10px;
      font-size: 0.9rem;
      font-weight: 700;
      background: var(--bg-card);
      border: 1px solid var(--border);
      color: var(--text-main);
    }
    .btn:hover { background: var(--bg-card-hover); border-color: #3b527c; }
    .btn-primary {
      background: linear-gradient(135deg, #16a34a, #22c55e);
      border-color: #4ade80;
      color: #052e16;
    }
    .btn-primary:hover { filter: brightness(1.08); }
    .btn-blue {
      background: #0c4a6e;
      border-color: #38bdf8;
      color: #e0f2fe;
    }
    .btn-blue:hover { background: #075985; }
    .btn-amber {
      background: #78350f;
      border-color: #fbbf24;
      color: #fef3c7;
    }
    .btn-amber:hover { background: #92400e; }
    .btn-active {
      background: var(--accent-amber) !important;
      color: #1c1917 !important;
      border-color: #fde68a !important;
    }
    .btn-sm { padding: 6px 10px; font-size: 0.82rem; border-radius: 8px; }
    .ex-pills {
      display: inline-flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 4px;
      background: #0b1220;
      padding: 3px;
      border-radius: 10px;
      border: 1px solid var(--border);
    }
    .ex-pill {
      padding: 5px 10px;
      border-radius: 7px;
      font-size: 0.82rem;
      font-weight: 800;
      background: transparent;
      color: var(--text-sub);
    }
    .ex-pill:hover {
      background: var(--bg-card-hover);
      color: #fff;
    }
    .ex-pill.active {
      background: var(--accent-green);
      color: #052e16;
    }
    .ex-pill.mark-maru {
      border: 1px solid #4ade80;
      color: #86efac;
    }
    .ex-pill.mark-sankaku {
      border: 1px solid #fbbf24;
      color: #fde68a;
    }
    .ex-pill.active.mark-maru,
    .ex-pill.active.mark-sankaku {
      color: #052e16;
    }
    .mark-badge {
      display: inline-flex;
      align-items: center;
      justify-content: center;
      font-weight: 900;
      font-size: 0.78rem;
      padding: 1px 7px;
      border-radius: 999px;
      margin-left: 4px;
    }
    .mark-badge-maru {
      background: rgba(34, 197, 94, 0.25);
      color: #4ade80;
      border: 1px solid #4ade80;
    }
    .mark-badge-sankaku {
      background: rgba(251, 191, 36, 0.22);
      color: #fbbf24;
      border: 1px solid #fbbf24;
    }
    .example-btn.has-maru {
      border-color: rgba(74, 222, 128, 0.55);
    }
    .example-btn.has-sankaku {
      border-color: rgba(251, 191, 36, 0.45);
    }
    .example-btn.active {
      border-color: var(--accent-green);
      background: #132c28;
    }

    /* Main Workspace Grid */
    .layout {
      display: grid;
      grid-template-columns: 340px minmax(0, 1fr);
      gap: 18px;
      max-width: 1680px;
      margin: 0 auto;
      padding: 16px 20px 32px;
      align-items: start;
    }

    /* Sidebar: Tactical Points List */
    .sidebar {
      background: var(--bg-panel);
      border: 1px solid var(--border);
      border-radius: var(--radius);
      padding: 14px;
      display: flex;
      flex-direction: column;
      gap: 12px;
      max-height: calc(100vh - 96px);
      position: sticky;
      top: 76px;
      overflow: hidden;
    }
    .phase-filters {
      display: flex;
      flex-wrap: wrap;
      gap: 6px;
    }
    .phase-chip {
      padding: 5px 10px;
      border-radius: 999px;
      font-size: 0.78rem;
      font-weight: 700;
      background: var(--bg-card);
      border: 1px solid var(--border);
      color: var(--text-sub);
    }
    .phase-chip.active {
      background: var(--accent-blue);
      color: #082f49;
      border-color: #7dd3fc;
    }
    .point-list {
      overflow-y: auto;
      display: flex;
      flex-direction: column;
      gap: 8px;
      padding-right: 4px;
    }
    .point-list::-webkit-scrollbar { width: 6px; }
    .point-list::-webkit-scrollbar-thumb { background: #334155; border-radius: 4px; }

    .point-card {
      text-align: left;
      width: 100%;
      padding: 12px;
      border-radius: 12px;
      background: var(--bg-card);
      border: 2px solid transparent;
      display: flex;
      flex-direction: column;
      gap: 5px;
    }
    .point-card:hover {
      background: var(--bg-card-hover);
      border-color: #3b527c;
    }
    .point-card.active {
      background: #172a46;
      border-color: var(--accent-green);
      box-shadow: 0 0 0 1px rgba(34, 197, 94, 0.35);
    }
    .card-head {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 6px;
    }
    .card-id {
      font-size: 0.75rem;
      font-weight: 800;
      padding: 2px 7px;
      border-radius: 6px;
      background: #1e3a5f;
      color: var(--accent-blue);
    }
    .phase-badge {
      font-size: 0.72rem;
      font-weight: 700;
      padding: 2px 7px;
      border-radius: 999px;
    }
    .phase-攻撃 { background: rgba(34, 197, 94, 0.18); color: #86efac; }
    .phase-守備 { background: rgba(56, 189, 248, 0.18); color: #7dd3fc; }
    .phase-攻守の切り替え { background: rgba(251, 191, 36, 0.2); color: #fde68a; }
    .phase-個人技術 { background: rgba(167, 139, 250, 0.2); color: #ddd6fe; }

    .card-title {
      font-size: 0.92rem;
      font-weight: 800;
      color: var(--text-main);
      line-height: 1.35;
    }
    .card-slogan {
      font-size: 0.8rem;
      color: var(--accent-amber);
      font-weight: 700;
    }
    .card-meta {
      font-size: 0.74rem;
      color: var(--text-muted);
      display: flex;
      justify-content: space-between;
    }

    /* Main Stage */
    .stage {
      display: flex;
      flex-direction: column;
      gap: 14px;
      min-width: 0;
    }

    /* Active Point Banner */
    .stage-header {
      background: var(--bg-panel);
      border: 1px solid var(--border);
      border-radius: var(--radius);
      padding: 12px 16px;
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 10px;
    }
    .stage-title-wrap {
      display: flex;
      align-items: center;
      gap: 10px;
      flex-wrap: wrap;
    }
    .stage-title {
      font-size: clamp(1.05rem, 1.8vw, 1.35rem);
      font-weight: 800;
    }
    .step-indicator {
      display: inline-flex;
      align-items: center;
      gap: 6px;
      padding: 6px 12px;
      border-radius: 999px;
      font-size: 0.88rem;
      font-weight: 800;
      letter-spacing: 0.02em;
    }
    .step-theory {
      background: rgba(56, 189, 248, 0.2);
      color: #7dd3fc;
      border: 1px solid #38bdf8;
    }
    .step-example {
      background: rgba(34, 197, 94, 0.22);
      color: #86efac;
      border: 1px solid #22c55e;
    }
    .step-bonus {
      background: rgba(251, 113, 133, 0.2);
      color: #fecdd3;
      border: 1px solid #fb7185;
    }
    .step-idle {
      background: var(--bg-card);
      color: var(--text-sub);
      border: 1px solid var(--border);
    }

    /* 16:9 Player Wrapper */
    .video-shell {
      position: relative;
      width: 100%;
      aspect-ratio: 16 / 9;
      background: #000;
      border-radius: var(--radius);
      overflow: hidden;
      border: 2px solid var(--border);
      box-shadow: var(--shadow);
    }
    .video-shell.playing-theory { border-color: var(--accent-blue); }
    .video-shell.playing-example { border-color: var(--accent-green); }

    #yt-player {
      position: absolute;
      inset: 0;
      width: 100%;
      height: 100%;
    }

    /* Overlay for transition / completion / start prompt */
    .player-overlay {
      position: absolute;
      inset: 0;
      background: rgba(7, 13, 25, 0.86);
      backdrop-filter: blur(4px);
      display: none;
      flex-direction: column;
      align-items: center;
      justify-content: center;
      text-align: center;
      padding: 24px;
      gap: 14px;
      z-index: 15;
    }
    .player-overlay.visible { display: flex; }
    .overlay-badge {
      padding: 6px 16px;
      border-radius: 999px;
      font-size: 1rem;
      font-weight: 800;
      background: var(--accent-green);
      color: #052e16;
    }
    .overlay-title {
      font-size: clamp(1.3rem, 3vw, 2.2rem);
      font-weight: 900;
      color: #fff;
      max-width: 90%;
    }
    .overlay-sub {
      font-size: clamp(0.95rem, 1.8vw, 1.3rem);
      color: var(--accent-amber);
      font-weight: 700;
      max-width: 85%;
    }
    .overlay-actions {
      display: flex;
      flex-wrap: wrap;
      justify-content: center;
      gap: 10px;
      margin-top: 6px;
    }

    /* Clip Progress Bar */
    .clip-progress-wrap {
      background: var(--bg-panel);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 10px 14px;
      display: flex;
      flex-direction: column;
      gap: 8px;
    }
    .progress-top {
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      align-items: center;
      gap: 8px;
      font-size: 0.86rem;
      color: var(--text-sub);
    }
    .progress-track {
      width: 100%;
      height: 10px;
      border-radius: 999px;
      background: #1e293b;
      overflow: hidden;
    }
    .progress-fill {
      height: 100%;
      width: 0%;
      background: linear-gradient(90deg, var(--accent-blue), var(--accent-green));
      transition: width 0.2s linear;
    }

    /* Playback Control Bar */
    .controls-bar {
      background: var(--bg-panel);
      border: 1px solid var(--border);
      border-radius: var(--radius);
      padding: 12px 14px;
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 10px;
    }
    .ctrl-group {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 8px;
    }

    /* Giant TV Caption Card (U-8 Slogan + Commentator Highlight) */
    .tv-caption-box {
      background: linear-gradient(135deg, #0f1f3a 0%, #111c30 60%, #0d211c 100%);
      border: 2px solid #2b4470;
      border-radius: var(--radius);
      padding: 18px 22px;
      box-shadow: var(--shadow);
      display: flex;
      flex-direction: column;
      gap: 12px;
    }
    .slogan-row {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 12px;
    }
    .slogan-tag {
      background: var(--accent-amber);
      color: #1c1917;
      font-weight: 900;
      font-size: 0.92rem;
      padding: 5px 12px;
      border-radius: 8px;
      white-space: nowrap;
    }
    .slogan-text {
      font-size: clamp(1.55rem, 3.1vw, 2.7rem);
      font-weight: 900;
      color: #fef08a;
      letter-spacing: 0.03em;
      line-height: 1.25;
      text-shadow: 0 2px 10px rgba(0, 0, 0, 0.55);
    }
    .praise-row {
      display: flex;
      flex-direction: column;
      gap: 6px;
      padding-top: 10px;
      border-top: 1px solid rgba(148, 163, 184, 0.25);
    }
    .praise-header {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 8px;
    }
    .praise-tag {
      background: rgba(34, 197, 94, 0.22);
      color: #86efac;
      border: 1px solid rgba(34, 197, 94, 0.5);
      font-weight: 800;
      font-size: 0.85rem;
      padding: 3px 10px;
      border-radius: 999px;
    }
    .match-label {
      font-size: 0.9rem;
      color: var(--accent-blue);
      font-weight: 700;
    }
    .praise-text {
      font-size: clamp(1.1rem, 2vw, 1.55rem);
      font-weight: 800;
      color: #ffffff;
      line-height: 1.45;
    }
    .excerpt-sub {
      font-size: 0.88rem;
      color: var(--text-muted);
    }

    /* Example Selector Strip */
    .example-strip {
      background: var(--bg-panel);
      border: 1px solid var(--border);
      border-radius: var(--radius);
      padding: 12px 14px;
      display: flex;
      flex-direction: column;
      gap: 8px;
    }
    .strip-title {
      font-size: 0.86rem;
      font-weight: 800;
      color: var(--text-sub);
      display: flex;
      justify-content: space-between;
      align-items: center;
      flex-wrap: wrap;
      gap: 8px;
    }
    .example-tabs {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(210px, 1fr));
      gap: 8px;
    }
    .example-btn {
      text-align: left;
      padding: 10px 12px;
      border-radius: 10px;
      background: var(--bg-card);
      border: 2px solid var(--border);
      display: flex;
      flex-direction: column;
      gap: 3px;
    }
    .example-btn:hover { background: var(--bg-card-hover); }
    .example-btn.active {
      border-color: var(--accent-green);
      background: #132c28;
    }
    .ex-top {
      display: flex;
      justify-content: space-between;
      font-size: 0.78rem;
      font-weight: 800;
      color: var(--accent-green);
    }
    .ex-match {
      font-size: 0.82rem;
      font-weight: 700;
      color: var(--text-main);
    }
    .ex-time {
      font-size: 0.76rem;
      color: var(--text-muted);
    }

    /* Coach Note & NG info */
    .tactics-detail {
      background: var(--bg-panel);
      border: 1px solid var(--border);
      border-radius: var(--radius);
      padding: 14px 16px;
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(260px, 1fr));
      gap: 14px;
    }
    .detail-col h3 {
      font-size: 0.86rem;
      color: var(--accent-blue);
      margin-bottom: 6px;
    }
    .detail-col ul {
      padding-left: 18px;
      font-size: 0.88rem;
      color: var(--text-sub);
    }
    .detail-col p {
      font-size: 0.88rem;
      color: var(--text-sub);
    }

    /* Coach Edit Mode Panel */
    .coach-panel {
      display: none;
      background: #141827;
      border: 2px solid var(--accent-amber);
      border-radius: var(--radius);
      padding: 16px;
      flex-direction: column;
      gap: 14px;
    }
    .coach-panel.visible { display: flex; }
    .coach-header {
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      align-items: center;
      gap: 10px;
      border-bottom: 1px solid var(--border);
      padding-bottom: 10px;
    }
    .coach-header h2 {
      font-size: 1rem;
      color: var(--accent-amber);
    }
    .save-status {
      font-size: 0.8rem;
      color: #86efac;
      font-weight: 700;
    }
    .edit-grid {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(300px, 1fr));
      gap: 14px;
    }
    .edit-card {
      background: var(--bg-card);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 12px;
      display: flex;
      flex-direction: column;
      gap: 10px;
    }
    .edit-card h3 {
      font-size: 0.92rem;
      display: flex;
      justify-content: space-between;
      align-items: center;
    }
    .nudge-row {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 6px;
    }
    .nudge-label {
      width: 66px;
      font-size: 0.82rem;
      font-weight: 700;
      color: var(--text-sub);
    }
    .time-pill {
      min-width: 82px;
      text-align: center;
      padding: 5px 8px;
      border-radius: 8px;
      background: #0b1220;
      border: 1px solid var(--border);
      font-family: ui-monospace, Consolas, monospace;
      font-size: 0.88rem;
      font-weight: 800;
      color: var(--accent-amber);
    }
    .edit-inputs {
      display: grid;
      grid-template-columns: 1fr;
      gap: 8px;
    }
    .edit-inputs label {
      font-size: 0.8rem;
      color: var(--text-sub);
      display: flex;
      flex-direction: column;
      gap: 4px;
    }
    .edit-inputs input, .edit-inputs textarea {
      width: 100%;
      background: #0b1220;
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 8px 10px;
      color: var(--text-main);
      font-family: inherit;
      font-size: 0.9rem;
    }
    .edit-inputs textarea { resize: vertical; min-height: 54px; }
    .coach-footer {
      display: flex;
      flex-wrap: wrap;
      gap: 8px;
      justify-content: space-between;
      align-items: center;
      padding-top: 8px;
      border-top: 1px solid var(--border);
    }

    /* Projection / Theater Mode (上映モード) */
    body.theater-mode .sidebar,
    body.theater-mode .example-strip,
    body.theater-mode .tactics-detail,
    body.theater-mode .coach-panel,
    body.theater-mode .brand-sub,
    body.theater-mode .hide-in-theater {
      display: none !important;
    }
    body.theater-mode .layout {
      grid-template-columns: 1fr;
      max-width: 1280px;
      padding: 8px 16px 14px;
    }
    body.theater-mode .stage {
      gap: 10px;
    }
    body.theater-mode .stage-header {
      padding: 8px 14px;
    }
    body.theater-mode .topbar {
      padding: 8px 16px;
    }
    body.theater-mode .video-shell {
      width: min(100%, calc(56vh * 16 / 9));
      max-height: 56vh;
      margin: 0 auto;
    }
    body.theater-mode .clip-progress-wrap {
      padding: 7px 12px;
    }
    body.theater-mode .controls-bar {
      padding: 8px 12px;
    }
    body.theater-mode .tv-caption-box {
      padding: 14px 22px;
      gap: 8px;
      border-width: 3px;
      border-color: var(--accent-amber);
    }
    body.theater-mode .slogan-text {
      font-size: clamp(1.7rem, 3.4vw, 2.8rem);
    }
    body.theater-mode .praise-text {
      font-size: clamp(1.15rem, 2.1vw, 1.65rem);
    }
    .theater-nav {
      display: none;
      gap: 8px;
      align-items: center;
    }
    body.theater-mode .theater-nav {
      display: inline-flex;
    }

    /* iPhone Landscape + HDMI TV Broadcast Mode (横向き上映モード) */
    .landscape-mini-nav {
      display: none;
    }
    @media (orientation: landscape) and (max-height: 540px) {
      body.theater-mode {
        overflow: hidden;
      }
      body.theater-mode .topbar,
      body.theater-mode .stage-header,
      body.theater-mode .clip-progress-wrap {
        display: none !important;
      }
      body.theater-mode .layout {
        max-width: 100%;
        height: 100dvh;
        padding: 6px max(10px, env(safe-area-inset-right)) 6px max(10px, env(safe-area-inset-left));
        display: block;
      }
      body.theater-mode .stage {
        display: grid;
        grid-template-columns: minmax(0, 1.55fr) minmax(240px, 1fr);
        grid-template-rows: minmax(0, 1fr) auto;
        grid-template-areas:
          "video caption"
          "controls caption";
        gap: 8px 12px;
        height: 100%;
        align-items: stretch;
      }
      body.theater-mode .video-shell {
        grid-area: video;
        width: min(100%, calc((100dvh - 96px) * 16 / 9));
        max-height: 100%;
        align-self: center;
        justify-self: center;
      }
      body.theater-mode .controls-bar {
        grid-area: controls;
        padding: 5px 8px;
        gap: 6px;
        justify-content: center;
      }
      body.theater-mode .controls-bar .btn {
        padding: 5px 8px;
        font-size: 0.76rem;
      }
      body.theater-mode .ex-pill {
        padding: 4px 7px;
        font-size: 0.74rem;
      }
      body.theater-mode .tv-caption-box {
        grid-area: caption;
        height: 100%;
        overflow-y: auto;
        padding: 10px 14px;
        gap: 8px;
        justify-content: flex-start;
      }
      body.theater-mode .landscape-mini-nav {
        display: flex;
        align-items: center;
        justify-content: space-between;
        gap: 6px;
        padding-bottom: 6px;
        border-bottom: 1px solid rgba(148, 163, 184, 0.25);
      }
      body.theater-mode .slogan-tag {
        font-size: 0.76rem;
        padding: 3px 8px;
      }
      body.theater-mode .slogan-text {
        font-size: clamp(1.2rem, 2.7vw, 1.85rem);
      }
      body.theater-mode .praise-text {
        font-size: clamp(0.92rem, 1.7vw, 1.2rem);
      }
    }

    /* Responsive Breakpoints */
    @media (max-width: 980px) {
      .layout {
        grid-template-columns: 1fr;
        padding: 12px;
      }
      .sidebar {
        position: static;
        max-height: none;
      }
      .point-list {
        display: grid;
        grid-template-columns: repeat(auto-fill, minmax(230px, 1fr));
        max-height: 290px;
      }
    }
    @media (max-width: 600px) {
      .topbar { padding: 10px 12px; }
      .btn { padding: 7px 10px; font-size: 0.82rem; }
      .tv-caption-box { padding: 14px; }
      .point-list { grid-template-columns: 1fr; max-height: 240px; }
    }
  </style>
</head>
<body>
  <div id="file-warning" class="file-warning">
    ⚠ ローカルファイル（<code>file://</code>）で直接開くとYouTubeの埋め込み再生がブロックされる場合があります。
    同梱の <code>start_player.bat</code> を実行するか、<code>python -m http.server 8000</code> で起動して
    <code>http://localhost:8000/tactics_study_player.html</code> から開いてください。
  </div>

  <header class="topbar">
    <div class="brand">
      <div class="brand-icon">⚽</div>
      <div>
        <h1>U-8 サッカー戦術 理論×実例プレイヤー</h1>
        <div class="brand-sub">MAESTRO LESSONS（理論） × JFATV 全日本U-12（実例）</div>
      </div>
    </div>

    <div class="top-actions">
      <div class="theater-nav">
        <button class="btn btn-sm" id="btn-prev-point" title="前の戦術 (←)">◀ 前の戦術</button>
        <button class="btn btn-sm" id="btn-next-point" title="次の戦術 (→)">次の戦術 ▶</button>
      </div>
      <button class="btn hide-in-theater" id="btn-toggle-edit">🔧 コーチ編集モード</button>
      <button class="btn btn-amber" id="btn-toggle-theater">📺 上映モード</button>
    </div>
  </header>

  <main class="layout">
    <!-- Left Sidebar: Tactical Points -->
    <aside class="sidebar" aria-label="戦術ポイント一覧">
      <div class="phase-filters" id="phase-filters"></div>
      <div class="point-list" id="point-list"></div>
    </aside>

    <!-- Right Main Stage -->
    <section class="stage">
      <div class="stage-header">
        <div class="stage-title-wrap">
          <span class="card-id" id="stage-id">T01</span>
          <span class="phase-badge phase-攻撃" id="stage-phase">攻撃</span>
          <h2 class="stage-title" id="stage-title">戦術ポイントを選択してください</h2>
        </div>
        <span class="step-indicator step-idle" id="step-indicator">待機中</span>
      </div>

      <!-- 16:9 YouTube Video Container -->
      <div class="video-shell" id="video-shell">
        <div id="yt-player"></div>
        <div class="player-overlay visible" id="player-overlay">
          <span class="overlay-badge" id="overlay-badge">準備OK</span>
          <div class="overlay-title" id="overlay-title">左の戦術カードをタップしてスタート！</div>
          <div class="overlay-sub" id="overlay-sub">① 解説（理論）→ ② 全日本U-12（実例）を自動で連続再生します</div>
          <div class="overlay-actions" id="overlay-actions">
            <button class="btn btn-primary" id="btn-overlay-play">▶ 理論 → 実例を連続再生</button>
          </div>
        </div>
      </div>

      <!-- Clip Progress Bar -->
      <div class="clip-progress-wrap">
        <div class="progress-top">
          <span id="clip-now-label">再生区間：--:-- 〜 --:--</span>
          <span id="clip-time-readout">現在位置：--:-- / 残り --秒</span>
        </div>
        <div class="progress-track">
          <div class="progress-fill" id="progress-fill"></div>
        </div>
      </div>

      <!-- Playback Controls -->
      <div class="controls-bar">
        <div class="ctrl-group">
          <button class="btn btn-primary" id="btn-play-seq">▶ 理論 → 全実例 連続</button>
          <button class="btn btn-blue" id="btn-play-theory">📘 理論だけ</button>
          <button class="btn" id="btn-play-example">⚽ 実例だけ</button>
          <div class="ex-pills" id="quick-example-pills" aria-label="実例番号の切替"></div>
          <span id="bonus-btn-slot"></span>
        </div>

        <div class="ctrl-group">
          <button class="btn btn-sm" id="btn-replay" title="現在のクリップを最初から (R)">🔁 もう1回見る</button>
          <button class="btn btn-sm" id="btn-loop-toggle" title="区間リピートON/OFF">♾ リピート：OFF</button>
          <button class="btn btn-sm speed-btn" data-rate="0.5">0.5倍速</button>
          <button class="btn btn-sm speed-btn" data-rate="0.75">0.75倍速</button>
          <button class="btn btn-sm speed-btn btn-active" data-rate="1">標準</button>
        </div>
      </div>

      <!-- Giant TV Caption Box for 2nd Graders -->
      <div class="tv-caption-box" id="tv-caption-box">
        <div class="landscape-mini-nav">
          <div style="display:flex;gap:5px;align-items:center">
            <button class="btn btn-sm" id="btn-land-prev">◀</button>
            <span class="card-id" id="land-id">T01</span>
            <button class="btn btn-sm" id="btn-land-next">▶</button>
          </div>
          <button class="btn btn-sm btn-amber" id="btn-land-exit">✕ 上映終了</button>
        </div>
        <div class="slogan-row">
          <span class="slogan-tag">📢 2ねんせいの あいことば</span>
          <div class="slogan-text" id="tv-slogan">こんでたら、はんたい さがせ！</div>
        </div>
        <div class="praise-row">
          <div class="praise-header">
            <span class="praise-tag" id="tv-praise-tag">⭐ 解説者がほめたポイント</span>
            <span class="match-label" id="tv-match-label">試合名</span>
          </div>
          <div class="praise-text" id="tv-praise-text"></div>
          <div class="excerpt-sub hide-in-theater" id="tv-excerpt-sub"></div>
        </div>
      </div>

      <!-- Example Clips Switcher -->
      <div class="example-strip">
        <div class="strip-title">
          <span>⚽ この戦術の実例シーン候補（タップで切替＆再生）</span>
          <span style="font-size:0.78rem;color:var(--text-muted)">キーボード: Space再生/停止・Rもう1回・T上映モード・←→戦術切替</span>
        </div>
        <div class="example-tabs" id="example-tabs"></div>
      </div>

      <!-- Coach Edit Panel -->
      <div class="coach-panel" id="coach-panel">
        <div class="coach-header">
          <h2>🔧 コーチ用 秒数微調整・テキスト編集モード</h2>
          <span class="save-status" id="save-status">💾 変更は自動でブラウザ保存されます</span>
        </div>

        <div class="edit-grid">
          <!-- Theory Timing Editor -->
          <div class="edit-card">
            <h3>
              <span>📘 ① 理論（解説動画）の区間</span>
              <button class="btn btn-sm btn-blue" id="btn-test-theory">▶ 試し再生</button>
            </h3>
            <div class="nudge-row">
              <span class="nudge-label">開始秒</span>
              <button class="btn btn-sm" data-target="theory" data-field="start_sec" data-delta="-5">-5秒</button>
              <button class="btn btn-sm" data-target="theory" data-field="start_sec" data-delta="-1">-1秒</button>
              <span class="time-pill" id="edit-theory-start">00:00</span>
              <button class="btn btn-sm" data-target="theory" data-field="start_sec" data-delta="1">+1秒</button>
              <button class="btn btn-sm" data-target="theory" data-field="start_sec" data-delta="5">+5秒</button>
              <button class="btn btn-sm" data-setnow="theory-start">現在位置</button>
            </div>
            <div class="nudge-row">
              <span class="nudge-label">終了秒</span>
              <button class="btn btn-sm" data-target="theory" data-field="end_sec" data-delta="-5">-5秒</button>
              <button class="btn btn-sm" data-target="theory" data-field="end_sec" data-delta="-1">-1秒</button>
              <span class="time-pill" id="edit-theory-end">00:00</span>
              <button class="btn btn-sm" data-target="theory" data-field="end_sec" data-delta="1">+1秒</button>
              <button class="btn btn-sm" data-target="theory" data-field="end_sec" data-delta="5">+5秒</button>
              <button class="btn btn-sm" data-setnow="theory-end">現在位置</button>
            </div>
          </div>

          <!-- Example Timing Editor -->
          <div class="edit-card">
            <h3>
              <span>⚽ ② 実例（試合動画）の区間</span>
              <button class="btn btn-sm btn-primary" id="btn-test-example">▶ 試し再生</button>
            </h3>
            <div class="nudge-row">
              <span class="nudge-label">目印</span>
              <button class="btn btn-sm mark-edit-btn" data-mark="〇">〇 はまった</button>
              <button class="btn btn-sm mark-edit-btn" data-mark="△">△ 参考</button>
              <button class="btn btn-sm mark-edit-btn" data-mark="">なし</button>
            </div>
            <div class="nudge-row">
              <span class="nudge-label">開始秒</span>
              <button class="btn btn-sm" data-target="example" data-field="start_sec" data-delta="-5">-5秒</button>
              <button class="btn btn-sm" data-target="example" data-field="start_sec" data-delta="-1">-1秒</button>
              <span class="time-pill" id="edit-example-start">00:00</span>
              <button class="btn btn-sm" data-target="example" data-field="start_sec" data-delta="1">+1秒</button>
              <button class="btn btn-sm" data-target="example" data-field="start_sec" data-delta="5">+5秒</button>
              <button class="btn btn-sm" data-setnow="example-start">現在位置</button>
            </div>
            <div class="nudge-row">
              <span class="nudge-label">終了秒</span>
              <button class="btn btn-sm" data-target="example" data-field="end_sec" data-delta="-5">-5秒</button>
              <button class="btn btn-sm" data-target="example" data-field="end_sec" data-delta="-1">-1秒</button>
              <span class="time-pill" id="edit-example-end">00:00</span>
              <button class="btn btn-sm" data-target="example" data-field="end_sec" data-delta="1">+1秒</button>
              <button class="btn btn-sm" data-target="example" data-field="end_sec" data-delta="5">+5秒</button>
              <button class="btn btn-sm" data-setnow="example-end">現在位置</button>
            </div>
          </div>
        </div>

        <div class="edit-inputs">
          <label>
            📢 2年生向け合言葉（画面下に特大表示）
            <input type="text" id="input-slogan" />
          </label>
          <label>
            ⭐ 解説者がほめたポイント（選択中の実例クリップ用）
            <textarea id="input-praise"></textarea>
          </label>
        </div>

        <div class="coach-footer">
          <div class="ctrl-group">
            <button class="btn btn-sm btn-primary" id="btn-export-json">⬇ 調整済みJSONを書き出し</button>
            <button class="btn btn-sm" id="btn-import-json">⬆ JSONを読み込み</button>
            <input type="file" id="import-file-input" accept=".json" style="display:none" />
          </div>
          <div class="ctrl-group">
            <button class="btn btn-sm" id="btn-reset-point">↺ この戦術を初期値に戻す</button>
            <button class="btn btn-sm" id="btn-reset-all" style="color:#fda4af">↺ すべて初期値に戻す</button>
          </div>
        </div>
      </div>

      <!-- Coach Reference Details -->
      <div class="tactics-detail">
        <div class="detail-col">
          <h3>🎯 目的・具体的な動き</h3>
          <p id="detail-purpose" style="margin-bottom:6px"></p>
          <ul id="detail-actions"></ul>
        </div>
        <div class="detail-col">
          <h3>⚠ よくあるNGプレー</h3>
          <p id="detail-ng"></p>
        </div>
      </div>
    </section>
  </main>

  <!-- Embedded Dataset -->
  <script id="tactics-data" type="application/json">__EMBEDDED_JSON__</script>

  <script>
    (function () {
      const STORAGE_KEY = "u8_soccer_tactics_study_overrides_v1";
      const DEFAULT_DATA = JSON.parse(document.getElementById("tactics-data").textContent);

      // Show warning when opened via file://
      if (window.location.protocol === "file:") {
        document.getElementById("file-warning").style.display = "block";
      }

      // Deep clone helper
      const clone = (obj) => JSON.parse(JSON.stringify(obj));

      // State
      let appData = clone(DEFAULT_DATA);
      const state = {
        phaseFilter: "すべて",
        pointIndex: 0,
        exampleIndex: 0,
        mode: "idle", // "sequence" | "theory" | "example" | "bonus" | "idle"
        stage: "idle", // "theory" | "example" | "bonus" | "idle"
        activeClip: null, // { video_id, start_sec, end_sec, label }
        playbackRate: 1,
        loop: false,
        editMode: false,
        theaterMode: false,
        ytReady: false,
        pendingPlay: null,
        transitionTimer: null,
        autoplayGuardTimer: null,
        monitorTimer: null,
        lastTriggeredEndKey: "",
      };

      let player = null;

      // Load overrides from localStorage
      function loadOverrides() {
        try {
          const raw = localStorage.getItem(STORAGE_KEY);
          if (!raw) return;
          const saved = JSON.parse(raw);
          applyOverridesObject(saved);
        } catch (e) {
          console.warn("localStorage load failed:", e);
        }
      }

      function applyOverridesObject(saved) {
        if (!saved || !saved.points) return;
        const byId = new Map(saved.points.map((p) => [p.id, p]));
        appData.points.forEach((pt) => {
          const ov = byId.get(pt.id);
          if (!ov) return;
          if (typeof ov.u8_slogan === "string") pt.u8_slogan = ov.u8_slogan;
          if (ov.theory) {
            if (Number.isFinite(ov.theory.start_sec)) pt.theory.start_sec = ov.theory.start_sec;
            if (Number.isFinite(ov.theory.end_sec)) pt.theory.end_sec = ov.theory.end_sec;
          }
          if (Array.isArray(ov.examples)) {
            const exByUid = new Map(ov.examples.map((e) => [e.clip_uid, e]));
            pt.examples.forEach((ex) => {
              const eov = exByUid.get(ex.clip_uid);
              if (!eov) return;
              if (Number.isFinite(eov.start_sec)) ex.start_sec = eov.start_sec;
              if (Number.isFinite(eov.end_sec)) ex.end_sec = eov.end_sec;
              if (typeof eov.praise_point === "string") ex.praise_point = eov.praise_point;
              if (typeof eov.coach_mark === "string") ex.coach_mark = eov.coach_mark;
            });
          }
        });
      }

      function saveOverrides(msgPrefix = "自動保存済み") {
        try {
          const payload = {
            saved_at: new Date().toISOString(),
            points: appData.points.map((pt) => ({
              id: pt.id,
              name: pt.name,
              u8_slogan: pt.u8_slogan,
              theory: {
                video_id: pt.theory.video_id,
                start_sec: pt.theory.start_sec,
                end_sec: pt.theory.end_sec,
              },
              examples: pt.examples.map((ex) => ({
                clip_uid: ex.clip_uid,
                match_name: ex.match_name,
                video_id: ex.video_id,
                start_sec: ex.start_sec,
                end_sec: ex.end_sec,
                praise_point: ex.praise_point,
                coach_mark: ex.coach_mark || "",
              })),
            })),
          };
          localStorage.setItem(STORAGE_KEY, JSON.stringify(payload));
          const now = new Date();
          const hhmmss = now.toTimeString().slice(0, 8);
          document.getElementById("save-status").textContent = `💾 ${msgPrefix} (${hhmmss})`;
        } catch (e) {
          document.getElementById("save-status").textContent = "⚠ 保存に失敗しました";
        }
      }

      function fmtMMSS(sec) {
        const s = Math.max(0, Math.round(Number(sec) || 0));
        const m = Math.floor(s / 60);
        const r = s % 60;
        return `${String(m).padStart(2, "0")}:${String(r).padStart(2, "0")}`;
      }

      function currentPoint() {
        return appData.points[state.pointIndex];
      }

      function currentExample() {
        const pt = currentPoint();
        if (!pt.examples.length) return null;
        return pt.examples[Math.min(state.exampleIndex, pt.examples.length - 1)];
      }

      // Render Phase Filters
      function renderPhaseFilters() {
        const phases = ["すべて", "〇△あり", "攻撃", "守備", "攻守の切り替え", "個人技術"];
        const el = document.getElementById("phase-filters");
        el.innerHTML = "";
        phases.forEach((ph) => {
          const btn = document.createElement("button");
          btn.className = "phase-chip" + (state.phaseFilter === ph ? " active" : "");
          btn.textContent = ph;
          btn.addEventListener("click", () => {
            state.phaseFilter = ph;
            renderPhaseFilters();
            renderPointList();
          });
          el.appendChild(btn);
        });
      }

      // Render Sidebar Point Cards
      function renderPointList() {
        const el = document.getElementById("point-list");
        el.innerHTML = "";
        appData.points.forEach((pt, idx) => {
          const maruCnt = pt.examples.filter((e) => e.coach_mark === "〇").length;
          const sanCnt = pt.examples.filter((e) => e.coach_mark === "△").length;
          if (state.phaseFilter === "〇△あり") {
            if (maruCnt === 0 && sanCnt === 0) return;
          } else if (state.phaseFilter !== "すべて" && pt.phase !== state.phaseFilter) {
            return;
          }
          const markBadges =
            (maruCnt ? `<span class="mark-badge mark-badge-maru">〇${maruCnt}</span>` : "") +
            (sanCnt ? `<span class="mark-badge mark-badge-sankaku">△${sanCnt}</span>` : "");
          const card = document.createElement("button");
          card.className = "point-card" + (idx === state.pointIndex ? " active" : "");
          card.dataset.pointId = pt.id;
          card.innerHTML = `
            <div class="card-head">
              <span class="card-id">${pt.id}</span>
              <div>${markBadges} <span class="phase-badge phase-${pt.phase}">${pt.phase}</span></div>
            </div>
            <div class="card-title">${pt.name}</div>
            <div class="card-slogan">「${pt.u8_slogan}」</div>
            <div class="card-meta">
              <span>📘 理論 ${fmtMMSS(pt.theory.start_sec)}–${fmtMMSS(pt.theory.end_sec)}</span>
              <span>⚽ 実例 ${pt.examples.length}本</span>
            </div>
          `;
          card.addEventListener("click", () => {
            selectPoint(idx, true);
          });
          el.appendChild(card);
        });
      }

      function selectPoint(idx, autoStartSequence = false) {
        clearTransition();
        state.pointIndex = (idx + appData.points.length) % appData.points.length;
        state.exampleIndex = 0;
        renderPointList();
        renderStageInfo();
        if (autoStartSequence) {
          startSequence();
        } else {
          state.mode = "idle";
          state.stage = "idle";
          state.activeClip = null;
          updateStageBadges();
          showOverlay(
            "準備OK",
            `${currentPoint().id}：${currentPoint().name}`,
            `合言葉：「${currentPoint().u8_slogan}」`,
            [
              { label: "▶ 理論 → 実例を連続再生", cls: "btn-primary", fn: startSequence },
              { label: "📘 理論だけ見る", cls: "btn-blue", fn: () => playSingle("theory") },
              { label: "⚽ 実例だけ見る", cls: "", fn: () => playSingle("example") },
            ]
          );
        }
      }

      function renderStageInfo() {
        const pt = currentPoint();
        const ex = currentExample();

        document.getElementById("stage-id").textContent = pt.id;
        const landId = document.getElementById("land-id");
        if (landId) landId.textContent = pt.id;
        const phEl = document.getElementById("stage-phase");
        phEl.textContent = pt.phase;
        phEl.className = `phase-badge phase-${pt.phase}`;
        document.getElementById("stage-title").textContent = pt.name;

        // TV Caption
        document.getElementById("tv-slogan").textContent = `「${pt.u8_slogan}」`;
        if (ex) {
          const markPrefix = ex.coach_mark ? `${ex.coach_mark} ` : "";
          document.getElementById("tv-match-label").textContent = `【${markPrefix}実例 ${state.exampleIndex + 1}/${pt.examples.length}】${ex.match_name}（${fmtMMSS(ex.start_sec)}–${fmtMMSS(ex.end_sec)}）`;
          document.getElementById("tv-praise-text").textContent = ex.praise_point;
          document.getElementById("tv-excerpt-sub").textContent = `字幕抜粋：「${ex.commentary_excerpt}」`;
        } else {
          document.getElementById("tv-match-label").textContent = "実例クリップなし";
          document.getElementById("tv-praise-text").textContent = pt.purpose;
          document.getElementById("tv-excerpt-sub").textContent = "";
        }

        // Always-visible quick Example #1..#4 pills in control bar (works in Theater & iPhone mode)
        const pillsEl = document.getElementById("quick-example-pills");
        pillsEl.innerHTML = "";
        pt.examples.forEach((item, i) => {
          const pbtn = document.createElement("button");
          const markCls = item.coach_mark === "〇" ? " mark-maru" : item.coach_mark === "△" ? " mark-sankaku" : "";
          pbtn.className = "ex-pill" + markCls + (i === state.exampleIndex ? " active" : "");
          pbtn.textContent = (item.coach_mark ? `${item.coach_mark} ` : "") + `実例${i + 1}`;
          pbtn.title = `${item.coach_mark ? "[" + item.coach_mark + "] " : ""}${item.match_name} (${fmtMMSS(item.start_sec)}–${fmtMMSS(item.end_sec)})`;
          pbtn.addEventListener("click", () => {
            state.exampleIndex = i;
            renderStageInfo();
            playSingle("example");
          });
          pillsEl.appendChild(pbtn);
        });

        // Bonus buttons (NG / Quiz)
        const bonusSlot = document.getElementById("bonus-btn-slot");
        bonusSlot.innerHTML = "";
        (pt.bonus_clips || []).forEach((bc) => {
          const b = document.createElement("button");
          b.className = "btn btn-sm";
          b.style.borderColor = bc.type === "ng" ? "#fb7185" : "#a78bfa";
          b.textContent = bc.label;
          b.addEventListener("click", () => playBonus(bc));
          bonusSlot.appendChild(b);
        });

        // Example switcher tabs
        const tabsEl = document.getElementById("example-tabs");
        tabsEl.innerHTML = "";
        pt.examples.forEach((item, i) => {
          const btn = document.createElement("button");
          const cardMarkCls = item.coach_mark === "〇" ? " has-maru" : item.coach_mark === "△" ? " has-sankaku" : "";
          const badgeHtml =
            item.coach_mark === "〇"
              ? `<span class="mark-badge mark-badge-maru">〇 おすすめ</span>`
              : item.coach_mark === "△"
              ? `<span class="mark-badge mark-badge-sankaku">△ 参考</span>`
              : "";
          btn.className = "example-btn" + cardMarkCls + (i === state.exampleIndex ? " active" : "");
          btn.innerHTML = `
            <div class="ex-top">
              <span>実例 #${i + 1} ${badgeHtml}</span>
              <span>${item.confidence_label} (${item.confidence_pct}%)</span>
            </div>
            <div class="ex-match">${item.match_name}</div>
            <div class="ex-time">区間 ${fmtMMSS(item.start_sec)}–${fmtMMSS(item.end_sec)}（${Math.max(1, item.end_sec - item.start_sec)}秒）</div>
          `;
          btn.addEventListener("click", () => {
            state.exampleIndex = i;
            renderStageInfo();
            playSingle("example");
          });
          tabsEl.appendChild(btn);
        });

        // Coach reference details
        document.getElementById("detail-purpose").textContent = pt.purpose;
        const ul = document.getElementById("detail-actions");
        ul.innerHTML = "";
        pt.actions.forEach((a) => {
          const li = document.createElement("li");
          li.textContent = a;
          ul.appendChild(li);
        });
        document.getElementById("detail-ng").textContent = pt.common_ng;

        // Coach edit inputs
        syncCoachEditPanel();
      }

      function syncCoachEditPanel() {
        const pt = currentPoint();
        const ex = currentExample();
        document.getElementById("edit-theory-start").textContent = `${fmtMMSS(pt.theory.start_sec)} (${pt.theory.start_sec}s)`;
        document.getElementById("edit-theory-end").textContent = `${fmtMMSS(pt.theory.end_sec)} (${pt.theory.end_sec}s)`;
        if (ex) {
          document.getElementById("edit-example-start").textContent = `${fmtMMSS(ex.start_sec)} (${ex.start_sec}s)`;
          document.getElementById("edit-example-end").textContent = `${fmtMMSS(ex.end_sec)} (${ex.end_sec}s)`;
          document.getElementById("input-praise").value = ex.praise_point;
          document.getElementById("input-praise").disabled = false;
        } else {
          document.getElementById("edit-example-start").textContent = "--:--";
          document.getElementById("edit-example-end").textContent = "--:--";
          document.getElementById("input-praise").value = "";
          document.getElementById("input-praise").disabled = true;
        }
        document.getElementById("input-slogan").value = pt.u8_slogan;
        const curMark = ex ? (ex.coach_mark || "") : "";
        document.querySelectorAll(".mark-edit-btn").forEach((b) => {
          b.classList.toggle("btn-active", b.dataset.mark === curMark);
          b.disabled = !ex;
        });
      }

      function updateStageBadges() {
        const ind = document.getElementById("step-indicator");
        const shell = document.getElementById("video-shell");
        const praiseTag = document.getElementById("tv-praise-tag");
        shell.classList.remove("playing-theory", "playing-example");

        if (state.stage === "theory") {
          ind.className = "step-indicator step-theory";
          ind.textContent = state.mode === "sequence" ? "① 理論を再生中（このあと実例へ自動切替）" : "📘 理論（解説動画）を再生中";
          shell.classList.add("playing-theory");
          praiseTag.textContent = "📘 まずは理論をチェック！（次に実例プレー）";
        } else if (state.stage === "example") {
          const totalEx = currentPoint().examples.length;
          const exNo = state.exampleIndex + 1;
          ind.className = "step-indicator step-example";
          ind.textContent = state.mode === "sequence"
            ? `② 実例 ${exNo}/${totalEx} を再生中（全日本U-12）`
            : `⚽ 実例 ${exNo}/${totalEx} を再生中（全日本U-12）`;
          shell.classList.add("playing-example");
          praiseTag.textContent = `⭐ 解説者がほめたポイント（実例 ${exNo}/${totalEx}）`;
        } else if (state.stage === "bonus") {
          ind.className = "step-indicator step-bonus";
          ind.textContent = state.activeClip ? state.activeClip.label : "補足クリップ再生中";
          praiseTag.textContent = "👀 ここにも注目！";
        } else {
          ind.className = "step-indicator step-idle";
          ind.textContent = "待機中";
          praiseTag.textContent = "⭐ 解説者がほめたポイント";
        }
      }

      function showOverlay(badge, title, sub, buttons) {
        const ov = document.getElementById("player-overlay");
        document.getElementById("overlay-badge").textContent = badge;
        document.getElementById("overlay-title").textContent = title;
        document.getElementById("overlay-sub").textContent = sub;
        const actions = document.getElementById("overlay-actions");
        actions.innerHTML = "";
        (buttons || []).forEach((b) => {
          const btn = document.createElement("button");
          btn.className = `btn ${b.cls || ""}`;
          btn.textContent = b.label;
          btn.addEventListener("click", b.fn);
          actions.appendChild(btn);
        });
        ov.classList.add("visible");
      }

      function hideOverlay() {
        document.getElementById("player-overlay").classList.remove("visible");
      }

      function clearTransition() {
        if (state.transitionTimer) {
          clearTimeout(state.transitionTimer);
          state.transitionTimer = null;
        }
        if (state.autoplayGuardTimer) {
          clearTimeout(state.autoplayGuardTimer);
          state.autoplayGuardTimer = null;
        }
      }

      // Playback orchestration
      function startSequence() {
        clearTransition();
        state.mode = "sequence";
        state.exampleIndex = 0;
        renderStageInfo();
        playClipStage("theory");
      }

      function playSingle(which) {
        clearTransition();
        state.mode = which;
        playClipStage(which);
      }

      function playBonus(bc) {
        clearTransition();
        state.mode = "bonus";
        state.stage = "bonus";
        loadAndPlay({
          video_id: bc.video_id,
          start_sec: bc.start_sec,
          end_sec: bc.end_sec,
          label: bc.label,
        });
      }

      function playClipStage(which) {
        const pt = currentPoint();
        if (which === "theory") {
          state.stage = "theory";
          loadAndPlay({
            video_id: pt.theory.video_id,
            start_sec: pt.theory.start_sec,
            end_sec: pt.theory.end_sec,
            label: `① 理論：${pt.theory.title}`,
          });
        } else if (which === "example") {
          const ex = currentExample();
          if (!ex) {
            showOverlay("実例なし", "この戦術には実例クリップがありません", "", [
              { label: "📘 理論だけ見る", cls: "btn-blue", fn: () => playSingle("theory") },
            ]);
            return;
          }
          state.stage = "example";
          loadAndPlay({
            video_id: ex.video_id,
            start_sec: ex.start_sec,
            end_sec: ex.end_sec,
            label: `② 実例：${ex.match_name}`,
          });
        }
      }

      function loadAndPlay(clip) {
        state.activeClip = clip;
        state.lastTriggeredEndKey = "";
        hideOverlay();
        updateStageBadges();
        updateProgressUI(clip.start_sec);

        if (!state.ytReady || !player) {
          state.pendingPlay = clip;
          showOverlay(
            "YouTubeプレイヤー読込中…",
            clip.label,
            "数秒で自動的に再生が始まります（オフラインの場合はネットワーク接続をご確認ください）",
            []
          );
          return;
        }

        try {
          player.loadVideoById({
            videoId: clip.video_id,
            startSeconds: clip.start_sec,
            endSeconds: clip.end_sec,
          });
          player.setPlaybackRate(state.playbackRate);
        } catch (e) {
          console.error("loadVideoById error:", e);
        }

        // iOS Safari autoplay guard: if playback didn't auto-start (e.g., after async transition),
        // present a giant one-tap play button so the coach is never stuck on HDMI projection.
        if (state.autoplayGuardTimer) clearTimeout(state.autoplayGuardTimer);
        state.autoplayGuardTimer = setTimeout(() => {
          state.autoplayGuardTimer = null;
          if (!state.ytReady || !player || !state.activeClip) return;
          let st = -1;
          try { st = player.getPlayerState(); } catch (_) { return; }
          if (st !== YT.PlayerState.PLAYING && st !== YT.PlayerState.BUFFERING) {
            showOverlay(
              "📱 タップして再生",
              state.activeClip.label,
              `合言葉：「${currentPoint().u8_slogan}」（iPhoneの自動再生制限のためタップで開始します）`,
              [
                {
                  label: "▶ タップして再生スタート",
                  cls: "btn-primary",
                  fn: () => {
                    hideOverlay();
                    try {
                      player.seekTo(state.activeClip.start_sec, true);
                      player.playVideo();
                      player.setPlaybackRate(state.playbackRate);
                    } catch (_) {}
                  },
                },
              ]
            );
          }
        }, 1600);
      }

      function handleClipFinished() {
        const clip = state.activeClip;
        if (!clip) return;
        const endKey = `${state.pointIndex}_${state.exampleIndex}_${state.stage}_${clip.video_id}_${clip.start_sec}_${clip.end_sec}`;
        if (state.lastTriggeredEndKey === endKey) return;
        state.lastTriggeredEndKey = endKey;

        try { player && player.pauseVideo(); } catch (_) {}

        if (state.mode === "sequence" && state.stage === "theory") {
          const pt = currentPoint();
          const ex = currentExample();
          if (ex) {
            showOverlay(
              `次は 実例 1/${pt.examples.length}（全日本U-12）！`,
              ex.match_name,
              `合言葉：「${pt.u8_slogan}」`,
              [
                {
                  label: `▶ 今すぐ実例 1/${pt.examples.length} を再生`,
                  cls: "btn-primary",
                  fn: () => {
                    clearTransition();
                    playClipStage("example");
                  },
                },
                {
                  label: "🔁 理論をもう1回",
                  cls: "btn-blue",
                  fn: () => {
                    clearTransition();
                    playClipStage("theory");
                  },
                },
              ]
            );
            state.transitionTimer = setTimeout(() => {
              state.transitionTimer = null;
              playClipStage("example");
            }, 2200);
            return;
          }
        }

        // In sequence mode, automatically continue to the next example (#2 -> #3 -> #4)
        const ptNow = currentPoint();
        if (state.mode === "sequence" && state.stage === "example" && state.exampleIndex + 1 < ptNow.examples.length) {
          const nextIdx = state.exampleIndex + 1;
          const nextEx = ptNow.examples[nextIdx];
          showOverlay(
            `次は 実例 ${nextIdx + 1}/${ptNow.examples.length}（全日本U-12）！`,
            nextEx.match_name,
            `合言葉：「${ptNow.u8_slogan}」`,
            [
              {
                label: `▶ 今すぐ実例 ${nextIdx + 1}/${ptNow.examples.length} を再生`,
                cls: "btn-primary",
                fn: () => {
                  clearTransition();
                  state.exampleIndex = nextIdx;
                  renderStageInfo();
                  playClipStage("example");
                },
              },
              {
                label: "⏹ ここで止める",
                cls: "",
                fn: () => {
                  clearTransition();
                  hideOverlay();
                },
              },
              {
                label: "🔁 今の実例をもう1回",
                cls: "btn-blue",
                fn: () => {
                  clearTransition();
                  loadAndPlay(clip);
                },
              },
            ]
          );
          state.transitionTimer = setTimeout(() => {
            state.transitionTimer = null;
            state.exampleIndex = nextIdx;
            renderStageInfo();
            playClipStage("example");
          }, 2200);
          return;
        }

        // Loop enabled?
        if (state.loop) {
          if (state.mode === "sequence") {
            startSequence();
          } else {
            loadAndPlay(clip);
          }
          return;
        }

        // Completed -> freeze nicely with action buttons (including Next Example when available)
        const isLastPoint = state.pointIndex >= appData.points.length - 1;
        const hasNextExample = state.stage === "example" && state.exampleIndex + 1 < ptNow.examples.length;
        const btns = [];
        if (hasNextExample) {
          const nextIdx = state.exampleIndex + 1;
          btns.push({
            label: `▶ 次の実例（${nextIdx + 1}/${ptNow.examples.length}）を見る`,
            cls: "btn-primary",
            fn: () => {
              state.exampleIndex = nextIdx;
              renderStageInfo();
              playSingle("example");
            },
          });
        }
        btns.push({ label: "🔁 このシーンをもう1回", cls: hasNextExample ? "" : "btn-primary", fn: () => loadAndPlay(clip) });
        btns.push({ label: "▶ 理論→全実例を最初から", cls: "btn-blue", fn: startSequence });
        if (!isLastPoint) {
          btns.push({
            label: "次の戦術へ ▶",
            cls: "btn-amber",
            fn: () => selectPoint(state.pointIndex + 1, true),
          });
        }
        showOverlay(
          state.stage === "example"
            ? `実例 ${state.exampleIndex + 1}/${ptNow.examples.length} 再生完了！`
            : "クリップ再生完了！",
          `合言葉：「${ptNow.u8_slogan}」`,
          state.stage === "example" && currentExample()
            ? currentExample().praise_point
            : "みんなでポイントを確認しよう！",
          btns
        );
      }

      function updateProgressUI(currentTime) {
        const clip = state.activeClip;
        if (!clip) {
          document.getElementById("clip-now-label").textContent = "再生区間：--:-- 〜 --:--";
          document.getElementById("clip-time-readout").textContent = "現在位置：--:--";
          document.getElementById("progress-fill").style.width = "0%";
          return;
        }
        const dur = Math.max(1, clip.end_sec - clip.start_sec);
        const elapsed = Math.max(0, Math.min(dur, currentTime - clip.start_sec));
        const remain = Math.max(0, Math.ceil(clip.end_sec - currentTime));
        const pct = Math.max(0, Math.min(100, (elapsed / dur) * 100));

        document.getElementById("clip-now-label").textContent =
          `${clip.label}（${fmtMMSS(clip.start_sec)} 〜 ${fmtMMSS(clip.end_sec)} / ${dur}秒）`;
        document.getElementById("clip-time-readout").textContent =
          `現在：${fmtMMSS(currentTime)}（残り約 ${remain}秒）`;
        document.getElementById("progress-fill").style.width = `${pct.toFixed(1)}%`;
      }

      function startMonitor() {
        if (state.monitorTimer) clearInterval(state.monitorTimer);
        state.monitorTimer = setInterval(() => {
          if (!state.ytReady || !player || !state.activeClip) return;
          let st, now;
          try {
            st = player.getPlayerState();
            now = player.getCurrentTime();
          } catch (_) {
            return;
          }
          if (typeof now === "number" && !Number.isNaN(now)) {
            updateProgressUI(now);
            // Enforce custom end_sec live (even after coach nudges it)
            if (st === YT.PlayerState.PLAYING && now >= state.activeClip.end_sec - 0.15) {
              handleClipFinished();
            }
          }
        }, 200);
      }

      // YouTube IFrame Player API callback
      window.onYouTubeIframeAPIReady = function () {
        const playerVars = {
          autoplay: 0,
          controls: 1,
          rel: 0,
          modestbranding: 1,
          playsinline: 1,
          enablejsapi: 1,
        };
        if (window.location.protocol.startsWith("http")) {
          playerVars.origin = window.location.origin;
        }
        player = new YT.Player("yt-player", {
          host: "https://www.youtube.com",
          videoId: appData.points[0].theory.video_id,
          playerVars,
          events: {
            onReady: () => {
              state.ytReady = true;
              startMonitor();
              if (state.pendingPlay) {
                const c = state.pendingPlay;
                state.pendingPlay = null;
                loadAndPlay(c);
              }
            },
            onStateChange: (ev) => {
              if (ev.data === YT.PlayerState.PLAYING || ev.data === YT.PlayerState.BUFFERING) {
                if (state.autoplayGuardTimer) {
                  clearTimeout(state.autoplayGuardTimer);
                  state.autoplayGuardTimer = null;
                }
                hideOverlay();
              }
              if (ev.data === YT.PlayerState.PLAYING) {
                try {
                  if (player.getPlaybackRate() !== state.playbackRate) {
                    player.setPlaybackRate(state.playbackRate);
                  }
                } catch (_) {}
              } else if (ev.data === YT.PlayerState.ENDED) {
                handleClipFinished();
              }
            },
            onError: (ev) => {
              showOverlay(
                `再生エラー (コード ${ev.data})`,
                "この動画の埋め込み再生に失敗しました",
                "ローカルサーバー (http://localhost:8000) 経由で開いているか、ネットワーク接続を確認してください。",
                [
                  {
                    label: "YouTubeで直接開く",
                    cls: "btn-amber",
                    fn: () => {
                      if (state.activeClip) {
                        window.open(
                          `https://www.youtube.com/watch?v=${state.activeClip.video_id}&t=${state.activeClip.start_sec}s`,
                          "_blank"
                        );
                      }
                    },
                  },
                  { label: "再試行", cls: "btn-primary", fn: () => state.activeClip && loadAndPlay(state.activeClip) },
                ]
              );
            },
          },
        });
      };

      // Coach Timing Nudge
      function nudgeTime(target, field, delta) {
        const pt = currentPoint();
        const obj = target === "theory" ? pt.theory : currentExample();
        if (!obj) return;
        obj[field] = Math.max(0, Math.round((obj[field] || 0) + delta));
        if (field === "start_sec" && obj.start_sec >= obj.end_sec - 2) {
          obj.end_sec = obj.start_sec + 3;
        }
        if (field === "end_sec" && obj.end_sec <= obj.start_sec + 2) {
          obj.end_sec = obj.start_sec + 3;
        }
        // Live-update activeClip if currently watching this clip
        if (state.activeClip && state.stage === target) {
          state.activeClip.start_sec = obj.start_sec;
          state.activeClip.end_sec = obj.end_sec;
        }
        saveOverrides("秒数を自動保存");
        renderPointList();
        renderStageInfo();
      }

      function setFromCurrentPlayerTime(which) {
        if (!state.ytReady || !player) return;
        let now = 0;
        try {
          now = Math.round(player.getCurrentTime());
        } catch (_) {
          return;
        }
        const [target, edge] = which.split("-");
        const field = edge === "start" ? "start_sec" : "end_sec";
        const pt = currentPoint();
        const obj = target === "theory" ? pt.theory : currentExample();
        if (!obj) return;
        obj[field] = Math.max(0, now);
        if (obj.end_sec <= obj.start_sec + 2) {
          obj.end_sec = obj.start_sec + 5;
        }
        if (state.activeClip && state.stage === target) {
          state.activeClip.start_sec = obj.start_sec;
          state.activeClip.end_sec = obj.end_sec;
        }
        saveOverrides("現在位置を保存");
        renderPointList();
        renderStageInfo();
      }

      // Wire up UI events
      function bindEvents() {
        document.getElementById("btn-play-seq").addEventListener("click", startSequence);
        document.getElementById("btn-overlay-play").addEventListener("click", startSequence);
        document.getElementById("btn-play-theory").addEventListener("click", () => playSingle("theory"));
        document.getElementById("btn-play-example").addEventListener("click", () => playSingle("example"));

        document.getElementById("btn-replay").addEventListener("click", () => {
          clearTransition();
          if (state.activeClip) {
            loadAndPlay(state.activeClip);
          } else {
            startSequence();
          }
        });

        document.getElementById("btn-loop-toggle").addEventListener("click", (e) => {
          state.loop = !state.loop;
          e.currentTarget.textContent = state.loop ? "♾ リピート：ON" : "♾ リピート：OFF";
          e.currentTarget.classList.toggle("btn-active", state.loop);
        });

        document.querySelectorAll(".speed-btn").forEach((btn) => {
          btn.addEventListener("click", () => {
            const rate = parseFloat(btn.dataset.rate);
            state.playbackRate = rate;
            document.querySelectorAll(".speed-btn").forEach((b) => b.classList.remove("btn-active"));
            btn.classList.add("btn-active");
            if (state.ytReady && player) {
              try { player.setPlaybackRate(rate); } catch (_) {}
            }
          });
        });

        document.getElementById("btn-toggle-edit").addEventListener("click", (e) => {
          state.editMode = !state.editMode;
          document.getElementById("coach-panel").classList.toggle("visible", state.editMode);
          e.currentTarget.classList.toggle("btn-active", state.editMode);
        });

        document.getElementById("btn-toggle-theater").addEventListener("click", toggleTheaterMode);
        document.getElementById("btn-prev-point").addEventListener("click", () => selectPoint(state.pointIndex - 1, true));
        document.getElementById("btn-next-point").addEventListener("click", () => selectPoint(state.pointIndex + 1, true));
        document.getElementById("btn-land-prev").addEventListener("click", () => selectPoint(state.pointIndex - 1, true));
        document.getElementById("btn-land-next").addEventListener("click", () => selectPoint(state.pointIndex + 1, true));
        document.getElementById("btn-land-exit").addEventListener("click", toggleTheaterMode);

        // Coach nudge buttons
        document.querySelectorAll("[data-target][data-field][data-delta]").forEach((btn) => {
          btn.addEventListener("click", () => {
            nudgeTime(btn.dataset.target, btn.dataset.field, parseInt(btn.dataset.delta, 10));
          });
        });
        document.querySelectorAll("[data-setnow]").forEach((btn) => {
          btn.addEventListener("click", () => setFromCurrentPlayerTime(btn.dataset.setnow));
        });
        document.querySelectorAll(".mark-edit-btn").forEach((btn) => {
          btn.addEventListener("click", () => {
            const ex = currentExample();
            if (!ex) return;
            ex.coach_mark = btn.dataset.mark;
            saveOverrides("目印を保存");
            renderPointList();
            renderStageInfo();
          });
        });

        document.getElementById("btn-test-theory").addEventListener("click", () => playSingle("theory"));
        document.getElementById("btn-test-example").addEventListener("click", () => playSingle("example"));

        document.getElementById("input-slogan").addEventListener("input", (e) => {
          currentPoint().u8_slogan = e.target.value;
          saveOverrides("合言葉を保存");
          renderPointList();
          document.getElementById("tv-slogan").textContent = `「${e.target.value}」`;
        });

        document.getElementById("input-praise").addEventListener("input", (e) => {
          const ex = currentExample();
          if (!ex) return;
          ex.praise_point = e.target.value;
          saveOverrides("解説ポイントを保存");
          document.getElementById("tv-praise-text").textContent = e.target.value;
        });

        // Export JSON
        document.getElementById("btn-export-json").addEventListener("click", () => {
          const exportObj = {
            exported_at: new Date().toISOString(),
            title: appData.title,
            points: appData.points,
          };
          const blob = new Blob([JSON.stringify(exportObj, null, 2)], { type: "application/json" });
          const url = URL.createObjectURL(blob);
          const a = document.createElement("a");
          a.href = url;
          a.download = `tactics_clips_adjusted_${new Date().toISOString().slice(0, 10)}.json`;
          document.body.appendChild(a);
          a.click();
          a.remove();
          URL.revokeObjectURL(url);
          saveOverrides("JSON書き出し完了");
        });

        // Import JSON
        const fileInput = document.getElementById("import-file-input");
        document.getElementById("btn-import-json").addEventListener("click", () => fileInput.click());
        fileInput.addEventListener("change", (e) => {
          const file = e.target.files && e.target.files[0];
          if (!file) return;
          const reader = new FileReader();
          reader.onload = () => {
            try {
              const parsed = JSON.parse(String(reader.result));
              applyOverridesObject(parsed);
              saveOverrides("JSON読込＆保存完了");
              renderPointList();
              renderStageInfo();
            } catch (err) {
              alert("JSONの読み込みに失敗しました: " + err.message);
            }
          };
          reader.readAsText(file, "utf-8");
          fileInput.value = "";
        });

        // Reset current point
        document.getElementById("btn-reset-point").addEventListener("click", () => {
          const defPt = clone(DEFAULT_DATA.points[state.pointIndex]);
          appData.points[state.pointIndex] = defPt;
          saveOverrides("この戦術を初期値に復元");
          renderPointList();
          renderStageInfo();
        });

        // Reset all
        document.getElementById("btn-reset-all").addEventListener("click", () => {
          if (!confirm("すべての秒数調整・編集内容を初期値に戻しますか？")) return;
          appData = clone(DEFAULT_DATA);
          localStorage.removeItem(STORAGE_KEY);
          document.getElementById("save-status").textContent = "↺ すべて初期値に戻しました";
          renderPointList();
          renderStageInfo();
        });

        // Keyboard shortcuts
        document.addEventListener("keydown", (e) => {
          const tag = (e.target && e.target.tagName) || "";
          if (tag === "INPUT" || tag === "TEXTAREA") return;
          if (e.code === "Space") {
            e.preventDefault();
            if (!state.ytReady || !player) return;
            const st = player.getPlayerState();
            if (st === YT.PlayerState.PLAYING) player.pauseVideo();
            else player.playVideo();
          } else if (e.key === "r" || e.key === "R") {
            if (state.activeClip) loadAndPlay(state.activeClip);
          } else if (e.key === "t" || e.key === "T") {
            toggleTheaterMode();
          } else if (e.key === "Escape" && state.theaterMode) {
            toggleTheaterMode();
          } else if (e.key === "ArrowRight") {
            selectPoint(state.pointIndex + 1, false);
          } else if (e.key === "ArrowLeft") {
            selectPoint(state.pointIndex - 1, false);
          }
        });
      }

      function toggleTheaterMode() {
        state.theaterMode = !state.theaterMode;
        document.body.classList.toggle("theater-mode", state.theaterMode);
        const btn = document.getElementById("btn-toggle-theater");
        btn.textContent = state.theaterMode ? "✕ 上映モード終了" : "📺 上映モード";
        btn.classList.toggle("btn-active", state.theaterMode);
      }

      // Initialize
      loadOverrides();
      renderPhaseFilters();
      renderPointList();
      renderStageInfo();
      bindEvents();
      selectPoint(0, false);
    })();
  </script>
  <script src="https://www.youtube.com/iframe_api" async></script>
</body>
</html>
"""


def generate_apple_touch_icon(path: Path, size: int = 180):
    """依存ライブラリなしでiPhoneホーム画面用の高精細180x180 PNGアイコンを生成する。"""
    cx = cy = size / 2.0
    rows = []
    for y in range(size):
        row = bytearray([0])  # filter type 0
        for x in range(size):
            # Dark stadium navy gradient background
            t = y / (size - 1)
            r = int(11 + 8 * t)
            g = int(24 + 26 * t)
            b = int(48 + 18 * t)

            # Soccer pitch green inner rounded card
            margin = 16
            rad = 28
            in_card = False
            if margin <= x < size - margin and margin <= y < size - margin:
                dx = max(margin + rad - x, 0, x - (size - margin - 1 - rad))
                dy = max(margin + rad - y, 0, y - (size - margin - 1 - rad))
                if dx * dx + dy * dy <= rad * rad:
                    in_card = True

            if in_card:
                # Pitch stripes
                stripe = ((y - margin) // 18) % 2 == 0
                r, g, b = (22, 138, 72) if stripe else (18, 120, 62)

                # Pitch white border & halfway line & center circle
                on_border = (
                    abs(x - (margin + 8)) <= 1
                    or abs(x - (size - margin - 9)) <= 1
                    or abs(y - (margin + 8)) <= 1
                    or abs(y - (size - margin - 9)) <= 1
                )
                if on_border and (margin + 8 <= x <= size - margin - 9) and (margin + 8 <= y <= size - margin - 9):
                    r, g, b = 225, 245, 235
                if abs(y - cy) <= 1 and (margin + 8 <= x <= size - margin - 9):
                    r, g, b = 225, 245, 235

                dist = math.hypot(x - cx, y - cy)
                if 34 <= dist <= 37:
                    r, g, b = 235, 250, 240

                # Crisp soccer ball in center
                if dist <= 26:
                    r, g, b = 250, 252, 255
                    # Center pentagon + 5 surrounding dark panels
                    ang = math.atan2(y - cy, x - cx)
                    if dist <= 10:
                        r, g, b = 24, 34, 54
                    elif dist >= 18:
                        sector = ((ang + math.pi) / (2 * math.pi)) * 5.0
                        if abs(sector - round(sector)) < 0.22:
                            r, g, b = 24, 34, 54
                elif 26 < dist <= 28.5:
                    r, g, b = 251, 191, 36  # Amber accent ring

            row.extend((r, g, b, 255))
        rows.append(bytes(row))

    raw = b"".join(rows)

    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack("!I", len(data)) + tag + data + struct.pack("!I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    ihdr = struct.pack("!IIBBBBB", size, size, 8, 6, 0, 0, 0)
    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b"")
    path.write_bytes(png)


def main():
    embedded = build_embedded_data()
    json_str = json.dumps(embedded, ensure_ascii=False, indent=2).replace("</script>", "<\\/script>")
    html_out = HTML_TEMPLATE.replace("__EMBEDDED_JSON__", json_str)
    OUTPUT_HTML.write_text(html_out, encoding="utf-8")
    OUTPUT_INDEX.write_text(html_out, encoding="utf-8")
    generate_apple_touch_icon(OUTPUT_ICON, size=180)

    manifest = {
        "name": "U-8 サッカー戦術 理論×実例プレイヤー",
        "short_name": "U-8戦術",
        "start_url": "./",
        "scope": "./",
        "display": "standalone",
        "background_color": "#070d19",
        "theme_color": "#070d19",
        "icons": [
            {"src": "apple-touch-icon.png", "sizes": "180x180", "type": "image/png"}
        ],
    }
    OUTPUT_MANIFEST.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Generated {OUTPUT_HTML.name}, {OUTPUT_INDEX.name}, {OUTPUT_ICON.name}, {OUTPUT_MANIFEST.name} ({len(html_out):,} bytes)")


if __name__ == "__main__":
    main()
