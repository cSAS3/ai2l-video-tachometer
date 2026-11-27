# 動画回転計測：AI2L 2.0 Advent Calendar 2026 / 12月4日

[Google Colabでノートブックを開く](https://colab.research.google.com/github/cSAS3/ai2l-video-tachometer/blob/main/video_tachometer_colab.ipynb)　｜　[実習用ファイル一式をダウンロード（ZIP）](https://github.com/cSAS3/ai2l-video-tachometer/archive/refs/heads/main.zip)

本教材は単一赤色マーカーの位置を追跡し、見かけの回転数と条件付きの物理回転数を計算するPythonツールです。掲載値は合成動画での実行結果です。実機・スマホでの精度評価は未実施です。

## 最短の利用方法：Google Colab
1. `video_tachometer_colab.ipynb` をColabで開く。
2. `MODE = "demo"` のまま上から全セルを実行。サンプル生成、全検証、結果ZIPまで実行される。CPUで可。外部AI APIやGPUは不要。
3. 自分の動画を使う場合は設定セルの `MODE = "upload"` に変更。動画をアップロードして初期フレームを表示。必要に応じてROIと中心を設定し、再実行する。
4. `BOUND_RPM` は、動画からの推定結果ではなく別の情報から確認した速度上限のみ入力する。`PHYSICAL_TIME=True` は表示時刻が実際の撮影時刻間隔を保持していることが確認できたときのみ指定。初期値は未確認（見かけのみ）。
5. 最後に結果ZIPを自動ダウンロードする設定。自動取得できない場合は表示されたZIPをColabのファイル一覧から取得。

Colabで実行するために動画がColabの実行環境へ送られる。秘密情報・個人情報を含む動画にはローカル版を使用する。ノートブックの全セルはローカルのPythonでデモ設定を実行確認済み。Colab実機やアップロードUI、自動ダウンロード動作は未確認。

## ローカルPCでの利用
Python 3.10以降を想定（実測は3.13.5）。FFmpeg と ffprobe をインストールしPATHに登録する。Windowsは PowerShell / コマンドプロンプトでZIP展開先に移動して実行する。必要なPythonパッケージは以下。

```bash
python -m pip install -r requirements.txt
ffmpeg -version
ffprobe -version
```

サンプル実行（速度上限・時刻は生成時の条件から確認済み）。出力フォルダは存在しない名前を指定する。

```bash
python video_tachometer.py samples/forward_1200_120fps.mp4 --out demo_120 --bound 1300 --physical-time
python video_tachometer.py samples/forward_1200_30fps.mp4 --out demo_30 --center 160 160 --bound 1300 --physical-time
```

2本目は-600 rpm程度の見かけの値になる。30 fpsの高速サンプルは3方向しか観察されないため、円盤中心を手動で指定している。

自分の動画は最初に座標付きプレビューを表示する。

```bash
python video_tachometer.py my_video.mp4 --preview preview.png
python video_tachometer.py my_video.mp4 --out my_result
```

例：画像座標(20,20)〜(300,300)の範囲で中心(160,160)を指定。実際のプレビューに合わせて変更する。

```bash
python video_tachometer.py my_video.mp4 --out my_result2 --roi 20 20 300 300 --center 160 160 --window 0.4
```

指定可能なオプションは `python video_tachometer.py --help` を参照。`--start` / `--end` は動画の表示時刻（最初を0秒とする）、`--red-min` / `--dominance` / `--min-area` は検出条件。各回の出力フォルダは新規作成。

## 出力の読み方
- `summary.json`: `conditional` は、撮影時刻の対応と独立上限が入力され、0.45回転条件等の簡易チェックを通過した場合。物理計測の保証ではない。`apparent_only` は見かけの値のみ。`stopped` は追跡欠落・複数候補・円軌道検査等の不合格で、速度を出さない（CLI終了コード2）。
- `trace.csv`: 目印の座標、フレーム時刻、角度、局所速度。`nan` は欠測または未推定。
- `tracking.png`: 抽出した6フレームを目視確認（全フレームの軌跡はCSV）。
- `timeseries.png`: 座標・累積回転数・局所速度。局所速度は完全な時間窓に5点以上ある場合に計算。

## 検証の再現
`results/` は納品時の実行記録。新規フォルダを指定して再検証する。

```bash
python verify.py verify_run
```

合成動画は `python make_samples.py` で作り直せる（既存サンプルを上書きする）。FFmpegにlibx264のエンコーダが必要。環境差により圧縮結果・誤差の末尾は変わり得る。元の図は `results/` から `python make_figures.py` で再作成できる。日本語フォントが見つからない場合は英語表示になる。

## 適用範囲・安全
- 固定したカメラで正面から撮影し、円形軌道を動く赤い目印が一つだけある短い動画。8〜3600フレーム、最初と最後の表示時刻の差30秒以下。長辺640 px以下に縮小。デコード時の自動回転はなし。
- 自動円フィットは十分な角度範囲（240度以上）が必要。少数方向だけにサンプリングされる場合や短い移動では中心を手動設定する。半径12 px以上、半径の相対RMS誤差5%以下、最大12%以下を要求。検出面積の上限はROI面積の4%。これらは教材用の経験的な簡易判定であり、一般的な測定精度を保証しない。
- 最大フレーム間隔に対する上限条件と、実際の撮影時刻との対応が重要。スローモーションや編集した動画、変換されたタイムスタンプに注意。ローリングシャッター、露光ブレ、手ぶれ、透視変形、複数の同形目印には非対応。隠れた高速回転を映像だけから常に識別することは原理的にできない。
- 安全な紙の円盤等を手で回して試す。動作中の機械に近づく、回転部に目印を貼る、保護カバーを外す等の行為はしない。実務上の安全判断や設備診断には校正済みの専用測定器を使用する。

## 内容
- `video_tachometer.py`: ローカル解析本体
- `video_tachometer_colab.ipynb`: ソース内蔵・自己完結Colabノートブック
- `make_samples.py`: 合成動画作成
- `verify.py`: 検証本体
- `samples/`: MP4 9種・真値CSV
- `results/`: ベンチマーク・全検証出力・ログ
- `figure_01_alias_frames.png` 等: 掲載図
- `make_figures.py`: 掲載図の作成
- `notebook_test.log`: ノートブック全セルのローカル検証記録

この教材のコード（ノートブックを含む）と同梱の合成動画は[MITライセンス](LICENSE)で公開しています。教材の開発には生成AIを利用しました。
