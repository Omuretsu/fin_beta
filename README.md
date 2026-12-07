# fin_beta

SBI証券の「保有証券（現物）」CSVを読み込み、TOPIXまたは日経平均に対する保有銘柄・ポートフォリオのベータを確認するローカルWebアプリです。

## 起動

```sh
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python app.py
```

ブラウザで `http://127.0.0.1:8000` を開きます。初回分析時には、Yahoo Financeから調整済み終値を取得します。

## 保有証券CSV

次の順で、ファイル名が `保有証券_現物yyyymmdd.csv` のCSVを探し、ファイル名の日付が最も新しいものを読み込みます。

1. `/Users/takumi/Documents/05_買い物/証券`
2. このリポジトリの `data/holdings/`

第2候補は `.gitignore` 済みです。別の場所を使うときは、起動前に `FIN_BETA_HOLDINGS_DIR` を指定してください。

```sh
FIN_BETA_HOLDINGS_DIR=/path/to/csv-directory .venv/bin/python app.py
```

投資信託などYahoo Financeのシンボルが異なる銘柄は `symbol_overrides.json` に `{"SBIコード": "Yahooのシンボル"}` の形式で指定できます。このファイルは必要になった時点で作成してください。

## 前提と注意

- 株式・ETFのSBIコードは原則としてYahoo Financeの東京市場シンボル（例: `1301.T`）に変換します。
- ベータは調整済み終値の日次リターンを日付で突合し、`Cov(asset, benchmark) / Var(benchmark)` で計算します。欠損を0%として補完しません。
- Yahoo FinanceではTOPIX指数の履歴を安定して取得できないため、TOPIX分析は連動ETFの `1306.T` を代理系列として用います。画面と出力ではその旨を明示します。
- 売買シミュレーションの新規銘柄は、取得できた直近の調整済み終値を買付単価の仮定として使います。結果画面にその単価を表示します。
- 市場データは `.cache/` に6時間キャッシュします。キャッシュを削除すれば再取得されます。
