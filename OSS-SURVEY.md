# OSS調査（既存実装との比較記録）

リンクは公式リポジトリ。活動欄は GitHub REST repos の pushed_at 年月（ミラー含む、リリース日ではない）。ライセンスは同API・公式配布情報、混在するものは主部分。既存の3本を維持し、目的が重なる代替エンジンの二重導入を避ける。

|領域・項目 / 候補|ライセンス|活動|範囲と判断|
|---|---|---|---|
|動画 2,6 [FFmpeg](https://github.com/FFmpeg/FFmpeg)|GPL-2.0+（ビルド依存）|26-12|継続ラップ。ffprobeの復号フレームと実変換を照合。音声変換・試験入力も共用|
|動画 [gifski](https://github.com/ImageOptim/gifski)|AGPL/商用|26-06|1.34.0をGIF出力に任意利用。品質探索と復号検査はanim-packで共用|
|動画 [img2webp](https://github.com/webmproject/libwebp)|BSD-3|26-12|libwebpはPillow経由で採用。別CLIは中間PNGが必要|
|動画 [apngasm](https://github.com/apngasm/apngasm)|zlib|23-12|APNG組立はPillowで足りるため不採用|
|動画 [free-tex-packer](https://github.com/odrick/free-tex-packer)|MIT|26-11|アトラス配置向け。既存の等間隔グリッドと表示時刻JSONには不要|
|動画・差分 3,4 [Pillow](https://github.com/python-pillow/Pillow)|HPND系|26-12|採用。符号化、矩形塗り、縮小を再利用。容量別探索・無視座標はCLI側|
|差分 [odiff](https://github.com/dmtrKovalenko/odiff)|MIT|26-12|領域除外も可能。縮小前処理と既存の領域集計を保持するため移行しない|
|差分 [pixelmatch](https://github.com/mapbox/pixelmatch)|ISC|26-11|アンチエイリアス判定向け。RGBA閾値と異なる|
|差分 [Resemble.js](https://github.com/rsmbl/Resemble.js)|MIT|24-02|除外矩形あり。端末プリセットには別途座標定義が必要、JS追加は不要|
|差分 [diffimg](https://github.com/nicolashahn/diffimg)|MIT|23-05|差の比率・画像出力。複数領域の集計を代替できず|
|差分 [ImageMagick compare](https://github.com/ImageMagick/ImageMagick)|ImageMagick License|26-12|差分指標用。既存の領域統合・透明度処理を置き換えない|
|差分 [scikit-image SSIM](https://github.com/scikit-image/scikit-image)|BSD-3等|26-12|構造類似度は画素差の個数と別指標で不採用|
|音声 [aubio](https://github.com/aubio/aubio)|GPL-3|26-04|拍検出用。固定拍数換算には不要|
|音声 [librosa](https://github.com/librosa/librosa)|ISC|26-12|テンポ・特徴抽出。実拍推定が必要になれば再検討|
|音声 [Essentia](https://github.com/MTG/essentia)|AGPL-3|26-11|音楽解析一式は固定拍換算に過大|
|音声 [LoopAuditioneer](https://github.com/GrandOrgue/LoopAuditioneer)|GPL-3|26-03|WAVループ点の対話編集。ヘッドレス評価には不採用|
|音声 [PyMusicLooper](https://github.com/arkrow/PyMusicLooper)|MIT|26-11|3.8.0の依存47件（本体込み）を解決。2件だけで展開後232,103,230 bytesのため導入・精度比較を見送り|
|音声 [pyloudnorm](https://github.com/csteinmetz1/pyloudnorm)|MIT|26-01|LUFS測定。既存のpeak/rmsや周期評価とは別用途|
|1,5 [NumPy](https://github.com/numpy/numpy)|BSD-3等|26-12|継続採用。固定seed信号・相関を利用。正解周期と誤検出の判定、拍換算は固有仕様|
|1,3,7,10 [CPython](https://github.com/python/cpython)|PSF-2.0等|26-12|unittest、ThreadPoolExecutor.map、base64採用。候補順と適応探索の依存関係だけ自前で接続|
|7 [monolith](https://github.com/Y2Z/monolith)|0BSD|26-12|外部参照の単一化用。生成時に直接埋込可能なので不要|
|8 [GNU coreutils](https://github.com/coreutils/coreutils)|GPL-3+|26-12|installの番号付きバックアップ採用。対象3本と予行のみラップ|
|9 [shtab](https://github.com/tqdm/shtab)|MPL-2.0 (PyPI)|26-12|argparseから静的bash/zsh/fish生成に採用。利用者の追加依存なし|

## 1.5.0 実比較

- gifski（外部CLI）は160×90・12fps・1秒で品質指定100なら4形式中最小、82ならWebPが小さかった。GIF最適化を自作する必要はない。既定3形式は維持。
- pixelmatch 7.1.0（ISC）＋[pngjs](https://registry.npmjs.org/pngjs/7.0.0) 7.0.0（MIT）を比較専用に取得。414×794の6例で起動・出力込み各3回の中央値は263〜348ms、shot-deltaは369〜446ms。黒1画素はpixelmatchだけ、RGB各13差の20角はshot-deltaだけが検出。既定値での用途差があり、領域一覧と除外指定を使うため移行しない。
- 精度比較の代わりに実施した自ツール単独の未調整セットは首位100%、誤検出10%（各20件）。同一波形の反復に限定した結果。

## 1.6.0 実比較

- [FFmpeg Filters](https://www.ffmpeg.org/ffmpeg-filters.html) のssimとacrossfadeを使用。比較するフレーム選択、予算との両立、周期を変えずに開始部のみ混合する処理をCLIが担当。SSIMとフェード曲線を新たに実装する必要はない。透過は[Pillow](https://pillow.readthedocs.io/en/stable/handbook/image-file-formats.html)で別途照合した。
- [odiff](https://github.com/dmtrKovalenko/odiff) 4.5.1、MIT。npmの@odiff/linux-x64を比較用に取得。414×794の6条件で高速だが既定で灰度差13と白のα差を見逃した。1px黒点は検出した。閾値や出力機能が異なるため速度だけでは置き換えられない。大判は既存処理を分割して作業メモリを削減。
- [shtab](https://pypi.org/project/shtab/) 1.14.2（MPL-2.0）のfish対応を使用。検証は[Debian fish](https://packages.debian.org/bookworm/fish) 3.6.0（GPL、同梱copyright参照）。[Pandoc](https://pandoc.org/MANUAL.html) 3.14のman出力を使用。補完とmanの利用時は生成用依存不要。

## 1.7.0 の採用判断

- [Pillow ImageChops](https://pillow.readthedocs.io/en/stable/reference/ImageChops.html) のdifferenceとlighter、標準reで閾値処理と水平ラン抽出を実施。shot-deltaはNumPyの起動を省き、近接条件と無視領域は維持。既存の6ケースで検出一致、処理全体の代表値460.5→259.0ms。
- [FFmpegフィルタ](https://ffmpeg.org/ffmpeg-filters.html) のsplit・trim・ssimで最大4候補ずつ処理。独自指標を増やさず45候補のJSON一致、6.315→3.606秒。loudnormも同じFFmpegで明示時だけ利用。
- [AVIF muxer](https://ffmpeg.org/ffmpeg-formats.html#avif) と [libaom-av1](https://ffmpeg.org/ffmpeg-codecs.html) を既存FFmpeg 8.1.2で確認。libsvtav1とlibrav1eも一覧にあるが、今回の検証対象はlibaomのみ。1.7.0時点では透過用の第2ストリームは未実装。MP3比較は同じ配布物のlibmp3lameと[write_xing](https://ffmpeg.org/ffmpeg-formats.html#mp3)を利用。
- [標準unittest](https://docs.python.org/3/library/unittest.html#command-line-interface) のテスト名指定で日常実行を短縮。新規パッケージの取得・常設なし。

## 1.8.0 の採用判断

- [FFmpeg AVIF muxer](https://ffmpeg.org/ffmpeg-formats.html#avif) の2映像入力、[alphaextract](https://ffmpeg.org/ffmpeg-filters.html#alphaextract) と [setts](https://ffmpeg.org/ffmpeg-bitstream-filters.html#setts) を採用。8.1.2で透過と40/130/70msの同時復号を確認。別エンコーダ導入は不要。
- [psutil](https://psutil.readthedocs.io/stable/) は検証環境で自己PIDを取得できず、標準wait4の最大RSSと実行時間を使用。ツリーの瞬間ピークは未確定。
- [loudnorm](https://ffmpeg.org/ffmpeg-filters.html#loudnorm) で出力を再解析。既存の [NumPy 相互相関](https://numpy.org/doc/stable/reference/generated/numpy.correlate.html) で短いMP3の復号遅延を測った。新規依存なし。
- [Pillow Image](https://pillow.readthedocs.io/en/stable/reference/Image.html) の形式識別をPNGで直接利用。全形式辞書の取得を避け、PNG入力区間が75.1から35.9msに短縮。既存の透過判定と領域集計を維持。

## 1.9.0 の調査と採用判断

- [ImageMagick compare](https://imagemagick.org/script/compare.php/) と [FFmpegの複数入出力](https://www.ffmpeg.org/ffmpeg.html) を確認。領域別の報告や入力ごとの予算探索を維持するため、[pathlib](https://docs.python.org/3/library/pathlib.html) と既存単体処理で集計する。
- [SciPy find_peaks](https://docs.scipy.org/doc/scipy/reference/generated/scipy.signal.find_peaks.html) のピーク間距離では長さが異なる音声区間の重複を判定できない。既存順位に区間端の比較を追加した。SciPyの追加依存なし。
- Python標準の [tomllib](https://docs.python.org/3.11/library/tomllib.html) と [argparse](https://docs.python.org/3/library/argparse.html) を利用。TOMLの読み込みに限りPython 3.11以上が必要。
- [libwebp cwebp](https://developers.google.com/speed/webp/docs/cwebp)（WebP Project、BSD系）の near_lossless と [PillowのWebP保存](https://pillow.readthedocs.io/en/stable/handbook/image-file-formats.html#webp) を併用して実測。線画と文字の2例で near 60 は SSIM 0.99995 以上。静止画経由の費用と透過検証を残すため、実験用のみ。新規ダウンロード、大型導入の提案なし。

## 1.10.0 の調査と採用判断

- [cwebp](https://developers.google.com/speed/webp/docs/cwebp) の near_lossless を静止画ごとに適用し、既存のPillow再符号化と[FFmpeg SSIM](https://ffmpeg.org/ffmpeg-filters.html#ssim)で4入力を比較した。比較表の列は入力、方式、容量B、SSIM、符号化ms、α差画素数、最大α差。写真風で容量増、透過線画でα差があり採用を見送った。
- 代表画像は[PillowのPNG保存](https://pillow.readthedocs.io/en/stable/handbook/image-file-formats.html#png)と[HTML details](https://developer.mozilla.org/en-US/docs/Web/HTML/Reference/Elements/details)を採用。既存の予算判定と組み合わせ、再生停止を自動判別できなくても静止画を開ける。
- 音源の一括処理は[Python argparse](https://docs.python.org/3.12/library/argparse.html)と既存のFFmpeg経路を利用。入力ごとの候補なし・失敗と終了値をCLI側で集計。出力保護には[pathlib](https://docs.python.org/3/library/pathlib.html)を使用。新規依存なし。

## 1.11.0 の調査と採用判断

- [GNU Parallel](https://www.gnu.org/software/parallel/parallel.pdf#page=32) の --retry-failed はジョブ単位。現在の一括処理は1ジョブ内に成功と失敗が混在するため、[Python json](https://docs.python.org/3/library/json.html) と各CLIの列挙・保存処理で元番号とファイル名を照合する。コマンド文字列は保存しない。
- [Media Queries](https://www.w3.org/TR/mediaqueries-5/#prefers-reduced-motion) と [CSSOM View](https://drafts.csswg.org/cssom-view/#dom-window-matchmedia) によるブラウザー標準の設定検出を採用。[Playwright](https://playwright.dev/docs/api/class-page#page-emulate-media) で動的変更も検査した。
- [FFmpeg showwavespic](https://ffmpeg.org/ffmpeg-filters.html#showwavespic) を採用。時間方向の振幅を比較するため、スペクトル表示は追加せず、既存の復号サンプルを候補区間に切って入力する。
- [Playwright HTML reporter](https://playwright.dev/docs/test-reporters#html-reporter) はテスト結果をディレクトリにまとめる用途。既存のPillow画像を [base64](https://docs.python.org/3/library/base64.html) で直接HTMLに埋め込む方が、単体配布と既存の領域番号を両立できる。
- 同周期の別開始点は既存の自己相関・局所類似度とWAV再読込を再利用。追加37件を得たが最大段差は増加。追加依存・大型導入の提案なし。

## 1.12.0 の調査と採用判断

- [FFmpeg trim](https://ffmpeg.org/ffmpeg-filters.html#trim) のフレーム区間を採用。[ffprobe](https://ffmpeg.org/ffprobe.html) で得た表示時刻から対象を決め、可変長の境界コマも含めて既存の予算探索に渡す。連番・アニメ画像は既存のPillow経路を利用。
- [silenceremove](https://ffmpeg.org/ffmpeg-filters.html#silenceremove) は先頭判定を両側から適用。途中の長い休符で探索を打ち切らずに済む。追加の音声解析依存なし。
- shot-delta は既存 --merge-gap を利用。3本の排他指定には [argparse](https://docs.python.org/3/library/argparse.html) を使用。
- 計測は [hyperfine](https://github.com/sharkdp/hyperfine) 2.0.0（MIT / Apache-2.0）で実施。実行時の必須依存には含めない。今回の追加取得・再配布なし。

## 1.13.0 の調査と採用判断

- 動画は [FFmpeg crop](https://ffmpeg.org/ffmpeg-filters.html#crop) を RGBA 変換後に適用し、奇数座標も扱う。画像は既存の [Pillow crop と resize](https://pillow.readthedocs.io/en/stable/reference/Image.html) を利用。幅探索時の再デコードを避けるため縮小は従来の LANCZOS のまま。
- 成分別の許容差は [ImageChops](https://pillow.readthedocs.io/en/stable/reference/ImageChops.html) と point で処理。既存の乗算済みアルファ・領域統合・メモリ節約を維持できる。
- [scikit-learn calibration_curve](https://scikit-learn.org/stable/modules/generated/sklearn.calibration.calibration_curve.html) は確率区間を対象とする。今回は順位別の実測件数が必要なので、既存の評価用合成器と NumPy で集計。新しい学習器や依存の追加なし。[NumPy Generator](https://numpy.org/doc/stable/reference/random/generator.html) は頑健性試験でも再利用。

## 1.14.0 の調査と採用判断

- [FFmpeg setpts・reverse](https://ffmpeg.org/ffmpeg-filters.html#reverse) は動画の時刻変更・反転に使える。reverse は区間全体のバッファを必要とし、既存の生RGBA転送では時刻を別管理している。連番と動画で同じ処理を行えるよう、読み込み済みのコマと表示時間を一緒に反転し、時刻を倍率で換算する。
- [FFmpeg aloop](https://ffmpeg.org/ffmpeg-filters.html#aloop) で圧縮前に処理済み区間を追加で N−1 回反復。WAV は [wave.writeframesraw](https://docs.python.org/3/library/wave.html#wave.Wave_write.writeframesraw) で同じPCMを N 回書き、全周期を再読込して照合する。圧縮音声の復号サンプル数は別に記録する。
- [Pillow Image.crop](https://pillow.readthedocs.io/en/stable/reference/Image.html#PIL.Image.Image.crop) で既存の比較用RGBA画像から前後を切り出す。領域の番号と余白は検出済み座標から決めるため、追加の画像解析エンジンは不要。
- 事前確認は既存の候補探索・差分計算を通し、ファイル保存の前で分岐する。補完とmanは同梱の [shtab](https://github.com/tqdm/shtab/blob/main/docs/use.md) と [Pandoc](https://pandoc.org/MANUAL.html) を継続利用。新規依存なし。

## 1.15.0 の調査と採用判断

- [Pillow の paste と alpha_composite](https://pillow.readthedocs.io/en/stable/reference/Image.html) を利用。shot-delta の除外矩形を切り出し内の座標に変換してから黒で置換する。anim-pack は形式ごとに背景処理を分けるとポスターや画質評価の基準も変わるため、RGBAの共通処理で合成する。[gifski](https://github.com/ImageOptim/gifski) は従来通り任意。半透明GIFの検査は緩めない。
- [FFmpeg の setpts と aloop](https://ffmpeg.org/ffmpeg-filters.html) を利用。既存の形式検査に、[NumPy rot90](https://numpy.org/doc/stable/reference/generated/numpy.rot90.html) による独立した回転結果との比較、復号した反復音声の各境界のRMS比較を加えた。CLIの優先順位は既存の [argparse](https://docs.python.org/3/library/argparse.html) と [tomllib](https://docs.python.org/3/library/tomllib.html) の組み合わせを実行して確認する。追加依存なし。

## 1.16.0 の調査と採用判断

- [Pillow](https://pillow.readthedocs.io/en/stable/handbook/image-file-formats.html) のAPNG・WebP保存と再読込、[gifski](https://github.com/ImageOptim/gifski) の --repeat、[CSS Animations](https://www.w3.org/TR/css-animations-1/) の反復回数と終了時の状態保持を使用。GIFの初回分だけCLI側で換算する。[FFmpeg](https://ffmpeg.org/ffmpeg-formats.html) のAVIF出力は -loop を受け付けるが、この環境のffprobeでは回数を区別できず、有限指定から除外した。
- 既存のPillow pasteで一覧の縮小前と注釈画像の描画後に除外範囲を塗る。HTMLは出来上がったPNGをそのまま使用。回転はFFmpegとNumPy rot90を比較。ステレオの継ぎ目はFFmpegで復号し、NumPyでチャンネル別に測定した。
- [JSON Schema Draft 2020-12](https://json-schema.org/draft/2020-12) を採用。既設の [python-jsonschema](https://python-jsonschema.readthedocs.io/en/stable/validate/) 4.10.3（Julian Bermanほか、[MIT](https://github.com/python-jsonschema/jsonschema/blob/main/pyproject.toml)）で手書きの型検査を置換した。テスト環境でのみ必要。実行時の新規依存・外部コードの同梱なし。

## 1.17.0 の調査と採用判断

- [FFmpeg filters](https://ffmpeg.org/ffmpeg-filters.html#acrossfade) の acrossfade で c1 と c2 を指定。VM版8.1.2で tri、qsin、hsin、qua、exp を実測。reverse は全体を逆転するため、素材共通の往復・間引きは既存フレーム列の添字で処理。
- [Pillow](https://pillow.readthedocs.io/en/stable/reference/ImageChops.html) の difference と既存のRGBA比較を継続。品質80〜95の合成JPEGで最大誤差27を測定しRGB許容差28を採用。比較エンジンの追加は不要。
- 既設の [GNU tar](https://www.gnu.org/software/tar/)、[gzip](https://www.gnu.org/software/gzip/)、[Coreutils](https://www.gnu.org/software/coreutils/) の sha256sum で配布物を作成・検算。既設の [Gitleaks](https://github.com/gitleaks/gitleaks) で格納前に検査。いずれも本体を配布物に含めない。新規の大型依存なし。

## 1.18.0 の調査と採用判断

- [Pillow の APNG](https://pillow.readthedocs.io/en/stable/handbook/image-file-formats.html#apng-sequences) は各コマの表示時間とループ数を指定できる。往復の折返し位置と間引き後の加算先は入力列に依存するため、既存の時刻列で決めてから渡す。
- [Python 標準の csv](https://docs.python.org/3/library/csv.html) の DictWriter で候補辞書を保存し、DictReader で読み戻してJSONと照合。カンマを含むパスの引用処理も任せられ、表処理ライブラリの追加は不要。
- [SciPy ndimage.label](https://docs.scipy.org/doc/scipy/reference/generated/scipy.ndimage.label.html) は構造要素で連結を定義する。既存の shot-delta は指定幅の空白をまたいで統合し、空白を除いた変更画素数も集計できるので継続使用。合成評価では下限6で変更24件中16件とノイズ24件中4件が残った。実画像への一般化は未確認。
- [Python doctest](https://docs.python.org/3/library/doctest.html) は対話形式のPython例を検証する。シェル例の終了値と生成ファイルも確認するため check_readme.py を継続使用。新規依存、外部コードの追加なし。
