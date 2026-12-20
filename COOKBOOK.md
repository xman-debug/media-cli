# 素材確認クックブック

プロジェクト直下で実行する。数値は check_readme.py の合成素材で測った例。既存の出力がある場合は別の --out を指定する。

## 終了コード

|CLI|0|1|2|
|---|---|---|---|
|anim-pack|候補あり（予算外のみでも可）または dry-run 成功|候補ゼロ、実行失敗|入力・用法エラー|
|loop-finder|書き出し成功、または候補なし|実行失敗|入力・用法エラー|
|shot-delta|変更なし|変更あり|入力・用法・処理エラー|

一括処理では1件でも失敗すれば2を優先する。失敗がなくても anim-pack の推奨なし、loop-finder の候補なし、shot-delta の変更ありが1件以上あれば1、その他は0。anim-pack の候補ゼロは一括では失敗扱い（dry-run を除く）。単発の候補選定は JSON の recommended も確認する。

## 連番を容量内に収める

    ./anim-pack frames --input-fps 10 --formats apng,sprite --budget-mb .5 --keep recommended --out delivery --json

実測は32×24の4枚から APNG 450 B、10 fps、SSIM 1.0。recommended.file を delivery から取り出す。sprite なら同名の CSS も必要。bytes は予算判定用、fps は平均、ssim は白背景に合成した最大3枚の類似度。終了0でも recommended が null なら warnings を確認し、予算を上げるか幅を下げる。

## スクリーンショットの変更箇所を探す

    ./shot-delta before.png after.png --ignore-rect 0,0,414,44 --out review --json

414×794で全面の色を変えた実測は310,500画素。時計を含む上44行を除外。changed_pixels は差分画素数、regions は各矩形。review/marked.png で位置、changes.png で前後を確認する。終了1は変更あり、0は変更なし。終了2なら寸法・入力形式や出力先の重複を確認する。

## 半秒の拍を切り出す

    ./loop-finder beat.wav --min-sec .45 --max-sec .55 --loudnorm --out beat-loop.wav --json

実測は0〜0.5秒、16 kHzで8,000点、境界差0.2486→0.1843、クリップなし。recommended.start と end は入力上の秒数。output.samples と seam_jump_after で出力の長さと末尾から先頭への振幅差を確認し、clipping が真なら音量を見直す。peak はサンプル値で、真のピークは別途測る。recommended が null なら探索範囲を広げ、周期が数回入る音源を使う。

## 複数の画面と素材をまとめて確認する

    ./shot-delta before after --batch --ignore-preset statusbar --out reviews --json
    ./anim-pack frames clip.mp4 --batch --formats apng --input-fps 10 --budget-mb .5 --out packs --keep recommended --json

before と after に同名の画面を置く。差分があれば終了1。items の name と pages を見て、各 out 内の画像を開く。動画と連番は packs/0001 と packs/0002 に分かれ、items ごとに budget_bytes と recommended.bytes を確認できる。推奨が null なら warnings を確認する。終了2でも成功分は残る。error の付いた入力を直し、新しい出力先でやり直す。

## 音源をまとめて試聴用に切り出す

    ./loop-finder bgm.wav beat.wav --batch --min-sec .45 --export-top 2 --out audition --json

入力順に audition/0001 と 0002 に最大2件ずつ保存する。items の outputs を順位順に聴く。終了1なら no-match の入力で探索秒を調整し、終了2なら error を確認する。

## アニメーションが再生できないときに備える

    ./anim-pack frames --formats apng --poster --embed-html --keep recommended --out demo --json

demo/preview.html を開く。動きを減らす設定では静止画になり、通常時は静止画表示を選べる。demo/poster.png は別配布にも使える。単体PNGの容量は素材予算外。HTMLの上限を設ける場合は --embed-budget-mb で静止画を含めた容量を指定する。

## 納品前に不足音源を補う

    ./loop-finder --batch bgm.wav take.wav --save-failed missing.json --out delivery

終了2なら要約の error を確認する。2本目の take.wav が未着なら、届いてから同名で置き、同じ順番で再実行する。

    ./loop-finder --batch bgm.wav take.wav --retry-failed missing.json --out delivery

delivery/0001 はそのままで、delivery/0002 に音声ができる。失敗一覧には絶対パスが含まれるため取り扱いに注意する。

## 試聴前に波形を見比べる

    ./loop-finder bgm.wav --top 2 --export-top 2 --waveform --out listen.wav --json

音声と同じ順位の listen-01-wave.png などを開く。波形はフェード前なので、最終的な継ぎ目は書き出した音声で確認する。

## 変更位置をまとめて読む

    ./shot-delta before.png after.png --out review --html-report --per-image 8 --json

review/report.html だけで全体と各領域を確認できる。赤枠の位置を見て、下の左右の画像を比較する。終了1は変更ありを表す。

## 動画の一部を試し、拍と画面の差を確認する

    ./anim-pack clip.mp4 --start 0.1 --end 0.3 --dry-run --quiet --json
    ./loop-finder beat.wav --trim-silence --min-sec 0.31 --max-sec 1.1 --verbose --json
    ./shot-delta before.png after.png --merge-gap 0 --quiet --json

動画は input.duration_ms が200になることを確かめる。拍の前後に余白がある場合は標準エラーの探索サンプル範囲を確認する。近い変更を分けて数えるときは空白の許容を0にする。斜めに接する変更はまとまる。差分ありの終了値は1。

## 四角いアイコンと色の差を確認する

    ./anim-pack frames --crop 24:20:4:2 --aspect 4:3 --input-fps 10 --formats sprite --dry-run --json
    ./shot-delta before.png after.png --threshold-rgba 59,255,255,255 --out red --json

32×24の連番で左右4px、上下2pxを除き、さらに中央を4対3にする。input は24×18。確認後に --dry-run を外して保存する。2行目は赤の差60以上だけを拾う。サンプルでは328,716画素が該当する。

    ./loop-finder beat.wav --min-sec .4 --max-sec 1.1 --top 2 --out listen.wav --json

candidates の length と confidence を一緒に読む。0.5秒の首位は合成音の首位正解率96.25%、1秒の次点は2〜5位の正解率0.71%を参照する。倍周期の方が自然に聴こえる場合もあるので耳でも確認する。

## 逆再生の先頭と音の継ぎ目を確認する

    ./anim-pack frames --input-fps 10 --speed 2 --reverse --formats apng --out motion --json
    ./loop-finder beat.wav --min-sec .45 --max-sec .55 --repeat 3 --out triple.wav --json
    ./shot-delta before.png after.png --export-regions --padding 12 --out pieces --json

motion 内の4コマ版は赤が最も強い画像から始まり、2倍速で0.2秒。triple.wav は0.5秒の区間を3回収めているので、0.5秒と1秒付近で継ぎ目を聴く。pieces/region-001-before.png と region-001-after.png を見比べる。余白は各辺最大12pxで、全面が変わるこの例では画像全体が残る。

### 反復音声の長さと継ぎ目を比較する

`python3 -B test_tools.py Loop.test_repeat_formats` で減衰する4音の合成フレーズを16kHzモノラルで生成し、既定の混合20msで1.2秒を4回収録する。FFmpeg 8.1.2で復号した実測。各値は継ぎ目の直後20msと直前20msのRMS比をdBで表す。正なら直後の方が大きい。

|形式|復号サンプル数（秒）|1.2秒|2.4秒|3.6秒|末尾→先頭|
|---|---:|---:|---:|---:|---:|
|WAV|76800（4.8）|+12.139|+12.139|+12.139|+12.139|
|MP3|76800（4.8）|+12.141|+12.159|+12.102|+12.164|
|OGG Vorbis|76800（4.8）|+12.063|+12.063|+12.063|+12.163|

WAVでも減衰後に次の音が始まるため約12dB上がる。周期を正確に編集するときはWAVを基準にする。MP3は内部の各境界で値が異なる。OGGは内部がそろっても末尾から先頭では異なる。圧縮時は output.requested_samples と output.samples を比較し、実際の再生環境で一周する箇所も聴く。今回の長さ一致は他の素材や再生器まで保証しない。RMS差だけではクリック音の有無は判定できない。

### 半透明の連番を背景付きで保存する

    ./anim-pack layers --input-fps 10 --background '#204060' --formats apng,gif --out solid --json

layers に透過PNGを番号順に置く。solid 内で同じ幅と枚数の候補を比べる。48×32、4コマの試験では半透明の赤が RGB(144,32,48) になり、APNGは563 Bから603 Bに増えた。透過検査で除外されたGIFも合成後は497 Bで保存できた。背景を後で変える場合は元の連番を残す。

### 時計が余白に写るのを防ぐ

    ./shot-delta before.png after.png --ignore-preset statusbar --export-regions --padding 44 --fill-ignored --out pieces --json

414×794で全面が変わる例では上44行を比較から外し、余白で戻った同じ44行を黒くする。pieces/region-001-before.png と region-001-after.png の両方を確認する。終了1は差分あり。一覧などには元の時計が残る。

### ステレオで継ぎ目の音量と段差を測る

`python3 -B test_tools.py Loop.test_repeat_stereo` で再測定できる。減衰する4音（右は10ms循環シフト）を1.2秒×4回出力。FFmpeg 8.1.2 で復号し、各欄に「前後20msのRMS比の絶対値（dB）/ 境界を挟む隣接2サンプルの絶対差（フルスケール1）」を記載。どちらも左右別に計算した大きい方。

|Hz・形式|復号長/ch|1.2秒|2.4秒|3.6秒|末尾→先頭|
|---|---:|---:|---:|---:|---:|
|44100 WAV|211680|12.144/0.001892|12.144/0.001892|12.144/0.001892|12.144/0.001892|
|44100 MP3|211680|12.153/0.003186|12.088/0.002905|12.131/0.002862|12.151/0.001786|
|44100 OGG Vorbis|211680|12.083/0.002690|12.239/0.002784|11.804/0.003198|12.078/0.001957|
|48000 WAV|230400|12.144/0.001740|12.144/0.001740|12.144/0.001740|12.144/0.001740|
|48000 MP3|230400|12.129/0.002479|12.129/0.002479|12.129/0.002479|12.145/0.005387|
|48000 OGG Vorbis|230400|12.065/0.002675|12.065/0.002675|12.065/0.002675|12.193/0.002401|

全条件で指定どおり4.8秒。48kHz MP3は内部より一周時の段差が2倍以上大きい。再生環境での聴感は別途確認する。

### 1回で止める、または無限に再生する

    ./anim-pack frames --input-fps 10 --loops 1 --formats apng,gif --out once --json
    ./anim-pack frames --input-fps 10 --loops 0 --formats sprite --out forever --json

1回だけ再生するGIFには反復指定が付かない。無限のspriteではPNGとCSSを同じ場所に置く。有限回数が必要ならAVIF以外を選ぶ。

### ステータスバーを一覧とHTMLでも隠す

    ./shot-delta before.png after.png --ignore-preset statusbar --fill-ignored-all --html-report --export-regions --padding 44 --out covered --json

414×794なら上44行を除外する。covered/marked.png の上端、changes.png の前後画像、report.html の埋め込み、切り出しの余白を確認する。終了1は差分あり。HTMLに表示される入力名には個人情報を含めない。

## 動きの折り返しと音の継ぎ目を確認する

    ./anim-pack frames --input-fps 10 --ping-pong --formats apng --out bounce --json
    ./loop-finder beat.wav --min-sec .45 --max-sec .55 --crossfade-ms 20 --fade-curve qsin --out curve.wav --json

4枚の連番なら推奨APNGは6枚で600ms。折り返しで最後のコマが連続しないことを見る。音は output.seam_jump_after と peak を確認し、前後の音量も聴き比べる。曲線によって混合中に音量が上がる場合がある。

## JPEGで保存された画面と比較する

    ./shot-delta before.png after.jpg --threshold-preset jpeg --out compressed --json

低彩度の帯を使った測定ではJPEG品質80〜95の圧縮差を除けた。品質75では6画素が閾値を超えた。色の強い境界はノイズが残りやすく、小さな色変更は見逃し得る。微妙な配色を調べるときはPNG同士で閾値を下げる。

## 往復する動きの両端で一拍置く

    ./anim-pack frames --input-fps 10 --ping-pong --hold-first-ms 200 --hold-last-ms 400 --loops 3 --formats apng --out pause --json

4枚なら各100msの6コマに、先頭で200ms、折返しで400msを足す。1周1200ms、3周で3.6秒。復路の最後のコマには加算しない。

## 試聴候補と波形を表で見比べる

    ./loop-finder beat.wav --min-sec .31 --max-sec 1.1 --top 2 --csv --waveform --out picks.wav --json

picks.csv の rank 順に waveform の画像を開く。音声は既定で1位だけを保存する。表には2位までの候補が残る。

## 細い線や点の修正も拾う

    ./shot-delta before.png details.png --min-area 1 --merge-gap 0 --out fine --json

合成例の details.png では、離れた1・11・12画素の変更を3領域とも残す。色の許容差は既定の12のまま。圧縮ノイズまで拾う場合は最小面積を6に戻す。
