# U-8 サッカー戦術 理論×実例 比較プレイヤー

小学2年生（U-8）サッカー少年団ミーティング用の「戦術の理論 × 全日本U-12実例」比較教材プレイヤーです。

- **公開URL（iPhone Safari・ホーム画面追加用）**：https://ttpiropn.github.io/u8-tactics-study/
- **使い方（iPhone＋HDMI テレビ上映）**：
  1. iPhone の Safari で上記URLを開く
  2. 共有ボタン →「ホーム画面に追加」（アイコン名：`U-8戦術`）
  3. HDMI ケーブルでテレビに接続し、iPhone を横向きにして「📺 上映モード」で再生

## 主なファイル
- `index.html` / `tactics_study_player.html` — 1ファイル完結型比較プレイヤー（YouTube IFrame Player API）
- `apple-touch-icon.png` / `manifest.json` — iPhone ホーム画面登録用アイコン・マニフェスト
- `tactics_bible.md` / `tactics_rules.json` — 戦術マニュアル＆照合ルール
- `match_report.md` / `matched_clips.json` — 全日本U-12 抽出クリップ一覧
- `extract_matches.py` / `build_player.py` — 試合追加・再ビルド用スクリプト
