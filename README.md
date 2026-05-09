# structured-html-to-pptx

**構造化されたHTMLスライドデッキを、編集可能なPowerPoint (.pptx) に変換する3フェーズ・パイプライン。**

[![Python](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

> 📝 このリポジトリは [Qiita記事「【AI駆動開発】HTMLで作った資料を「編集できるパワポ」に変換するまでに踏んだ8つの地雷」](#) で紹介したスキル/ツールの実体です。

---

## できること

入力: `<div class="slide">` ベースの構造化された HTML スライドデッキ

出力: 全テキストが編集可能な .pptx ファイル
- ネイティブの PPT テキストボックス（編集可能）
- ネイティブの PPT テーブル（罫線つき）
- SVG 図は PNG として埋め込み
- 5/12 タグのようなインライン装飾は run + highlight で再現
- 16:9 ワイドスクリーン (13.333" × 7.5")

---

## クイックスタート

### 1. 依存関係をインストール

```bash
pip install -r requirements.txt
python -m playwright install chromium
```

### 2. 変換実行

```bash
python scripts/pipeline.py path/to/input.html -o output.pptx
```

これだけです。

中間ファイル（measurements.json, SVG PNG）を残したい場合は `--keep-intermediate` を付けてください。

### 動作確認

`samples/sample_minimal.html` を変換してみるのが早いです:

```bash
python scripts/pipeline.py samples/sample_minimal.html -o sample.pptx
```

cover + two-col + table の 3 スライドが生成されます。

---

## 3 つの使い方

### A. Python スクリプトとして直接使う

上記のクイックスタートの通り。
追加のセットアップ不要、`requirements.txt` のライブラリさえあれば動きます。

### B. Cursor / VSCode のワークスペースに置いて使う

1. このリポジトリを clone:
   ```bash
   git clone https://github.com/YOUR_USERNAME/structured-html-to-pptx.git
   ```
2. Cursor でプロジェクトとして開く
3. AI チャットに「`structured-html-to-pptx` を使って `xxx.html` を pptx に変換して」と頼む

`SKILL.md` と `references/troubleshooting.md` を AI が自動で参照するので、地雷も全部回避してくれます。

### C. Claude.ai のスキルとしてインストール

[Releases](https://github.com/YOUR_USERNAME/structured-html-to-pptx/releases) から最新の `.skill` ファイルをダウンロード → Claude.ai のスキル管理にアップロード。

以降は「このHTMLをパワポに変換して」と言うだけで自動でこのスキルが発火します。

---

## 入力 HTML の要件

このツールは「特定の構造を持つ HTML」を前提にしています。詳しくは [`references/html_format.md`](references/html_format.md) を見てください。要点だけ:

```html
<div class="slide">
  <div class="slide-cover">...</div>  <!-- 表紙 -->
</div>

<div class="slide">
  <div class="page-header">
    <div class="meta-row">
      <div class="item-id">NO.01 — section</div>
      <div class="priority">【 必須 】</div>
    </div>
    <div class="action-title">スライドの結論を一行で</div>
    <div class="lead-in">補足説明</div>
  </div>
  <div class="page-body">
    <!-- 以下のいずれか -->
    <div class="two-col">...</div>     <!-- 2カラム -->
    <table class="info-table">...</table>  <!-- 表 -->
  </div>
  <div class="page-footer">...</div>
</div>
```

CSS class 名がこの規約から外れている HTML は、レイアウト崩れを起こします。
他のテンプレートに対応させたい場合は、`scripts/measure.py` の querySelector を書き換えてください。

---

## ハマりどころ集

詳しくは [`references/troubleshooting.md`](references/troubleshooting.md) に「症状 → 原因 → 対処」を 11 件まとめてあります。記事で紹介した 8 つの地雷の他にも、

- テキストボックスの上に謎の空行が入る
- 文字が枠の上にズレる（vertical_anchor デフォルト問題）
- letter-spacing が反映されない

など実装中にぶつかった問題と対処を全部書いてあります。

---

## ファイル構成

```
structured-html-to-pptx/
├── SKILL.md                    # スキル本体（AIが最初に読む使い方ガイド）
├── README.md                   # ← いま読んでるこれ
├── LICENSE                     # MIT
├── requirements.txt            # Python 依存ライブラリ
├── scripts/
│   ├── pipeline.py             # エンドツーエンド orchestrator (CLI)
│   ├── measure.py              # Phase 1: Playwright DOM 計測
│   ├── convert_svgs.py         # Phase 2: SVG→PNG (CJK glyph 自動代替)
│   └── build.py                # Phase 3: python-pptx で構築
├── references/
│   ├── design_spec.md          # 設計仕様（色・フォント・寸法）
│   ├── troubleshooting.md      # 地雷11件の症状→原因→対処
│   └── html_format.md          # 期待する HTML 構造
└── samples/
    └── sample_minimal.html     # 動作確認用ミニサンプル（3枚）
```

---

## 必要な環境

- Python ≥ 3.10
- Chromium（Playwright 経由でインストール）
- フォント（Linux/Mac 推奨。Windows は要設定）:
  - Noto Sans CJK JP
  - DejaVu Sans

Linux なら apt:

```bash
sudo apt install -y fonts-noto-cjk fonts-dejavu-core
```

Mac なら brew:

```bash
brew install --cask font-noto-sans-cjk-jp font-dejavu
```

---

## ライセンス

MIT License. 詳しくは [LICENSE](LICENSE) を見てください。

---

## 貢献

新しい HTML テンプレートに対応したい、新しい地雷を発見した、という場合は Issue / PR を歓迎します。
特に `references/troubleshooting.md` の地雷リストは「あるあるコレクション」として育てていきたいです。

---

## クレジット

このツールは Claude (Anthropic) と二人三脚で実装しました。
詳しい開発記録は [Qiita記事](#) を参照ください。
