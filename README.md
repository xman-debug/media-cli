# media-cli — 素材制作 CLI 3本セット

> Three media CLIs: anim-pack converts video/frames into loop assets within a byte budget, shot-delta detects changed regions between screenshots, and loop-finder finds seamless audio loop points. AI-assisted development.

動画・連番画像を容量予算内のループ素材へ変換する `anim-pack`、2枚の画像の差分領域を検出する `shot-delta`、音声からループ候補を探して書き出す `loop-finder` の3本セットです。各ファイルは単独で実行できる Python スクリプトで、共通の版数は 1.19.0（`--version`）です。

[用途別の実行例と結果の読み方](COOKBOOK.md) ｜ [変更履歴](CHANGELOG.md) ｜ [OSS調査](OSS-SURVEY.md)

> **AI-assisted development / AI支援で開発**: 本プロジェクトは AI の支援を受けて開発されました。生成されたコードと文書はテストで検証していますが、利用前に内容を確認してください。

## 依存関係

- Python 3（検証環境: 3.12）
- [Pillow](https://python-pillow.org/)（`anim-pack` / `shot-delta`。検証版 10.2.0）
- [NumPy](https://numpy.org/)（`loop-finder`。検証版 1.26.4）
- [FFmpeg](https://ffmpeg.org/) / `ffprobe`（PATH 上。動画・音声の読み書き、SSIM 計測。検証版 8.1.2。AVIF 出力には libaom-av1 と avif muxer が必要）
- 任意: [gifski](https://github.com/ImageOptim/gifski)（GIF 出力時のみ。無ければ GIF 候補を除外して警告）
- テスト時のみ: `make`、Python の `jsonschema`（JSON Schema 検査）
- 補完・man の再生成時のみ: 同梱の [shtab](https://github.com/tqdm/shtab) 1.14.2（MPL-2.0、`completions/deps/` にライセンス表示を同梱）と [Pandoc](https://pandoc.org/)

`--json` で標準出力を JSON に切り替えます。既存出力の置換は `--force` のみ。入力と同一の出力・出力ファイルのシンボリックリンクは拒否します。毎回空の出力先を推奨します（`--force` でも今回作らない旧ファイルは残ります）。各 `--help` も参照してください。

## ライセンス

MIT License（[LICENSE](LICENSE)）。同梱する shtab は MPL-2.0 で、`completions/deps/shtab-1.14.2.dist-info/licenses/LICENCE` にライセンス全文を保持しています。依存ライブラリ・外部ツールのライセンスは [OSS調査](OSS-SURVEY.md) を参照してください。

## 終了コード

|CLI|0|1|2|
|---|---|---|---|
|anim-pack|候補あり（予算外のみでも可）または dry-run 成功|候補ゼロ、実行失敗|入力・用法エラー|
|loop-finder|書き出し成功、事前確認成功、または候補なし|実行失敗|入力・用法エラー|
|shot-delta|変更なし|変更あり|入力・用法・処理エラー|

一括処理では1件でも失敗すれば2を優先する。通常の一括処理では失敗がなくても anim-pack の推奨なし、loop-finder の候補なし、shot-delta の変更ありが1件以上あれば1、その他は0。anim-pack の候補ゼロは一括では失敗扱い（dry-run を除く）。単発の候補選定は JSON の recommended も確認する。

## anim-pack

--jobs N は正整数で既定1（逐次）。幅ごとに最大N個の枚数候補を並列処理する。枚数候補は最大3個で、各候補の品質探索は順番に進む。並列時はメモリ使用量が増える。動画の --dry-run は読み取るパケット数に上限があり、特殊な多重化で枚数が過小になる可能性がある。

    ./anim-pack clip.mp4 --budget-mb 8 --width 480 --max-fps 24 --out assets --embed-html
    ./anim-pack frames --input-fps 15 --formats webp,apng,sprite --out demo --json

動画、GIF、WebP、APNG、連番をループ素材に変換。連番は直下の PNG/JPEG/BMP/GIF/WebP/APNG の各先頭画像を数字順、既定24fpsで使用。2〜240枚、合計4800万画素、60秒以内。動画は90度単位の回転情報を適用する。旧版と同じ向きが必要なら回転情報を解除したコピーを入力する。動画時刻を取得できない場合は警告して等間隔と仮定する。全枚数を維持し整数ミリ秒の境界が重ならなければ元の間隔を反映（original_timing）。間引き時は等間隔。max_display_error_ms は出力各枚の表示開始と対応元の表示開始の最大絶対差（ms、欠損時は推定、sprite はCSS指定値）。duration_error_ms は目標総時間から入力総時間を引いた値、uniform_max_error_ms は元枚数で等間隔と仮定した場合の最大境界差。

幅は原寸と指定上限の小さい方・75%・50%。総時間を維持して元枚数と上限fps（既定30）から最大枚数・約2/3・約半数を試す。WebP は可逆・品質82・56を試し、本体と指定された埋込HTMLの両予算に収まる品質から次の段階まで二分探索、APNG と sprite は可逆（表で100）。FFmpeg の対応エンコーダを確認し、WebP・APNGの書き出しと再読込は Pillow。重複フレームの自動統合などで検証に失敗した候補は除外。

    ./anim-pack frames --formats avif --input-fps 12 --keep recommended --embed-html --out avif-demo

AVIFは明示指定のみ。FFmpegのlibaom-av1とavif muxerが必要（8.1.2で検証）。無限ループ設定で出力。透過時は第2ストリームに可逆の灰色マスクを格納し、全枚の復号αをSHA256で照合する。等間隔との差が1msを超える場合は setts で各開始時刻と継続時間を指定する。ffprobeで動画ごとに枚数・寸法と全境界を検査し、1msを超えるずれは除外。間引き時は等間隔化する。CRF 30固定、YUV 4:2:0。表のquality 70は並べ替え用の目安。作業領域に一時データ（幅×高さ×3×枚数バイト、透過時は3を4に変更、並列時は各ジョブ分）が必要。モバイルブラウザでの再生・反復は未確認。

    ./anim-pack clip.mp4 --formats gif,webp --budget-mb 2 --keep recommended --out comparison

既定は webp,apng,sprite。GIF出力は `--formats gif` またはカンマ区切りで追加する。PATH に [gifski](https://github.com/ImageOptim/gifski) がなければ理由を warnings に出してGIFを除外する。GIFも100・82・56から予算内の品質を探索する。100でも減色を伴い、形式間の数値は同じ視覚品質を意味しない。候補ごとにPNG連番の一時領域が必要。

GIFは等間隔で生成し、Pillowで寸法・α・コマ数・指定した再生回数を確認する。各境界と総時間の許容差は10ms。半透明や可変間隔の素材は検査で除外される場合がある。通常変換のGIF候補には実測の decoded_duration_ms（整数）があり、fps はこれを使う。original_timing は全枚数・全境界が元の整数msと一致した場合のみ true。実際の端末上の再生速度は未確認。

予算は MiB（既定8、1 MiB = 1048576バイト）。sprite はシート各辺4096pxをツール上限とし、超過候補を警告して除外。容量は PNG と CSS の合計。既定では全有効候補を保存し、既定では予算内で fps、幅、品質、最後に小容量の順に選ぶ（表の *、JSON の recommended）。予算超過のみなら null で終了0、有効候補ゼロなら1。--embed-html は推奨がある場合に preview.html を生成。sprite は CSS と PNG を同じ場所に置き、拡張子を除いたファイル名を div のクラスに指定する。

    ./anim-pack clip.mp4 --budget-mb 6 --embed-budget-mb 7 --keep top3 --json

--embed-budget-mb は --embed-html も有効にする。素材予算を満たす順に HTML を生成し、data URI を含む実サイズ（embed_bytes）も指定 MiB 以内の最上位を選ぶ。未測定の候補にはこのキーがない。--keep all が既定。recommended は推奨だけ（なければ0件）、topN は推奨優先で残りを順位順に最大N件保存する。例は top3。候補一覧の kept が今回の保存有無。過去の候補を整理する機能はない。

本ツールは容量探索と再検証、独立プレビュー用です。実機ブラウザでの WebP・APNG・CSS 再生やメモリ上限は未確認です。

    ./anim-pack clip.mp4 --dry-run --json
    ./anim-pack clip.mp4 --prefer quality --keep recommended
    ./anim-pack clip.mp4 --prefer balanced --formats webp,sprite --json

--dry-run は出力先を作らず、入力と初期候補を表示する。動画ではフレーム情報を読む。JSON は dry_run=true、input（file, width, height, frames, duration_ms）、candidates（各 file, format, width, height, frames, fps, quality）、warnings のみ。追加のWebP・GIF品質、容量、推奨、保存可否は実変換で決まる。

--prefer smooth は既定の滑らかさ優先。quality は幅、品質、fpsの順で優先し、同点なら小容量を選ぶ。small は予算内で素材のバイト数が最小の候補を選び、同点なら滑らかさ優先。品質は保存設定値で、異なる形式間の見た目を測定した値ではない。

`--prefer balanced` は両予算を満たす候補で SSIM×0.75＋（候補枚数÷探索上限枚数）×0.25 を最大化する。同点なら枚数、幅、小容量の順。重みは目安で、半分の枚数に落とすには約0.167のSSIM改善が必要。従来の3モードの順位には影響しない。

通常変換では最大4候補を1回のFFmpeg起動で計測し、候補ごとに独立したssimの集計値を使う。一括計測失敗時は個別に試す。先頭・中央・末尾の最大3枚を対応元と白地RGBで比較。比較寸法は元画像の長辺を最大512pxに収め、各辺最低8px。縮小による劣化を含み、動きや再生時刻のずれは含まない。計測不能時は警告し、balancedでは計測済み候補を優先する。透過は縮小・間引き後の各コマと復号αが違う候補を除外する。FFmpeg経由の動画入力はRGBAへ復号できた情報の範囲で検証する。

## shot-delta

    ./shot-delta before.png after.png --out review --threshold 12 --min-area 6 --merge-gap 3 --json

同寸の2枚から、修正後に枠を描いた marked.png と変更周辺を左右に並べた changes.png を生成。後者は5pxの余白付きで大きな領域を縮小する。完全透明の色を無視するためアルファ乗算後の RGBA 各成分の最大絶対差を使う。閾値を超える画素を縦横それぞれの空白が指定px以内なら統合（0でも斜め隣接を含む）。統合後の変更画素数が最小面積未満なら除外。上の例が既定値。1px単位なら --threshold 0 --min-area 1 --merge-gap 0。

座標は左上原点の x,y と幅・高さ。changed_ratio は除外後の変更画素数÷全画素数（0〜1）。終了は **0 変更なし、1 変更あり、2 エラー**。寸法違いは既定でエラー。--allow-resize は両画像の幅と高さをそれぞれ小さい方に合わせる。縦横比が変わる場合があり、座標は縮小後の comparison_size 基準。メモリ保護のため各入力1600万画素かつ各辺32768pxまで。超える場合は事前に分割または縮小する。連鎖した近接箇所は一領域になる。変更画素数の多い順（同数は上、左の順）に --max-regions 500 件まで一覧・枠・切り抜きを作る。--per-image 40 件ごとに changes.png、changes-002.png … に分割（1〜150）。以上は既定値。region_count と変更画素統計は表示上限適用前。shown_count は掲載数、pages は今回生成した一覧画像名。従来の全領域表示には --max-regions を総数以上にする。こちらは取得済み画像の比較を担当します。

    ./shot-delta before.png after.png --ignore-rect 0,0,414,44 --ignore-rect 10,70,40,20 --json

--ignore-rect x,y,w,h は複数指定可。比較画像の左上から非負の整数座標、正の幅と高さを指定する。右端と下端のはみ出しは切り捨てる。除外は差分判定のみで、一覧の原画像には写る。

## loop-finder

--bpm-range MIN-MAX（例 90-130）は1周4拍と仮定したBPM（240÷長さ秒）で、秒数条件と両方を満たす範囲から探索する。正の整数・小数で両端を含む。既定は制限なし。実際の拍を解析しないため、同じ曲でも選んだ周期で表示が変わる。範囲に候補がなければ書き出さない。

    ./loop-finder bgm.ogg --min-sec 1 --max-sec 30 --crossfade-ms 20 --top 5 --out loop.wav --json

先頭の音声ストリームを FFmpeg でデコード。上記は既定値。候補の開始秒、終了秒（含まない）、長さ秒、スコアを表示。JSON にはサンプル位置も含む。良い候補なしは終了0、recommended と output が null でファイルは書き込まない。既存ファイルは消えないので判定には今回の結果を使う。

    ./loop-finder bgm.ogg --search-start 10 --search-end 50 --export-top 3 --out demo.wav --json

--search-start 以上 --search-end 未満の秒範囲（既定は全体）に境界照合・フェード用の続きも収める。終了指定が末尾を超える場合は末尾まで。位置は原音基準。--export-top N（1〜50）は単一出力に代えて、候補がある分だけ最大N本を demo-01-0.987654.wav のように保存。--top がN未満ならNに拡張する。JSON の outputs は順位・スコア・パス・音声情報、output は第1位の音声情報。

左右を独立に扱い、間引き時に区間平均を取り、FFT 自己相関の山から元レートで周期を絞る。全体の反復一致度0.48以上、境界付近の一致度0.7以上を採用。重みは全体60%、境界40%。比較可能な長さが1周期未満なら不足割合×0.05を減点。比較範囲が窓2個分または周期の1/8を下回る場合は全体一致度0.9以上を要求。短い候補の整数倍（割り戻して±2ms）で得点差が0.14以内なら短い候補を優先。ただし長い候補だけが0.995以上なら減点しない。同点も短い周期優先。異なる周期ごとに最大1件。強い反復がない曲、イントロが長い曲、高域中心の音、ほぼ1周期しかない音は見逃し得る。純音では倍数周期も候補になる。聴感や拍位置は保証しない。

既定は従来の --crossfade-ms 20。代わりに --seam-ms を指定すると、FFmpeg acrossfade を使う。併用不可。seam_jump_before は無加工区間、seam_jump_after は保存後の復号音声について末尾と先頭の絶対差のチャンネル最大値を表す。短い瞬間の指標なので聴感の改善は保証しない。

フェードは最短長未満とし、0で無効。終了点の続きから冒頭へ線形に混ぜて周期を維持する。終了後に比較窓（64サンプル、フェード長、最短長の半分と0.25秒の小さい方、の最大値）が必要。既定出力は元レートの16bit PCM WAV。正規化なし。丸めと範囲外のクリップあり。モノラル・ステレオ、192kHz以下、5分かつ各ch 1500万サンプル以内。全体をメモリに展開する。

    ./loop-finder bgm.wav --seam-ms 20 --json
    ./loop-finder beat.wav --min-sec .45 --max-sec .55 --loudnorm --json

`--loudnorm` は検出後の各出力にFFmpegの1パス音量正規化を適用する。目標は-16 LUFS、真のピーク上限は-1.5 dBTP、LRAは11。混合の後、圧縮の前に元レートと区間長に戻す。短い音声や圧縮後の目標到達は保証しない。MP3の位置は復号後のサンプル基準。Xing情報がないと先頭遅延や末尾の余白が残り得る。
    ./loop-finder bgm.wav --format ogg --out demo.ogg --export-top 3 --json

--format wav|ogg|mp3 は既定wav。--out 省略時は loop.選択拡張子。圧縮にはFFmpegの libvorbis または libmp3lame が必要。元レートとチャンネル数を維持し、圧縮後のサンプル数は変わる場合がある。peak は出力の最大絶対値、rms は全サンプル・全チャンネルの二乗平均平方根（線形、フルスケール1）。圧縮音声は再復号して計測する。変換前に16bitの上下限に達するか復号ピークが1以上なら、クリッピングの可能性を標準エラーにも表示する。音量の自動補正はしない。mp3 出力時はブラウザの `<audio loop>` 再生で継ぎ目に無音ギャップが入る旨を警告し、wav と WebAudio によるサンプル単位ループを推奨する。

## 入力検査

画像はPillow登録拡張子、動画はmp4/mov/mkv/webm/avi、音声はwav/mp3/ogg/flac/m4aについて検出形式との矛盾を拒否する。同じコンテナ群の違いは検出できない。anim-packとshot-deltaの入力は各辺32768pxまで。anim-pack で合計4800万画素を超える場合は自動縮小して警告を出す（240フレーム上限は維持）。空・破損などの入力エラーは終了2。anim-pack の --dry-run では全画素の復号検査を省く。

## 困ったとき

- 推奨が null のときは warnings を確認する。anim-pack では素材予算と埋込予算を別々に確認し、幅や最大fpsを下げる。候補の予定は --dry-run で確認できる。
- shot-delta が終了1なら変更あり。時計は --ignore-rect で除外し、寸法違いなら同じサイズで再撮影するか --allow-resize を指定する。
- loop-finder が倍周期を選ぶ場合は --max-sec を狭める。候補がなければイントロを --search-start で外し、終了点の後にも比較用の音を残す。
- 圧縮に失敗したら拡張子と --format の一致、ffmpeg -encoders、対応レートを確認する。元レートで保存できない場合は WAV を選ぶ。
- 既存出力で止まったら新しい --out を使う。上書きしてよい場合だけ --force を付ける。

## テスト

    python3 test_tools.py -v

回転試料の生成には FFmpeg の -display_rotation と libx264 を使用。素材は一時ディレクトリに生成。個別には末尾に Anim、Shot、Loop、InvalidInputs、RandomInputs のいずれかを指定。

### shot-delta の文字差の目安
白地の「Screen 123」（Pillow 10.2.0既定フォント）で、濃い文字（灰度50）の横1pxずれは249画素。白255に対し灰度243の文字は0画素、235なら109画素。既定では差12ちょうどまで無視し、13以上でも統合後6画素未満なら除外する。薄い縁も確認する場合は --threshold 4 --min-area 1 を試す。画素数はフォントや描画環境で変わる。

## --json の出力仕様

通常結果はオブジェクト1個。int は整数、number は整数を含む数値、string は文字列、bool は真偽値。T[] は配列、A | B はいずれか。任意と書いたキー以外は必須。エラー時の診断は標準エラーへ出る。

### anim-pack

- 通常変換の prefer は string。ルートの int は duration_ms, budget_bytes。number は duration_error_ms, uniform_max_error_ms。embed_budget_bytes は int | null、warnings は string[]、candidates は候補[]、recommended は候補 | null。
- 候補の string は file, format。int は frames, width, height, quality, bytes。number は fps, max_display_error_ms。ssim, balanced_score は number | null。bool は original_timing, recommended, kept。埋込サイズを評価した候補だけ embed_bytes（int、任意）を持つ。

### shot-delta

- ルートの status は string、comparison_size は [int, int]（幅、高さ）、changed_ratio は number。int は changed_pixels, region_count, shown_count。ignore_rects は手動指定順（プリセット分は末尾）の [x,y,w,h] の配列。pages は string[]、regions は領域[]。
- 領域の x, y, width, height, pixels はすべて int。--export-regions では number（1始まり）と crop も付く。crop の x, y, width, height は比較画像上の整数で、before, after はPNGファイル名。

### loop-finder

- ルートの status は string、candidates は候補[]、recommended は候補 | null、output は音声情報 | null、outputs は保存結果[]、warnings は string[]。
- 候補の start_sample, end_sample は int、start, end, length, score, bpm は number。
- 音声情報の repeat, requested_samples, samples, rate, channels, crossfade_samples は int、seconds, peak, rms, seam_jump_before, seam_jump_after は number、format は string、clipping は bool。保存結果は音声情報の全キーに file（string）、rank（int）、score（number）を加えたもの。

## 実行例と標準出力の抜粋

32×24の単色RGB連番4枚（赤成分0, 60, 120, 180）を使った例。PNG容量は環境で変わり得る。

    ./anim-pack frames --formats sprite --input-fps 10
    * sprite 10.0 32 100 1.0 685 0 sprite-32-4-100.png

同じ連番の先頭2枚を比較した例（終了1）。

    ./shot-delta frames/0.png frames/1.png
    変更あり 768px (100.00000%) 1領域（表示1件、1枚）
    #1 x=0 y=0 32×24 768px

16kHzモノラルの乱数波形8000サンプルを8回繰り返した例。

    ./loop-finder beat.wav --min-sec .45 --max-sec .55
    書き出し完了
    開始秒 終了秒 長さ秒 スコア BPM(4拍) 信頼度(合成音の順位別周期正解率)
    0.0 0.5 0.5 1.0 480.0 96.25%
    loop.wav 16000 Hz 1 ch 8000 samples

## 利用OSS
Python (PSF)、NumPy (BSD)、Pillow (HPND系、WebPはlibwebp/BSD)、FFmpeg・ffprobe（ビルドにより GPL v2以降など）を利用します。導入は GNU coreutils (GPL v3以降)、補完生成は shtab (MPL 2.0)。各プロジェクトの著作者・ライセンスとリンクは [OSS調査](OSS-SURVEY.md) を参照してください。

### ステータスバーの除外

    ./shot-delta before.png after.png --ignore-preset statusbar --allow-resize

--ignore-preset statusbar は比較後の全幅、上端から高さ×44/794を四捨五入相当（Python round、最低1px）で除外する。414×794なら44px。--ignore-rect と併用可。除外指定時の縮小は境界をまたぐにじみを抑えるためBOX、通常はLanczos。非整数倍率では元の境界と1画素程度ずれることがある。

### anim-pack 動画入力の実測
FFmpeg 8.1.2、冒頭の映像ストリームを使用。数字は dry-run と実変換の枚数。コンテナが同じでもコーデックや復号環境で異なる。

|入力|映像|予定 / 実測|出力確認|
|---|---|---|---|
|WebM|VP9|8 / 8|WebP|
|MOV|MJPEG|8 / 8|WebP|
|MKV|FFV1|8 / 8|WebP|
|AVI|MPEG-4 Part 2|8 / 8|WebP|
|MP4|MPEG-4 Part 2|12 / 12|既定候補|
|MKV 可変間隔|FFV1|4 / 4|sprite, APNG|
|MPEG-TS 音声混在|MPEG-2 Bフレームあり|25 / 25|sprite|
|MOV 音声のみ / MKV 破損|映像なし / 読取不可|終了2|対象ストリームなし / ffprobeの診断を1行表示|

## 導入・補完
GNU coreutils 環境で `./install.sh --dry-run ./local-bin` で確認し、`./install.sh ./local-bin` で実行ファイル3本をコピーする。既存ファイルは .~1~ などへ番号付きで退避する。PATH、依存ライブラリ、補完設定は変更しない。

プロジェクト直下からbashでは `for f in completions/*.bash; do source "$f"; done`、zshでは `fpath=("$PWD/completions" $fpath)` を設定してから `autoload -Uz compinit && compinit`。fishでは `for f in completions/*.fish; source $f; end`。同梱のshtab 1.14.2とPATH上のPandocで `python3 -B completions/build.py` を実行すると補完と man/*.1 を再生成する。閲覧例は `man -l man/anim-pack.1`。回帰テストは `python3 -B -m unittest test_tools`、固定seedの周期評価は `python3 -B eval_loop.py`。


### JSON Schema とテスト

通常・dry-run・一括の標準出力用に [anim-pack](schemas/anim-pack.schema.json)、[shot-delta](schemas/shot-delta.schema.json)、[loop-finder](schemas/loop-finder.schema.json) のJSON Schema（Draft 2020-12）を同梱。テストでは Python の jsonschema（Draft202012Validator、確認版4.10.3）が必要。CLI単体の実行時には不要。失敗リストの保存ファイルは対象外。

日常は `make test-fast`、リリース前は `make test` または `python3 -B -m unittest test_tools`。短縮版は形式別・大規模・乱数試験などを省きます。全件では gifski と FFmpeg 各コーデックを用意してください。AVIF の検査は libaom-av1 または muxer がない環境でスキップします。

## 一括処理

    ./shot-delta --batch before after --out comparisons
    ./anim-pack --batch frames clip.mp4 --formats apng --budget-mb 1 --keep recommended --out deliveries
    ./loop-finder --batch bgm.wav beat.wav --min-sec .45 --out loops

3本とも1件の失敗後も続行し、標準出力に要約JSON（total、failed、items）を返す。失敗ありは終了2。開始前の用法エラーや列挙不能、比較対象ゼロはJSONなし。入出力は別の場所を指定する。

- shot-delta は2ディレクトリ直下の通常ファイルを名前順に同名比較する。片側欠落や非画像もエラーに数える。各結果は出力先の下の元ファイル名のフォルダに保存。全一致0、差分あり1。changed と unchanged は件数。標準エラーの最大変更率は成功分の最大値で、全失敗時は算出不可。
- anim-pack は指定順に0001、0002等へ保存し、標準エラーに要約表も出す。共通の予算を各入力に適用。全件推奨あり0、推奨なしを含む場合1（no_match 件）、変換失敗は2優先。--dry-run は推奨判定と保存を省く。--jobs は入力内の並列数。
- loop-finder は指定順に loops/0001/loop.wav 等へ保存する。一括時の --out は親ディレクトリ（既定 loops）。--format と --export-top も使用可。items の status は ok、no-match、error。事前確認で解析できた項目は候補の有無にかかわらず dry-run となるため、候補の有無は recommended で確認する。outputs の file は実行場所基準。全件成功0、候補なしを含むと1（no_match 件）、失敗ありは2。

一括では出力先の親を含むリンクや入力との重複を拒否する。既存ファイルの置換は --force が必要。前回の余分なファイルは消さない。入力順を変えたら新しい出力先を使う。

## 代表画像を添える

    ./anim-pack frames --formats apng --poster --embed-budget-mb 1 --out preview --json

--poster は入力の中央コマ（偶数枚なら後側）を元の寸法で poster.png に保存する。JSONの poster に file、frame（0始まり）、bytes を記録。素材の --budget-mb には含めず、推奨なしでも保存する。--dry-run は保存しない。--embed-html または --embed-budget-mb 指定時は --poster の有無にかかわらず preview.html に中央コマのPNGを埋め込み、Base64と表示用コード込みの全体をHTML予算で判定する。動きを減らす設定（prefers-reduced-motion: reduce）では静止画だけを表示し、設定変更にも追従する。img の読込失敗時は自動表示。動かない場合やspriteの場合は「再生できない場合は静止画を表示」を開く。

## 設定と候補の選び方（1.9.0）

3本とも `--config 設定.toml` で指定したときだけ設定を読む（Python 3.11以上）。ツールごとに別ファイルを使い、セクションを付けず、--help に列挙されたキーをそのまま書く。たとえば anim-pack 用の設定は次のようになる。

```toml
formats = "webp,apng"
budget-mb = 2
keep = "recommended"
```

このファイルを指定しても `--budget-mb 4` があれば4 MiBを使う。shot-delta では `threshold = 20`、loop-finder では `top = 3` などが使える。未知のキー、配列、真偽値はエラー。入力・出力先・--force はCLIでのみ指定する。

loop-finder の `--non-overlap` は高順位の区間から採用し、採用済み区間と重なるものを除く。`--min-gap-sec 0.25` はさらに区間の端から端まで0.25秒以上空ける（単独指定可）。--export-top にも適用し、件数が指定より少なくなることがある。未指定なら従来順位を使う。`python3 -B eval_diversity.py` で固定20例の上位5を評価できる。

WebP の near-lossless（cwebp、Pillow 10.2.0で測定）は、線画と文字の合成例では near-lossless 60 が可逆より約41〜51%小さかった一方、写真風では可逆より大きく、透過線画ではα値に差が出たため未採用です。

## 失敗した入力だけを再実行する

    ./loop-finder --batch bgm.wav take.wav --out retry --save-failed errors.json

take.wav が欠けていれば終了2。ファイルを元の場所に戻し、次を実行する。

    ./loop-finder --batch bgm.wav take.wav --out retry --retry-failed errors.json

3本共通。--save-failed は入力の絶対パス列と失敗した番号（shot-delta はファイル名）をJSONに保存する。入力フォルダと出力先の外に置く。--retry-failed は同じ入力順で使い、設定と出力先も再指定する。成功分は触らず、上例では retry/0002 を使う。再失敗を保存する場合は別名で --save-failed を併用する。空一覧なら処理0件。変更あり・推奨なしは失敗に含めない。--dry-run との併用不可。既存ファイルの置換には --force が必要。

## 候補と差分を画像で確認する

    ./loop-finder bgm.wav --waveform --top 2 --out listen.wav --json
    ./shot-delta before.png after.png --html-report --out review --json

--waveform は全候補の元区間を listen-01-wave.png などに保存。FFmpeg showwavespic を使い、ステレオは上下に分ける。各画像の横幅がその候補の全長を表す。JSONは candidates[].waveform、一括は items[].waveforms。候補なしなら画像なし。
--html-report は review/report.html に赤枠画像、変更前後と座標一覧を埋め込む。一括は各ペアの出力先に保存。表示上限は --max-regions に従う。比較から除外した画素も画像には残る。

### 同じ周期で別の開始点を試す評価

`python3 -B eval_diversity.py` は固定20例で、通常の非重複候補を残して別開始点で空きを埋める実験も行う。間隔0秒で24件から61件、0.25秒で23件から60件に増えた。20ms混合後の最大端点差はどちらも増えたため、実験は評価スクリプト限定。

生成した埋込HTMLはブラウザで開いて再生を確認してください。実機の検証は別途必要です。

## 区間と表示の指定

    ./anim-pack clip.mp4 --start 0.1 --end 0.4 --formats sprite --embed-html --verbose --json
    ./loop-finder beat.wav --min-sec 0.31 --max-sec 1.1 --trim-silence --quiet --json
    ./shot-delta before.png after.png --merge-gap 6 --verbose --json

anim-pack の開始・終了は入力先頭からの秒数。省略した側は先頭または末尾。終了時刻は含まず、境界にかかるコマは表示時間を短縮する。動画・アニメ画像・連番に共通で、元の入力枚数・画素制限は残る。区間は入力内かつ60秒以内、出力は2コマ以上が必要。--dry-run で候補を確認できる。

loop-finder は --trim-silence で探索範囲の両端の無音を除く。FFmpeg の判定閾値は -50 dB。小さな音まで詰まる場合は外す。途中の休符を残し、候補時刻は元音源基準。全無音は候補なし。shot-delta の --merge-gap は空白の許容幅で既定3px。

3本とも --quiet は通常表示・警告・一括集計表を抑える。エラーと --json / --batch のJSONは残る。--verbose は処理条件を標準エラーに追加。両者の同時指定は不可。

### 無音の影響の再評価

無音の影響だけを再評価するには `python3 -B -c 'import eval_loop; eval_loop.silence()'` を使う。各行は種類、処理前、処理後の順で、noise のみ誤検出数、他は正解数（各5件）。

## 切り抜き、成分別の許容差、周期の信頼度

    ./anim-pack clip.mp4 --crop 28:20:2:2 --aspect 1:1 --formats sprite --out square --json

回転適用後の左上を原点に、--crop 幅:高さ:X:Y をピクセルで指定。範囲外はエラー。--aspect 幅:高さ は指定比を厳密に保てる最大の整数寸法で中央を切り抜く。余りが奇数なら右・下を1px多く削る。各指定は単独でも使える。元入力の上限は維持。dry-run の input 寸法は切り抜き後。予算探索の縮小時に高さを丸めるため比率に端数差が出る。

    ./shot-delta before.png after.png --threshold-rgba 60,12,12,12 --out colors --json

--threshold-rgba は R,G,B,A 順の整数（各0〜255）。--threshold より優先。アルファ乗算後、どれか1成分でも許容差を超えると抽出。例の赤だけが60違う画像は変更なし。

    ./loop-finder beat.wav --min-sec .45 --max-sec .55 --top 1 --out sample.wav --json

confidence は合成音100件で返った候補の順位別周期正解率（基本周期±2ms）。首位77/80、2〜5位2/282、6位以降は null。候補なしは集計外。score は従来の並べ替え用。探索条件を変えても参照値は固定で、個々の曲の成功確率や聴感を示さない。`python3 -B eval_confidence.py` の別シード100件では首位74/81、2〜5位5/284。

## 保存前に動き・音・差分を確認する

    ./anim-pack frames --input-fps 10 --speed 2 --reverse --formats apng --out motion --dry-run --json
    ./loop-finder beat.wav --min-sec .45 --max-sec .55 --repeat 3 --out triple.wav --dry-run --json
    ./shot-delta before.png after.png --export-regions --padding 12 --out pieces --dry-run --json

いずれも dry_run=true で出力先を作らない。合成例では逆順の4コマが計200ms、音声の recommended.requested_samples は24,000（16kHzで1.5秒）、差分の regions[0].crop は画像端で余白を制限した414×794pxになる。差分ありは終了1。保存するには --dry-run を外す（COOKBOOK.md 参照）。

- anim-pack の --speed は正の倍率（既定1）。区間選択後、--reverse で各コマと表示時間を一緒に逆順にし、各表示時間を倍率で割る。元の区間と変更後はそれぞれ60秒以内。出力形式や枚数制限によってタイミングに端数差が出る。
- loop-finder の --repeat は処理済み区間の総再生回数（正の整数、既定1）。各出力は5分かつ1チャンネルあたり1,500万サンプル以内。requested_samples は反復後の予定数で、圧縮時は復号後の samples と異なる場合がある。事前確認では書き出し対象の候補に予定数が付き、output は null、outputs は空配列。波形も保存しない。
- shot-delta の --export-regions は --max-regions で表示する領域ごとに比較前後の等倍RGBA PNGを保存する。--padding は併用時のみ指定できる非負の整数（既定0px）。既定では除外範囲も切り出し内に写る。事前確認でも crop は得られるが pages は空配列になる。
- 単発・一括とも --dry-run は保存処理を省くため、書き込みの可否や最終容量は保証しない。一括JSONにも dry_run=true が付く。--save-failed、--retry-failed との併用はできない。

### 背景色と除外部分の塗りつぶし

    ./anim-pack layers --input-fps 10 --background '#204060' --formats apng,gif --out solid --dry-run --json
    ./shot-delta before.png after.png --ignore-preset statusbar --export-regions --padding 44 --fill-ignored --out pieces --dry-run --json

- anim-pack の `--background '#RRGGBB'` は、切り抜き後、縮小前に各コマを不透明な指定色に合成する。ポスターにも適用する。TOMLでは `background = "#204060"`。未指定時は透過を維持する。シェルで # 以降がコメントにならないよう引用する。
- shot-delta の `--fill-ignored` は `--export-regions` と併用し、余白を含む切り出しPNGのうち --ignore-rect と --ignore-preset に重なる部分だけを不透明な黒で塗る。比較結果は変わらない。一覧・HTML・注釈画像は対象外。共有時はファイルを確認する。

保存例は [COOKBOOK.md](COOKBOOK.md) を参照。

### 総再生回数と除外部分の表示

    ./anim-pack frames --input-fps 10 --loops 3 --formats apng,webp,sprite --out three --json
    ./shot-delta before.png after.png --ignore-preset statusbar --fill-ignored-all --html-report --out review --json

`--loops` は初回を含む総再生回数。1〜65535を指定でき、0または省略で無限。単体JSONの loops に指定値を返す。APNG・WebP・GIFは保存後に回数を再確認する。GIFは初回を除いた回数を記録し、1回なら反復指定を省く。spriteは付属CSSで再生し、有限時は最終コマで停止する。AVIFは有限指定時に警告して除外する。時間とfpsは1周分。再生側の対応は別途確認する。

`--fill-ignored-all` は比較後に一覧・注釈・HTML内の画像と、出力する場合は切り出しPNGにも黒塗りを適用する。除外範囲は比較サイズで指定する。既定では黒塗りしない。入力ファイル名はHTMLに残り、過去に作った出力も変更しない。共有用には新しい出力先を使う。

## 往復再生・フェード曲線・JPEG比較

    ./anim-pack frames --input-fps 10 --ping-pong --formats apng --out bounce --dry-run --json
    ./loop-finder beat.wav --min-sec .45 --max-sec .55 --seam-ms 20 --fade-curve hsin --out smooth.wav --json
    ./shot-delta before.png after.jpg --threshold-preset jpeg --dry-run --json

- `--ping-pong` は切り出し・逆順の後で内側のコマを逆に追加する。4枚なら0→1→2→3→2→1の6枚が1周。全コマ採用時は表示時間も折り返す。間引くときは両端を含む偶数枚にして等間隔化する。展開後も240枚・合計4800万画素（超過時は自動縮小）、速度調整後60秒以内。dry-runの入力枚数と時間は変換後の1周分。
- `--loop-xfade SECONDS` は末尾 `SECONDS` 秒を先頭 `SECONDS` 秒にクロスフェードしてループ継ぎ目を消す（0より大きく総時間の半分未満、`--ping-pong`・`--reverse` とは併用不可）。
- `--fade-curve` は tri（直線）、qsin、hsin、qua、exp から選ぶ。FFmpeg acrossfadeの両側に適用。時間は --seam-ms または --crossfade-ms で指定し、既定20ms、0で無効。曲線を省略すると従来通り通常はNumPyの直線混合、--seam-ms はFFmpegの既定曲線。
- `--threshold-preset jpeg` はRGB各28、透明度12までを許容。既定は全成分12。--threshold とは同時指定不可。設定ファイルのthresholdよりプリセット、さらに --threshold-rgba を優先。圧縮品質の自動判定はしない。

## 端の保持、候補CSV、最小面積

    ./anim-pack frames --input-fps 10 --hold-first-ms 200 --hold-last-ms 400 --formats apng --out paused --dry-run --json
    ./loop-finder beat.wav --min-sec .31 --max-sec 1.1 --csv --out shortlist.wav --json
    ./shot-delta before.png details.png --min-area 12 --dry-run --json

- `--hold-first-ms` と `--hold-last-ms` は片方だけでも指定可能。逆順・速度変更後の先頭と末尾（往復では折返し）に整数ミリ秒を加算する。各既定0、負数不可、保持込み1周60秒以内。間引き時は元の区間を等間隔化してから加算する。GIFは等間隔のため時刻検査で除外されることがある。
- `--csv` は音声と同じ基底名のUTF-8ファイル（例は shortlist.csv）に JSON の candidates を順位順に書く。先頭列 rank は1始まり。未評価の confidence は空欄。--waveform 併用で画像パスも記録する。一括時は各番号の下に loop.csv、候補なしは見出しのみ。--dry-run では保存しない。
- `--min-area` は統合後の変更画素数の下限。外接矩形内の空白は数えない。既定は6で、例の details.png は1・11・12画素の変更が離れており、12画素の1領域だけが残る。1を指定すると面積で除外しない。

## ローカル配布物の作成と確認

プロジェクト直下で `./package.sh` を実行する。Bash、GNU tar、gzip、GNU coreutils が必要。PATH に gitleaks があれば格納前に検査する。3本の版数が一致した場合に dist/ に同じ版のアーカイブと検算ファイルを作成し、再実行で同版を置き換える。補完やmanを変更する場合は先に `python3 -B completions/build.py` を実行する。実行ログや外部コーデック本体は含めません。

空の展開先で次の順に確認する。テストには通常の依存に加え make と Python の jsonschema が必要。dry-run はコピー予定だけを表示する。

```bash
cd dist
sha256sum -c media-cli-1.19.0.tar.gz.sha256
tar -xzf media-cli-1.19.0.tar.gz
cd media-cli-1.19.0
./install.sh --dry-run ../bin
for tool in anim-pack loop-finder shot-delta; do "./$tool" --version; done
make test-fast
```
