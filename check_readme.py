"""Run the indented CLI examples in isolation. No shell expansion."""
import base64
import csv
import json
from pathlib import Path
import shlex
import sys
import subprocess
import tempfile
import wave

import numpy as np
from PIL import Image

root = Path(__file__).resolve().parent
tools = {"./anim-pack","./shot-delta","./loop-finder"}


def fixtures(d):
    (d/"layers").mkdir()
    (d/"frames").mkdir()
    for i in range(4):
        im = Image.new("RGB",(32,24),(i*60,0,0))
        im.save(d/f"frames/{i}.png")
        layer = Image.new("RGBA",(48,32))
        layer.paste((255,0,0,128),(4+i,4,28+i,24))
        layer.paste((0,255,0,255),(8+i,8,20+i,20))
        layer.save(d/f"layers/{i}.png")
        if i<2:
            im.resize((414,794)).save(d/("before.png" if not i else "after.png"))
    dots = Image.new("RGB",(414,794))
    for x,width in [(10,1),(30,11),(60,12)]:
        dots.paste((60,0,0),(x,10,x+width,11))
    dots.save(d/"details.png")
    with Image.open(d/"after.png") as im:
        im.save(d/"after.jpg",quality=85)
    for folder in ("before","after"):
        (d/folder).mkdir()
        for name in ("home","settings"):
            source = folder if name=="home" else "before"
            (d/folder/(name+".png")).write_bytes((d/(source+".png")).read_bytes())
    def convert(*args):
        subprocess.run(["ffmpeg","-v","error",*args],cwd=d,check=True)
    convert("-framerate","10","-i","frames/%d.png","-pix_fmt","yuv420p","clip.mp4")
    rng = np.random.default_rng(7)
    for name,period,repeats in [("bgm",19200,42),("beat",8000,6)]:
        block = rng.integers(-8000,8000,period,dtype="<i2")
        with wave.open(str(d/(name+".wav")),"wb") as out:
            out.setparams((1,2,16000,0,"NONE","not compressed"))
            out.writeframes(block.tobytes()*repeats)
    convert("-i","bgm.wav","bgm.ogg")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        base = Path(folder)
        fixtures(base)
        for doc in ("README.md","COOKBOOK.md"):
            if sys.argv[1:] and doc!="README.md":
                continue
            seen = set()
            for num,line in enumerate((root/doc).read_text().splitlines(),1):
                if not line.startswith("    ./"):
                    continue
                cmd = shlex.split(line)
                assert cmd[0] in tools, line
                seen.add(cmd[0])
                if sys.argv[1:] and num not in map(int,sys.argv[1:]):
                    continue
                with tempfile.TemporaryDirectory() as work:
                    for path in base.iterdir():
                        (Path(work)/path.name).symlink_to(path)
                    if "--retry-failed" in cmd:
                        first = ["--save-failed" if x=="--retry-failed" else x for x in cmd]
                        failed = subprocess.run([root/first[0],*first[1:]],cwd=work,capture_output=True,text=True)
                        assert failed.returncode==2 and json.loads(failed.stdout)["failed"]==1,num
                        (Path(work)/"take.wav").symlink_to(base/"bgm.wav")
                    result = subprocess.run([root/cmd[0],*cmd[1:]],cwd=work,capture_output=True,text=True)
                    if "--save-failed" in cmd:
                        saved = Path(work)/cmd[cmd.index("--save-failed")+1]
                        assert result.returncode==2 and json.loads(saved.read_text())["failed"]==[2],num
                        print(doc,num,cmd[0],"OK",flush=True)
                        continue
                    unchanged = "60,12,12,12" in cmd
                    assert result.returncode==int(cmd[0]=="./shot-delta" and not unchanged),(num,result.stderr)
                    if "--batch" in cmd:
                        obj = json.loads(result.stdout)
                        expected = 1 if "--retry-failed" in cmd else 2
                        if expected==1:
                            assert Path(obj["items"][0]["out"]).name=="0002",num
                        assert obj["total"]==len(obj["items"])==expected and obj["failed"]==0,num
                        if cmd[0]=="./anim-pack":
                            for row in obj["items"]:
                                best = row["recommended"]
                                assert best["bytes"]<=row["budget_bytes"],num
                                assert (Path(work)/row["out"]/best["file"]).is_file(),num
                        elif cmd[0]=="./loop-finder":
                            for item in obj["items"]:
                                assert item["status"]=="ok" and item["outputs"],num
                                for row in item["outputs"]:
                                    assert (Path(work)/row["file"]).stat().st_size>0,num
                        else:
                            assert "最大変更率" in result.stderr,num
                            assert obj["changed"]==obj["unchanged"]==1,num
                            assert obj["items"][0]["pages"],num
                    elif "--json" in cmd:
                        obj = json.loads(result.stdout)
                        if "--threshold-rgba" in cmd:
                            assert obj["changed_pixels"]==(0 if unchanged else 414*794),num
                        else:
                            assert obj.get("dry_run") or obj.get("recommended") or obj.get("changed_pixels"),num
                        if "--aspect" in cmd:
                            row = obj["input"] if "--dry-run" in cmd else obj["recommended"]
                            assert (row["width"],row["height"])==((20,20) if "1:1" in cmd else (24,18)),num
                        if cmd[0]=="./loop-finder":
                            for rank,row in enumerate(obj["candidates"],1):
                                assert row["confidence"]==(77/80 if rank==1 else 2/282 if rank<=5 else None),num
                            if "listen.wav" in cmd and "beat.wav" in cmd:
                                assert [r["length"] for r in obj["candidates"]]==[.5,1],num
                    if "--dry-run" in cmd:
                        assert obj["dry_run"] and set(Path(work).iterdir())=={Path(work)/p.name for p in base.iterdir()},num
                    if "--csv" in cmd:
                        path = Path(work)/Path(cmd[cmd.index("--out")+1]).with_suffix(".csv")
                        with path.open(encoding="utf-8",newline="") as stream:
                            assert list(csv.DictReader(stream))==[
                                dict(rank=str(i),**{k:"" if v is None else str(v) for k,v in c.items()})
                                for i,c in enumerate(obj["candidates"],1)],num
                    if "--min-area" in cmd:
                        assert all(r["pixels"]>=int(cmd[cmd.index("--min-area")+1]) for r in obj["regions"]),num
                        if "details.png" in cmd:
                            expected = [1,11,12] if "--merge-gap" in cmd else [12]
                            assert sorted(r["pixels"] for r in obj["regions"])==expected,num
                    if "--hold-first-ms" in cmd:
                        assert obj.get("input",obj)["duration_ms"]==(1200 if "--ping-pong" in cmd else 1000),num
                        if "--dry-run" not in cmd:
                            with Image.open(Path(work)/"pause"/obj["recommended"]["file"]) as im:
                                assert im.n_frames==6,num
                                for i,delay in enumerate([300,100,100,500,100,100]):
                                    im.seek(i)
                                    assert im.info["duration"]==delay,num
                    elif "--ping-pong" in cmd:
                        assert obj.get("input",obj)["duration_ms"]==600,num
                        assert max(row["frames"] for row in obj["candidates"])==6,num
                        if "--dry-run" not in cmd:
                            with Image.open(Path(work)/"bounce"/obj["recommended"]["file"]) as im:
                                assert im.n_frames==6,num
                                for i,level in enumerate([0,60,120,180,120,60]):
                                    im.seek(i)
                                    assert im.getpixel((0,0))[0]==level,num
                    if "--threshold-preset" in cmd:
                        assert obj["changed_pixels"]==414*794,num
                    if "--fade-curve" in cmd:
                        out = obj["output"]
                        assert out["crossfade_samples"]==320 and out["samples"]==8000,num
                    if "--reverse" in cmd:
                        assert obj.get("input",obj)["duration_ms"]==200,num
                        if "--dry-run" not in cmd:
                            row = next(r for r in obj["candidates"] if r["frames"]==4 and r["kept"])
                            with Image.open(Path(work)/"motion"/row["file"]) as im:
                                assert im.n_frames==4 and im.getpixel((0,0))[0]==180,num
                    if "--repeat" in cmd:
                        dry = "--dry-run" in cmd
                        assert obj["recommended" if dry else "output"]["requested_samples"]==24000,num
                        if dry:
                            assert not obj["outputs"],num
                        else:
                            with wave.open(str(Path(work)/"triple.wav")) as audio:
                                block = audio.readframes(8000)
                                assert audio.getnframes()==24000 and audio.readframes(16000)==block*2,num
                    if "--background" in cmd and "--dry-run" not in cmd:
                        for fmt in ("apng","gif"):
                            row = next(c for c in obj["candidates"] if c["format"]==fmt and
                                       c["width"]==48 and c["frames"]==4 and c["quality"]==100)
                            with Image.open(Path(work)/"solid"/row["file"]) as im:
                                assert im.convert("RGBA").getpixel((6,6))==(144,32,48,255),num
                    if "--loops" in cmd:
                        loops = int(cmd[cmd.index("--loops")+1])
                        assert obj["loops"]==loops,num
                        folder = Path(work)/cmd[cmd.index("--out")+1]
                        for row in obj["candidates"]:
                            path = folder/row["file"]
                            if row["format"]=="sprite":
                                count = f"{loops} forwards" if loops else "infinite"
                                assert f"steps(1,end) {count}" in path.with_suffix(".css").read_text(),num
                            else:
                                with Image.open(path) as im:
                                    expected = None if row["format"]=="gif" and loops==1 else loops
                                    assert im.info.get("loop")==expected,num
                    if "--fill-ignored-all" in cmd:
                        folder = Path(work)/cmd[cmd.index("--out")+1]
                        html = (folder/"report.html").read_text()
                        for name in ["marked.png",*obj["pages"]]:
                            assert base64.b64encode((folder/name).read_bytes()).decode() in html,num
                        with Image.open(folder/"marked.png") as im:
                            assert im.crop((0,0,414,44)).getextrema()==((0,0),)*3+((255,255),),num
                    if "--fill-ignored" in cmd or "--fill-ignored-all" in cmd:
                        assert obj["changed_pixels"]==414*750,num
                    if "--export-regions" in cmd:
                        box = obj["regions"][0]["crop"]
                        assert (box["width"],box["height"])==(414,794),num
                        for key in ("before","after"):
                            assert box[key]==f"region-001-{key}.png",num
                            if "--dry-run" not in cmd:
                                with Image.open(Path(work)/cmd[cmd.index("--out")+1]/box[key]) as im:
                                    assert im.size==(414,794),num
                                    if "--fill-ignored" in cmd or "--fill-ignored-all" in cmd:
                                        assert im.crop((0,0,414,44)).getextrema()==((0,0),)*3+((255,255),),num
                                        assert im.getpixel((0,44))[0]==(60 if key=="after" else 0),num
                    if "--verbose" in cmd:
                        assert "詳細" in result.stderr,num
                    if "--quiet" in cmd:
                        assert not result.stderr,num
                    if "--start" in cmd and "--end" in cmd:
                        seconds = float(cmd[cmd.index("--end")+1])-float(cmd[cmd.index("--start")+1])
                        assert obj.get("input",obj)["duration_ms"]==round(seconds*1000),num
                    if "--trim-silence" in cmd:
                        assert obj["recommended"]["length"]==0.5,num
                    if "--html-report" in cmd:
                        out = Path(work)/cmd[cmd.index("--out")+1]
                        assert "data:image/png;base64," in (out/"report.html").read_text(),num
                    if "--waveform" in cmd:
                        for item in obj["candidates"]:
                            with Image.open(Path(work)/item["waveform"]) as im:
                                im.verify()
                    if "--poster" in cmd:
                        out = Path(work)/cmd[cmd.index("--out")+1]
                        assert (out/"poster.png").stat().st_size==obj["poster"]["bytes"],num
                        html = (out/"preview.html").read_bytes()
                        assert b"prefers-reduced-motion" in html,num
                        assert b"data:image/png;base64," in html and len(html)==obj["recommended"]["embed_bytes"],num
                    if cmd[0]=="./loop-finder" and "--batch" not in cmd:
                        if "--json" in cmd:
                            for row in obj["outputs"]:
                                assert (Path(work)/row["file"]).stat().st_size>0,num
                        else:
                            assert (Path(work)/"loop.wav").stat().st_size>0,num
                    print(doc,num,cmd[0],"OK",flush=True)
            assert seen==tools
