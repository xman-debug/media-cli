from functools import lru_cache
from jsonschema import Draft202012Validator, ValidationError
import json
import csv
import shutil
from pathlib import Path
import subprocess
import tempfile
import unittest
import wave

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent


@lru_cache(None)
def validator(tool):
    schema = json.loads((ROOT/"schemas"/(tool+".schema.json")).read_text())
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema)


def validated(tool, raw):
    obj = json.loads(raw)
    validator(tool).validate(obj)
    return obj


class Common(unittest.TestCase):
    def test_schemas(self):
        for tool in ("anim-pack","shot-delta","loop-finder"):
            with self.assertRaises(ValidationError):
                validator(tool).validate({"total":0,"failed":0,"items":[]})


    def test_exit_codes(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            for i in range(2):
                Image.new("L",(12,12),255*i).save(d/f"{i}.png")
            with wave.open(str(d/"silent.wav"),"wb") as f:
                f.setparams((1,2,16000,0,"NONE",""))
                f.writeframes(bytes(64000))
            for tool,normal,one in [
                ("anim-pack",[".","--formats","sprite","--budget-mb",".000001"],[".","--formats","sprite","--batch","--budget-mb",".000001","--out","packs"]),
                ("loop-finder",["silent.wav"],["silent.wav","--batch"]),
                ("shot-delta",["0.png","0.png"],["0.png","1.png","--force"])]:
                for code,args in enumerate((normal,one,["--bad-option"])):
                    with self.subTest(tool=tool,code=code):
                        r = subprocess.run([ROOT/tool,*args,"--json"],cwd=d,capture_output=True,text=True)
                        self.assertEqual(r.returncode,code,r.stderr)
                        if code==1 and tool!="shot-delta":
                            self.assertEqual(json.loads(r.stdout)["no_match"],1)

    def test_levels(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            for i in range(2):
                Image.new("L",(16,16),255*i).save(d/f"{i}.png")
            with wave.open(str(d/"silent.wav"),"wb") as f:
                f.setparams((1,2,16000,0,"NONE",""))
                f.writeframes(bytes(64000))
            for tool,args in [("anim-pack",[".","--dry-run"]),("loop-finder",["silent.wav"]),
                              ("shot-delta",["0.png","0.png","--force"])]:
                def run(*flags,code=0):
                    r = subprocess.run([ROOT/tool,*args,*flags],cwd=d,capture_output=True,text=True)
                    self.assertEqual(r.returncode,code,r.stderr)
                    return r
                default = run()
                self.assertTrue(default.stdout)
                self.assertEqual(run("--quiet").stdout,"")
                self.assertEqual(run("--verbose").stdout,default.stdout)
                expected = json.loads(run("--json").stdout)
                for flag in ("--quiet","--verbose"):
                    r = run(flag,"--json")
                    self.assertEqual(json.loads(r.stdout),expected)
                    self.assertEqual(len(r.stdout.splitlines()),1)
                    self.assertEqual(bool(r.stderr),flag=="--verbose")
                self.assertTrue(run("--quiet","--verbose",code=2).stderr)

    def test_retry_failed(self):
        for tool in ("anim-pack","loop-finder","shot-delta"):
            with self.subTest(tool=tool), tempfile.TemporaryDirectory() as tmp:
                d = Path(tmp)
                for folder in ("old","new"):
                    (d/folder).mkdir()
                    for i in range(2):
                        Image.new("L",(12,12),255*i).save(d/folder/f"{i}.png")
                if tool=="shot-delta":
                    args = ["old","new"]
                    src,dst = d/"old/0.png",d/"new/lost.png"
                    shutil.copy(src,d/"old/lost.png")
                elif tool=="anim-pack":
                    args = ["old","lost","--formats","apng"]
                    src,dst = d/"old",d/"lost"
                else:
                    subprocess.check_call(["ffmpeg","-loglevel","error","-f","lavfi","-i",
                                           "sine=frequency=440:duration=4",d/"tone.wav"])
                    args = ["tone.wav","lost.wav"]
                    src,dst = d/"tone.wav",d/"lost.wav"
                def batch(*extra,code=0):
                    r = subprocess.run([ROOT/tool,"--batch",*args,*extra],cwd=d,capture_output=True,text=True)
                    self.assertEqual(r.returncode,code,r.stderr)
                    return validated(tool,r.stdout) if r.stdout else None
                first = batch("--save-failed","fail.json",code=2)
                self.assertEqual(first["failed"],1)
                (shutil.copytree if src.is_dir() else shutil.copy)(src,dst)
                retry = batch("--retry-failed","fail.json","--save-failed","next.json")
                self.assertEqual(retry["total"],1)
                self.assertEqual(retry["items"][0]["out"],first["items"][-1]["out"])
                self.assertEqual(batch("--retry-failed","next.json")["total"],0)
                bad = json.loads((d/"fail.json").read_text())
                bad["failed"] = ["../escape"]
                (d/"fail.json").write_text(json.dumps(bad))
                self.assertIsNone(batch("--retry-failed","fail.json",code=2))
                (d/"fail.json").write_text("{")
                self.assertIsNone(batch("--retry-failed","fail.json",code=2))

    def test_versions(self):
        for tool in ("anim-pack","shot-delta","loop-finder"):
            self.assertEqual(subprocess.check_output([ROOT/tool,"--version"],text=True).strip(),tool+" 1.19.0")


class Fixture(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.d = Path(d.name)

    def cli(self, *args, code=0):
        r = subprocess.run([ROOT/self.tool, *map(str,args), "--json"],cwd=self.d,capture_output=True,text=True)
        self.assertEqual(r.returncode,code,r.stderr)
        if code==2:
            self.assertEqual(len(r.stderr.splitlines()),1)
            return
        self.assertNotIn("Traceback",r.stderr)
        result = json.loads(r.stdout,parse_constant=lambda value:self.fail(value))
        validator(self.tool).validate(result)
        if result.get("recommended") is not None:
            self.assertIn(result["recommended"],result["candidates"])
        return result

    def check_config(self,content,read,flag,default,configured,normal,override,expected):
        path = self.d/"settings.toml"
        self.assertEqual(read(),normal)
        path.write_text(content)
        self.assertEqual(read("--config",path),configured)
        self.assertEqual(read(flag,default,"--config",path),normal)
        self.assertEqual(len({normal,configured,expected}),3)
        for args in [(flag,override),(flag,override,"--config",path),
                     ("--config",path,flag,override)]:
            with self.subTest(args=args):
                self.assertEqual(read(*args),expected)
        path.write_text("force = true")
        self.cli("--config",path,*([".","i"] if self.tool=="shot-delta" else ["."]),code=2)

class InvalidInputs(Fixture):
    def reject(self,tool,*args):
        r = subprocess.run([ROOT/tool,*args],cwd=self.d,capture_output=True,text=True,timeout=15)
        self.assertEqual(r.returncode,2,(tool,args,r.stderr))
        self.assertTrue(r.stderr.startswith("エラー "),r.stderr)
        self.assertEqual(len(r.stderr.splitlines()),1)
        self.assertNotIn("Traceback",r.stderr)

    def test_invalid_files(self):
        Image.new("RGB",(32,24)).save(self.d/"ok.png")
        for content in (b"",b"broken",(self.d/"ok.png").read_bytes()[:45]):
            for name in ["bad.png","bad.wav","bad.mp4"]:
                (self.d/name).write_bytes(content)
            self.reject("shot-delta","ok.png","bad.png")
            self.reject("anim-pack","bad.png")
            self.reject("anim-pack","bad.mp4")
            self.reject("loop-finder","bad.wav")

    def test_disguised(self):
        im = Image.new("RGB",(32,24))
        im.save(self.d/"ok.png")
        im.save(self.d/"fake.jpg",format="PNG",save_all=True,append_images=[Image.new("RGB",im.size,"red")])
        self.reject("shot-delta","ok.png","fake.jpg")
        self.reject("anim-pack","fake.jpg")
        with wave.open(str(self.d/"fake.mp3"),"wb") as out:
            out.setparams((1,2,8000,0,"NONE","not compressed"))
            out.writeframes(bytes(32000))
        self.reject("loop-finder","fake.mp3")

    def test_extremes(self):
        Image.new("L",(32769,1)).save(self.d/"wide.png")
        self.reject("shot-delta","wide.png","wide.png")
        self.reject("anim-pack","wide.png","--dry-run")
        im = Image.new("RGB",(8,8))
        im.save(self.d/"long.gif",save_all=True,append_images=[Image.new("RGB",im.size,"red")],duration=31000)
        self.reject("anim-pack","long.gif")
        with wave.open(str(self.d/"long.wav"),"wb") as out:
            out.setparams((1,2,8000,0,"NONE","not compressed"))
            out.writeframes(bytes(8000*2*302))
        self.reject("loop-finder","long.wav")


class RandomInputs(Fixture):
    def test_round14_100(self):
        for i in range(100):
            rng = np.random.default_rng(140000+i)
            self.tool = ("anim-pack","loop-finder","shot-delta")[i%3]
            with self.subTest(case=i,tool=self.tool):
                dest = self.d/f"case{i}"
                if i%5<2:
                    name = "bad.wav" if i%3==1 else "bad.png"
                    (self.d/name).write_bytes(rng.bytes(int(rng.integers(1,512))))
                    args = [name,name] if i%3==2 else [name]
                    if i%3==1:
                        dest = dest.with_suffix(".wav")
                    InvalidInputs.reject(self,self.tool,*args,"--out",dest,"--json")
                    self.assertFalse(dest.exists())
                    continue
                if i%3==1:
                    block = rng.integers(-9000,9000,(int(rng.integers(5200,8000)),1+i%2))
                    Loop.audio(self,np.tile(block,(5,1)))
                    dest = dest.with_suffix(".wav")
                    r = self.cli("in.wav","--min-sec",".3","--max-sec",".55","--out",dest)
                    self.assertEqual(r["output"]["samples"],len(block))
                    with wave.open(str(dest)) as f:
                        self.assertEqual(f.readframes(len(block)+1),block.astype("<i2").tobytes())
                    continue
                shape = (*rng.integers(12,48,2),4)
                a,b = rng.integers(0,256,(2,*shape),dtype="uint8")
                folder = self.d/"frames"
                folder.mkdir(exist_ok=True)
                for j,arr in enumerate((a,b)):
                    Image.fromarray(arr).save(folder/f"{j}.png")
                if i%3==0:
                    side = int(rng.integers(6,min(shape[:2])))
                    r = self.cli(folder,"--formats","sprite","--out",dest,"--crop",f"{side}:{side}:0:0")
                    files = [c["file"] for c in r["candidates"]]
                    self.assertTrue(r["recommended"])
                else:
                    limits = rng.integers(0,256,4)
                    r = self.cli("frames/0.png","frames/1.png","--out",dest,"--min-area",1,
                                 "--threshold-rgba",",".join(map(str,limits)),code=1)
                    x,y = [np.asarray(Image.fromarray(v).convert("RGBa"),dtype=int) for v in (a,b)]
                    self.assertEqual(r["changed_pixels"],int(np.any(abs(x-y)>limits,axis=2).sum()))
                    files = ["marked.png",*r["pages"]]
                self.assertTrue(files)
                for name in files:
                    with Image.open(dest/name) as im:
                        im.load()

    def test_anim(self):
        self.tool = "anim-pack"
        rng = np.random.default_rng(401)
        for i in range(5):
            folder = self.d/str(i)
            folder.mkdir()
            shape = (*rng.integers(5,40,2),4)
            for j in range(int(rng.integers(2,7))):
                Image.fromarray(rng.integers(0,256,shape,dtype="uint8")).save(folder/f"{j}.png")
            result = self.cli(folder,"--out",f"r{i}","--formats",rng.choice(["sprite","webp","apng"]),
                              "--budget-mb",rng.uniform(.001,.01),"--prefer",rng.choice(["smooth","small","quality"]))
            if result["recommended"]:
                self.assertLessEqual(result["recommended"]["bytes"],result["budget_bytes"])

    def test_shot(self):
        self.tool = "shot-delta"
        rng = np.random.default_rng(402)
        for i in range(5):
            a,b = rng.integers(0,256,(2,*rng.integers(10,50,2)),dtype="uint8")
            threshold = int(rng.integers(0,255)) if i else 255
            expected = int((np.abs(a.astype(int)-b)>threshold).sum())
            Image.fromarray(a).save(self.d/"a.png")
            Image.fromarray(b).save(self.d/"b.png")
            r = self.cli("a.png","b.png","--force","--threshold",threshold,"--min-area",1,code=int(expected>0))
            self.assertEqual(r["changed_pixels"],expected)

    def test_loop(self):
        self.tool = "loop-finder"
        rng = np.random.default_rng(403)
        for i in range(5):
            block = rng.integers(-9000,9000,(int(rng.integers(5000,10000)),1+i%2))
            Loop.audio(self,np.tile(block,(1 if i%2 else 5,1)))
            r = self.cli("in.wav","--min-sec",.3,"--max-sec",.65,"--force")
            if not i%2:
                self.assertEqual(r["recommended"]["length"],len(block)/16000)


class Anim(Fixture):
    def test_config(self):
        for i in range(2):
            Image.new("L",(32,24),i*80).save(self.d/f"{i}.png")
        args = [".","--dry-run","--formats","apng"]
        def read(*extra):
            return max(r["width"] for r in self.cli(*args,*extra)["candidates"])
        self.check_config("width = 16",read,"--width",32,16,32,24,24)

    def test_batch(self):
        folder = self.d/"seq"
        folder.mkdir()
        for i in range(2):
            Image.new("L",(12,12),i*255).save(folder/f"{i}.png")
        def run(code,*args):
            r = subprocess.run([ROOT/self.tool,"--batch","--formats","apng",*args],
                               cwd=self.d,capture_output=True,text=True)
            self.assertEqual(r.returncode,code,r.stderr)
            self.assertIn("予算(B)",r.stderr)
            return validated(self.tool,r.stdout)
        self.assertEqual(run(0,"seq","--dry-run")["items"][0]["status"],"dry-run")
        self.assertFalse((self.d/"packed").exists())
        (self.d/"cycle").symlink_to("cycle")
        result = run(2,"missing","cycle","seq","seq")
        self.assertEqual(result["failed"],2)
        for row in result["items"][2:]:
            self.assertTrue((self.d/row["out"]/row["recommended"]["file"]).is_file())
        self.assertEqual(run(1,"seq","--out","tiny","--budget-mb","0.000001")["no_match"],1)

    def test_sheet_guard(self):
        import runpy
        sprite = runpy.run_path(str(ROOT/self.tool))["sprite"]
        tile = Image.new("RGB",(1024,1024))
        with self.assertRaisesRegex(ValueError,"5120×5120"):
            sprite(self.d/"large.png",[tile]*25,1000,[])
        for i in range(3):
            Image.new("RGB",(4100,8),(i,0,0)).save(self.d/f"{i}.png")
        r = self.cli(".","--formats","sprite")
        self.assertTrue(any("4096px" in w for w in r["warnings"]))
        self.assertEqual(r["recommended"]["width"],3075)

    def test_texture_budget(self):
        # Grainy landscape with a sky gradient, distant ridge and fine ripples.
        folder = self.d/"scene"
        folder.mkdir()
        y,x = np.indices((120,192))
        rng = np.random.default_rng(17)
        ridge = 55+9*np.sin(x/22)+4*np.cos(x/7)+rng.normal(size=(1,192))
        for i in range(6):
            sky = 110+y*1.8+42*np.exp(-((x-130-i)**2+(y-37)**2)/180)
            water = 96+28*np.sin(y*2+x*.4+i)+12*((x+y+i)%2)
            lum = np.where(y<ridge,sky,np.where(y<70,54,water))+rng.normal(0,13,x.shape)
            rgb = lum[:,:,None]*[.85,1,1.18]
            Image.fromarray(rgb.clip(0,255).astype('uint8')).save(folder/f"{i}.png")
        result = self.cli(folder,"--formats","webp","--budget-mb",0.0625)
        best = result["recommended"]
        self.assertGreater(best["quality"],82)
        self.assertGreater(best["bytes"],65536*.94)
        embedded = self.cli(folder,"--formats","webp","--embed-budget-mb",90000/1048576,
                            "--out","embedded")["recommended"]
        self.assertGreater(embedded["quality"],82)
        self.assertTrue(85000 < embedded["embed_bytes"] <= 90000)
        self.assertEqual(embedded["embed_bytes"],(self.d/"embedded/preview.html").stat().st_size)
        for mode in ("smooth","quality","small"):
            result_mode = self.cli(folder,"--formats","webp","--budget-mb",.0625,
                                   "--prefer",mode,"--out",mode)
            pick = result_mode["recommended"]
            if mode=="smooth":
                self.assertEqual(pick,best)
            elif mode=="quality":
                self.assertGreater(pick["quality"],best["quality"])
                self.assertLess(pick["fps"],best["fps"])
            else:
                self.assertEqual(pick["bytes"],min(c["bytes"] for c in result_mode["candidates"]))
                self.assertLess(pick["bytes"],best["bytes"])
        def mse(row):
            errors = []
            with Image.open(self.d/"packed"/row["file"]) as im:
                for i in range(6):
                    im.seek(i)
                    with Image.open(folder/f"{i}.png") as ref:
                        errors.append(np.mean((np.asarray(im.convert("RGB"),float)-np.asarray(ref))**2))
            return np.mean(errors)
        coarse = next(c for c in result["candidates"] if c["quality"]==82 and c["width"]==192 and c["frames"]==6)
        self.assertLess(mse(best),mse(coarse))
        self.assertLessEqual(best["bytes"],65536)

    def test_crop(self):
        for i in range(4):
            im = Image.new("RGBA",(32,24))
            im.putpixel((4,3),(255,0,i,128))
            im.save(self.d/f"{i}.png")
        args = ["--crop","23:18:2:3","--aspect","1:1","--formats","sprite","--input-fps",10]
        r = self.cli(".",*args,"--budget-mb",".01")
        self.assertLessEqual(r["recommended"]["bytes"],10485)
        row = next(c for c in r["candidates"] if c["width"]==18 and c["frames"]==4)
        with Image.open(self.d/"packed"/row["file"]) as sheet:
            self.assertEqual(sheet.getpixel((0,0)),(255,0,0,128))
        for flag,value in [("--aspect","2:0"),("--aspect","100:1"),("--crop","32:24:1:0"),("--crop","1:x")]:
            self.cli(".",flag,value,"--dry-run",code=2)
        subprocess.run(["ffmpeg","-v","error","-framerate","10","-i","%d.png","-c:v","ffv1","v.mkv"],cwd=self.d,check=True)
        args += ["--start",".05","--end",".35","--out","video"]
        plan = self.cli("v.mkv",*args,"--dry-run")["input"]
        self.assertEqual((plan["width"],plan["height"],plan["duration_ms"]),(18,18,300))
        result = self.cli("v.mkv",*args)
        self.assertEqual(result["duration_ms"],300)
        with Image.open(self.d/"video"/row["file"]) as sheet:
            self.assertEqual(sheet.getpixel((0,0)),(255,0,0,128))

    def test_clip(self):
        video = self.d/"clip.mkv"
        subprocess.run(["ffmpeg","-loglevel","error","-f","lavfi","-i",
                        "testsrc=s=64x48:r=10:d=0.4","-vf","setpts=N*(N+1)/2",
                        "-vsync","0","-c:v","ffv1",video],check=True)
        args = [video,"--start",".15","--end",".65","--formats","sprite"]
        plan = self.cli(*args,"--dry-run")["input"]
        self.assertEqual((plan["frames"],plan["duration_ms"]),(3,500))
        r = self.cli(*args,"--budget-mb",".01","--embed-budget-mb",".05")
        self.assertEqual(r["duration_ms"],500)
        self.assertLessEqual(r["recommended"]["bytes"],10485)
        self.assertEqual(r["recommended"]["embed_bytes"],(self.d/"packed/preview.html").stat().st_size)
        for lo,hi in [("-1",".3"),("nan",".3"),(".1","inf"),(".4",".4"),(".4",".3"),("0",".8"),("0",".1")]:
            self.cli(video,"--start",lo,"--end",hi,"--dry-run",code=2)
        for i in range(4):
            Image.new("RGB",(8,8),(i,0,0)).save(self.d/f"{i}.png")
        self.assertEqual(self.cli(".","--input-fps",10,"--start",".2","--dry-run")["input"]["frames"],2)

    def test_variable_video(self):
        import runpy
        from unittest.mock import patch
        from types import SimpleNamespace
        video = self.d/"v.mkv"
        subprocess.run(["ffmpeg","-loglevel","error","-f","lavfi","-i",
                        "testsrc=s=64x48:r=10:d=0.4","-vf","setpts=N*(N+1)/2",
                        "-vsync","0","-c:v","ffv1",video],check=True)
        result = self.cli(video,"--formats","sprite,apng")
        plan = self.cli(video,"--dry-run")
        self.assertEqual(plan["input"]["frames"],result["recommended"]["frames"])
        self.assertEqual(result["duration_ms"],700)
        self.assertEqual({(c["frames"],c["max_display_error_ms"]) for c in result["candidates"]},
                         {(4,0),(2,50)})
        load = runpy.run_path(str(ROOT/self.tool))["load"]
        run = load.__globals__["run"]
        def missing(*cmd):
            raw = run(*cmd)
            if "-show_frames" in cmd:
                info = json.loads(raw)
                del info["frames"][1]["best_effort_timestamp_time"]
                return json.dumps(info)
            return raw
        with patch.dict(load.__globals__,run=missing):
            _,ends,_,warning = load(SimpleNamespace(input=video))
        self.assertIn("等間隔",warning)
        self.assertEqual(ends,[175,350,525,700])

    tool = "anim-pack"

    @unittest.skipUnless(shutil.which("gifski"), "gifski unavailable")
    def test_gif_budget(self):
        src = self.d/"frames"
        src.mkdir()
        for i in range(4):
            Image.new("RGB",(24,20),(60*i,30,90)).save(src/f"{i}.png")
        r = self.cli(src,"--formats","gif","--input-fps",10,"--embed-html")
        best = r["recommended"]
        self.assertEqual((best["format"],best["frames"]),("gif",4))
        self.assertEqual(best["decoded_duration_ms"],400)
        self.assertLessEqual(best["bytes"],r["budget_bytes"])
        self.assertIn("data:image/gif", (self.d/"packed/preview.html").read_text())
        with Image.open(self.d/"packed"/best["file"]) as im:
            self.assertEqual(im.n_frames,4)
            self.assertEqual(im.info["loop"],0)

    def test_play_count(self):
        for i in range(3):
            Image.new("RGB",(32,24),(i*100,20,90)).save(self.d/f"{i}.png")
        formats = ["apng","webp","sprite"]
        if shutil.which("gifski"):
            formats.append("gif")
        for count in (1,3,0):
            folder = f"loop{count}"
            result = self.cli(".","--loops",count,"--formats",",".join(formats),
                              "--input-fps",10,"--out",folder)
            self.assertEqual(result["loops"],count)
            self.assertEqual({c["format"] for c in result["candidates"]},set(formats),result["warnings"])
            for c in result["candidates"]:
                path = self.d/folder/c["file"]
                if c["format"]=="sprite":
                    css = path.with_suffix(".css").read_text()
                    self.assertIn(f"steps(1,end) {count} forwards" if count else "steps(1,end) infinite",css)
                else:
                    with Image.open(path) as im:
                        expected = {1:None,3:2,0:0}[count] if c["format"]=="gif" else count
                        self.assertEqual(im.info.get("loop"),expected)
        for count in (-1,65536,"abc"):
            self.cli(".","--loops",count,code=2)
        for extra,code in [(["--dry-run"],0),([],1)]:
            r = self.cli(".","--loops",3,"--formats","avif",*extra,code=code)
            self.assertFalse(r["candidates"])
            self.assertIn("avif",r["warnings"][0])

    def test_rotated_vfr_playback(self):
        y,x = np.indices((24,32))
        frames = [Image.fromarray(np.dstack((x*7,y*9,x*0+i*50)).astype("uint8"))
                  for i in range(5)]
        # PTS in tenths of a second: 0, 1, 3, 6, 10.
        subprocess.run(["ffmpeg","-v","error","-f","rawvideo","-pix_fmt","rgb24",
                        "-s","32x24","-r","10","-i","-","-vf","setpts=N*(N+1)/2",
                        "-fps_mode","passthrough","-c:v","libx264rgb","-crf","0","src.mp4"],
                       cwd=self.d,input=b"".join(f.tobytes() for f in frames),check=True)
        for angle in (90,180,270):
            name = f"rot{angle}.mp4"
            subprocess.run(["ffmpeg","-v","error","-display_rotation:v:0",str(angle),"-i",
                            "src.mp4","-c","copy",name],cwd=self.d,check=True)
            top = 2 if angle==180 else 5
            for start,stop,ends in [(.03,.95,(350,650,850,920)),(.1,1,(400,700,900))]:
                with self.subTest(angle=angle,start=start):
                    folder = f"out{angle}-{start}"
                    r = self.cli(name,"--start",start,"--end",stop,"--crop",f"17:21:3:{top}",
                                 "--reverse","--speed",1.3,"--formats","apng","--out",folder)
                    row = next(c for c in r["candidates"] if c["width"]==17 and c["frames"]==len(ends))
                    with Image.open(self.d/folder/row["file"]) as im:
                        elapsed = 0
                        self.assertEqual(im.n_frames,len(ends))
                        for i,end in enumerate(ends):
                            im.seek(i)
                            expected = np.rot90(np.asarray(frames[3-i]),angle//90)[top:top+21,3:20]
                            np.testing.assert_array_equal(np.asarray(im.convert("RGB")),expected)
                            elapsed += im.info["duration"]
                            self.assertAlmostEqual(elapsed,round(end/1.3),places=3)

    def test_paths_rotation(self):
        src = "奇数 動画.mp4"
        rotated = "回転 90.mp4"
        for args in [["-f","lavfi","-i","testsrc=s=35x23:r=4:d=1","-c:v","libx264","-pix_fmt","yuv444p",src],
                     ["-display_rotation:v:0","90","-i",src,"-c","copy",rotated]]:
            subprocess.run(["ffmpeg","-v","error",*args],cwd=self.d,check=True)
        for path,w,h in [(src,35,23),(rotated,23,35)]:
            best = self.cli(path,"--out",path+" 出力","--formats","apng")["recommended"]
            self.assertEqual((best["width"],best["height"]),(w,h))
        for path in ("壊れた 画像.png","壊れた 動画.mp4"):
            (self.d/path).write_bytes(b"invalid")
            self.cli(path,code=2)

    def test_endpoint_holds(self):
        frames = [Image.new("RGB",(20,20),(60*i,0,0)) for i in range(4)]
        frames[0].save(self.d/"h.gif",save_all=True,append_images=frames[1:],duration=100)
        args = ["h.gif","--reverse","--speed",2,"--formats","apng","--loops",3,
                "--hold-first-ms",90,"--hold-last-ms",170]
        for folder,extra,delays in [("one",[],[140,50,50,220]),
                                    ("two",["--ping-pong"],[140,50,50,220,50,50])]:
            r = self.cli(*args,*extra,"--out",folder)
            self.assertEqual(self.cli(*args,*extra,"--dry-run")["input"]["duration_ms"],sum(delays))
            self.assertEqual(r["duration_ms"],sum(delays))
            for row in r["candidates"]:
                n = row["frames"]
                if n==len(delays):
                    self.assertEqual(row["max_display_error_ms"],0)
                with Image.open(self.d/folder/row["file"]) as im:
                    self.assertEqual(im.info["loop"],3)
                    for i in range(n):
                        im.seek(i)
                        end = n//2 if extra else n-1
                        self.assertEqual(im.info["duration"],50*len(delays)/n+
                                         (90 if i==0 else 170 if i==end else 0))
                        if i in (0,end):
                            self.assertEqual(im.getpixel((0,0))[0],180 if i==0 else 0)
        for flag,value in [("--hold-first-ms",-1),("--hold-last-ms",60000),("--hold-last-ms","0.5")]:
            self.cli("h.gif",flag,value,"--dry-run",code=2)

    def test_ping_pong(self):
        frames = [Image.new("RGB",(20,20),(60*i,0,0)) for i in range(4)]
        frames[0].save(self.d/"p.gif",save_all=True,append_images=frames[1:],duration=[60,200,140,80])
        args = ["p.gif","--reverse","--speed",2,"--formats","apng","--ping-pong"]
        dry = self.cli(*args,"--dry-run")
        r = self.cli(*args)
        self.assertEqual((dry["input"]["duration_ms"],r["duration_ms"],r["duration_error_ms"]),(410,410,0))
        self.assertEqual({x["frames"] for x in dry["candidates"]},{6,4,2})
        best = r["recommended"]
        self.assertEqual((best["frames"],best["max_display_error_ms"]),(6,0))
        with Image.open(self.d/"packed"/best["file"]) as im:
            self.assertEqual(im.n_frames,6)
            for i,(level,delay) in enumerate(zip([180,120,60,0,60,120],[40,70,100,30,100,70])):
                im.seek(i)
                self.assertEqual((im.getpixel((0,0))[0],im.info["duration"]),(level,delay))
        small = min(x["bytes"] for x in r["candidates"])
        limited = self.cli(*args,"--out","small","--budget-mb",small/1048576)
        self.assertEqual(limited["recommended"]["bytes"],small)
        self.assertIsNone(self.cli(*args,"--out","tiny","--budget-mb",1e-6)["recommended"])

    def test_playback(self):
        frames = [Image.new("RGB",(20,20),(i*90,0,0)) for i in range(3)]
        frames[0].save(self.d/"v.gif",save_all=True,append_images=frames[1:],duration=[60,200,140])
        args = ["v.gif","--reverse","--speed",2,"--formats","apng","--embed-budget-mb",1]
        self.assertEqual(self.cli(*args,"--dry-run")["input"]["duration_ms"],200)
        r = self.cli(*args)
        self.assertEqual((r["duration_ms"],r["duration_error_ms"]),(200,0))
        self.assertEqual(r["recommended"]["embed_bytes"],(self.d/"packed/preview.html").stat().st_size)
        row = next(x for x in r["candidates"] if x["frames"]==3)
        self.assertTrue(row["original_timing"])
        with Image.open(self.d/"packed"/row["file"]) as im:
            for i,ms in enumerate([70,100,30]):
                im.seek(i)
                self.assertEqual(im.getpixel((0,0))[0],180-90*i)
                self.assertAlmostEqual(im.info["duration"],ms)
        self.assertIsNone(self.cli(*args,"--out","tiny","--budget-mb",1e-6)["recommended"])
        for speed in (0,-1,"nan","inf",.001):
            self.cli("v.gif","--speed",speed,code=2)

    def test_timing(self):
        frames = [Image.new("RGB",(20,20),(i*90,0,0)) for i in range(3)]
        frames[0].save(self.d/"timing.gif",save_all=True,append_images=frames[1:],duration=[50,200,50])
        r = self.cli("timing.gif")
        self.assertEqual(r["duration_error_ms"],0)
        self.assertEqual(r["uniform_max_error_ms"],50)
        self.assertTrue(r["warnings"])
        for fmt in ("webp","apng","sprite"):
            row = next(x for x in r["candidates"] if x["format"]==fmt and x["frames"]==3)
            self.assertTrue(row["original_timing"])
            path = self.d/"packed"/row["file"]
            if fmt=="sprite":
                self.assertIn("16.66666667%",path.with_suffix(".css").read_text())
            else:
                with Image.open(path) as im:
                    for i,d in enumerate([50,200,50]):
                        im.seek(i)
                        im.load()
                        self.assertEqual(im.info["duration"],d)
        self.assertFalse(self.cli("timing.gif","--max-fps",7,"--out","low")["recommended"]["original_timing"])

    def test_keep(self):
        for i in range(4):
            Image.new("RGB",(16,16),(i*60,0,0)).save(self.d/f"{i}.png")
        out = self.d/"packed"
        out.mkdir()
        link = out/"sprite-8-2-100.png"
        link.symlink_to(self.d/"0.png")
        original = link.read_bytes()
        args = [".","--formats","sprite","--keep"]
        r = self.cli(*args,"recommended","--force")
        self.assertEqual([x for x in r["candidates"] if x["kept"]],[r["recommended"]])
        self.assertEqual(len(list(out.iterdir())),3)
        self.assertTrue(link.is_symlink())
        self.assertEqual(link.read_bytes(),original)
        self.cli(*args,"top2","--out","two")
        self.assertEqual(len(list((self.d/"two").iterdir())),4)
        self.cli(*args,"top0",code=2)
        self.cli(*args,"recommended","--out","none","--budget-mb","1e-8")
        self.assertFalse(list((self.d/"none").iterdir()))

    def test_poster(self):
        import base64
        for i in range(3):
            Image.new("RGBA",(32,24),(i*80,0,0,120)).save(self.d/f"{i}.png")
        args = [".","--formats","apng","--poster","--keep","recommended"]
        result = self.cli(*args,"--embed-html")
        png = self.d/"packed/poster.png"
        with Image.open(png) as im:
            self.assertEqual(im.getpixel((0,0)),(80,0,0,120))
        self.assertEqual(result["poster"]["bytes"],png.stat().st_size)
        html = (self.d/"packed/preview.html").read_bytes()
        self.assertIn(base64.b64encode(png.read_bytes()),html)
        self.assertEqual(result["recommended"]["embed_bytes"],len(html))
        small = self.cli(*args,"--out","small","--embed-budget-mb",(len(html)-1)/1048576)
        self.assertTrue((self.d/"small/poster.png").exists())
        self.assertTrue(small["recommended"] is None or small["recommended"]["embed_bytes"]<len(html))

    def test_embed_budget(self):
        for i in range(3):
            Image.new("RGB",(32,24),(i*80,0,0)).save(self.d/f"{i}.png")
        args = [".","--formats","sprite"]
        best = self.cli(*args,"--embed-budget-mb",1)["recommended"]
        size = (self.d/"packed/preview.html").stat().st_size
        self.assertEqual(best["embed_bytes"],size)
        self.assertIn("prefers-reduced-motion",(self.d/"packed/preview.html").read_text())
        self.assertFalse((self.d/"packed/poster.png").exists())
        for name,html,asset in [("small",1,1048576),("tiny",size,1)]:
            r = self.cli(*args,"--out",name,"--embed-budget-mb",html/1048576,"--budget-mb",asset/1048576)
            self.assertIsNone(r["recommended"])
            self.assertFalse((self.d/name/"preview.html").exists())

    def test_dry_run(self):
        for i in range(3):
            Image.new("RGB",(32,24),(i*80,0,0)).save(self.d/f"{i}.png")
        before = set(self.d.iterdir())
        r = self.cli(".","--dry-run","--embed-html","--formats","webp")
        self.assertTrue(r["dry_run"])
        self.assertEqual(r["input"]["frames"],3)
        self.assertEqual(len(r["candidates"]),18)
        self.assertEqual(set(self.d.iterdir()),before)

    def test_interleaved(self):
        video = self.d/"mixed.ts"
        subprocess.run(["ffmpeg","-v","error","-f","lavfi","-i","testsrc2=s=96x64:r=25:d=1",
                        "-f","lavfi","-i","sine=d=1","-c:v","mpeg2video","-bf","2",
                        "-c:a","mp2",video],check=True)
        self.assertEqual(self.cli(video,"--dry-run")["input"]["frames"],25)
        self.assertEqual(self.cli(video,"--formats","sprite")["recommended"]["frames"],25)

    def test_avif(self):
        if "libaom-av1" not in subprocess.check_output(["ffmpeg","-hide_banner","-encoders"],text=True) or "avif" not in subprocess.check_output(["ffmpeg","-hide_banner","-muxers"],text=True).split():
            self.skipTest("FFmpeg AVIF unavailable")
        for i in range(3):
            Image.new("RGB",(32,24),(i*90,50,100)).save(self.d/f"{i}.png")
        args = (".","--formats","avif","--input-fps",12,"--embed-html")
        r = self.cli(*args)
        self.assertFalse(r["warnings"])
        self.assertEqual(r["recommended"]["frames"],3)
        self.assertTrue(all(row["ssim"] is not None for row in r["candidates"]))
        self.assertIn("data:image/avif",(self.d/"packed/preview.html").read_text())
        frames = [Image.new("RGBA",(32,24),(90,50,100,a)) for a in (0,128,255)]
        frames[0].save(self.d/"vary.png",save_all=True,append_images=frames[1:],duration=[40,130,70])
        result = self.cli("vary.png","--formats","avif","--out","vary")
        self.assertFalse([w for w in result["warnings"] if "除外" in w or "取得不可" in w])
        row = result["recommended"]
        probe = subprocess.check_output(["ffprobe","-v","error","-show_entries",
            "frame=stream_index,duration_time","-of","json",self.d/"vary"/row["file"]])
        tracks = {}
        for frame in json.loads(probe)["frames"]:
            tracks.setdefault(frame["stream_index"],[]).append(round(float(frame["duration_time"])*1000))
        self.assertEqual([v for v in tracks.values() if len(v)>1],[[40,130,70]]*2)
        self.assertGreater(row["ssim"],.98)
        self.assertLessEqual(row["max_display_error_ms"],1)

    def test_jobs(self):
        for i in range(6):
            Image.fromarray(np.random.default_rng(i).integers(0,256,(60,96,4),dtype='uint8')).save(self.d/f"{i}.png")
        args = [".","--budget-mb",.1,"--embed-html"]
        serial = self.cli(*args)
        self.assertEqual({r["format"] for r in serial["candidates"]},{"webp","sprite","apng"})
        self.assertEqual(serial,self.cli(*args,"--jobs",3,"--out","parallel"))
        for f in (self.d/"packed").iterdir():
            self.assertEqual(f.read_bytes(),(self.d/"parallel"/f.name).read_bytes())
        self.cli(".","--jobs",0,code=2)

    def test_containers(self):
        for ext,codec in [("webm","libvpx-vp9"),("mov","mjpeg"),("mkv","ffv1"),("avi","mpeg4")]:
            with self.subTest(ext=ext):
                video = self.d/("clip."+ext)
                subprocess.run(["ffmpeg","-v","error","-f","lavfi","-i",
                                "testsrc=s=96x64:r=8:d=1","-c:v",codec,video],check=True)
                self.assertEqual(self.cli(video,"--dry-run")["input"]["frames"],8)
                r = self.cli(video,"--formats","webp","--out",ext)
                self.assertEqual(r["recommended"]["frames"],8)
        audio = self.d/"audio.mov"
        subprocess.run(["ffmpeg","-v","error","-f","lavfi","-i","sine=d=1",audio],check=True)
        self.cli(audio,code=2)
        (self.d/"bad.mkv").write_bytes(b"broken")
        self.cli("bad.mkv",code=2)

    def test_video(self):
        subprocess.run(["ffmpeg","-loglevel","error","-f","lavfi","-i",
                        "testsrc2=s=96x64:r=12:d=1","-c:v","mpeg4","v.mp4"],cwd=self.d,check=True)
        plan = self.cli("v.mp4","--dry-run")
        self.assertEqual(plan["input"]["frames"],12)
        self.assertFalse((self.d/"packed").exists())
        r = self.cli("v.mp4","--budget-mb",0.01,"--embed-html")
        best = r["recommended"]
        self.assertLessEqual(best["bytes"],10485)
        self.assertEqual(best["fps"],12)
        self.assertEqual(best,max((x for x in r["candidates"] if x["bytes"]<=10485),
                                  key=lambda x:(x["fps"],x["width"],x["quality"])))
        for x in r["candidates"]:
            with Image.open(self.d/"packed"/x["file"]) as im:
                if x["format"]!="sprite":
                    self.assertEqual(im.n_frames,x["frames"])
                    im.seek(im.n_frames-1)
                    im.load()
        self.assertIn("data:image/",(self.d/"packed/preview.html").read_text())

    def test_background(self):
        (self.d/"seq").mkdir()
        for i in range(4):
            im = Image.new("RGBA",(48,32))
            im.paste((255,0,0,128),(4+i,4,28+i,24))
            im.paste((0,255,0,255),(8+i,8,20+i,20))
            im.save(self.d/f"seq/{i}.png")
        args = ("seq","--input-fps",10,"--formats","apng,gif","--poster")
        for folder,flags in (("plain",[]),("flat",["--background","#204060"])):
            r = self.cli(*args,"--out",folder,*flags)
            for fmt in (["apng","gif"] if shutil.which("gifski") else ["apng"]):
                if fmt=="gif" and not flags:
                    self.assertFalse(any(c["format"]=="gif" for c in r["candidates"]))
                    self.assertTrue(any("透過不一致" in w for w in r["warnings"]))
                    continue
                row = max((c for c in r["candidates"] if c["format"]==fmt and
                           c["width"]==48 and c["frames"]==4),key=lambda c:c["quality"])
                with Image.open(self.d/folder/row["file"]) as im:
                    frame = im.convert("RGBA")
                    pixel = frame.getpixel((6,6))
                    if __name__=="__main__":
                        print(folder,fmt,row["quality"],row["bytes"],pixel)
                    if flags:
                        self.assertEqual(frame.getchannel("A").getextrema(),(255,255))
                    if fmt=="apng":
                        self.assertEqual(pixel,(144,32,48,255) if flags else (255,0,0,128))
                        self.assertEqual(frame.getpixel((10,10)),(0,255,0,255))
            with Image.open(self.d/folder/"poster.png") as im:
                self.assertEqual(im.getpixel((0,0)),(32,64,96,255) if flags else (0,0,0,0))
        for bad in ("#abc","#11223300","red"):
            self.cli(*args,"--dry-run","--background",bad,code=2)

    def test_alpha(self):
        (self.d/"seq").mkdir()
        for i in range(6):
            im = Image.new("RGBA",(32,24))
            im.paste((255,0,0,128),(i,2,i+8,12))
            im.save(self.d/f"seq/{i}.png")
        r = self.cli("seq","--input-fps",6)
        selected = [x for x in r["candidates"] if x["width"]==32 and x["frames"]==6]
        self.assertEqual({x["format"] for x in selected},{"webp","apng","sprite"})
        for x in selected:
            with Image.open(self.d/"packed"/x["file"]) as im:
                self.assertEqual(im.convert("RGBA").getchannel("A").getextrema(),(0,128))
        self.cli("seq",code=2)
        self.assertIsNone(self.cli("seq","--budget-mb","0.000001","--input-fps",6,"--force")["recommended"])
        for fmt in ["apng","webp"]:
            f = next(x["file"] for x in selected if x["format"]==fmt)
            self.assertEqual(self.cli("packed/"+f,"--formats","sprite","--out",fmt)["duration_ms"],1000)

    def test_gif(self):
        frames = [Image.new("RGB",(24,16),(i*50,20,30)) for i in range(5)]
        frames[0].save(self.d/"in.gif",save_all=True,append_images=frames[1:],duration=100,loop=0)
        r = self.cli("in.gif","--formats","apng","--width",20,"--max-fps",8)
        self.assertEqual(r["duration_ms"],500)
        self.assertEqual(r["recommended"]["width"],20)
        self.assertEqual(r["recommended"]["frames"],4)

    def test_limit(self):
        (self.d/"seq").mkdir()
        for i in range(241):
            (self.d/f"seq/{i}.png").touch()
        self.cli("seq",code=2)

    def test_pixel_cap_autoscale(self):
        (self.d/"big").mkdir()
        for i in range(20):
            Image.new("RGB",(1600,1600),(i*10,40,80)).save(self.d/"big"/f"{i:02d}.png")
        r = subprocess.run([ROOT/self.tool,"big","--dry-run","--formats","webp","--json"],
                           cwd=self.d,capture_output=True,text=True)
        self.assertEqual(r.returncode,0,r.stderr)
        self.assertIn("自動縮小",r.stderr)
        data = json.loads(r.stdout)
        self.assertTrue(any("自動縮小" in w for w in data["warnings"]))
        inp = data["input"]
        self.assertLess(inp["width"],1600)
        self.assertLessEqual(inp["width"]*inp["height"]*inp["frames"],48000000)
        r2 = self.cli("big","--formats","webp","--width",320,"--max-fps",4)
        self.assertTrue(any("自動縮小" in w for w in r2["warnings"]))
        self.assertEqual(max(c["width"] for c in r2["candidates"]),320)

    def test_loop_xfade(self):
        (self.d/"seq").mkdir()
        for i in range(10):
            color = 0 if i < 5 else 255
            Image.new("RGB",(20,20),(color,color,color)).save(self.d/"seq"/f"{i:02d}.png")
        self.cli("seq","--input-fps",10,"--loop-xfade",0.3,"--ping-pong",code=2)
        self.cli("seq","--input-fps",10,"--loop-xfade",0.3,"--reverse",code=2)
        self.cli("seq","--input-fps",10,"--loop-xfade",0,code=2)
        self.cli("seq","--input-fps",10,"--loop-xfade",-0.1,code=2)
        self.cli("seq","--input-fps",10,"--loop-xfade",0.5,code=2)
        dry = self.cli("seq","--input-fps",10,"--loop-xfade",0.3,"--dry-run","--formats","sprite")
        self.assertEqual(dry["input"]["frames"],7)
        self.assertEqual(dry["input"]["duration_ms"],700)
        res = self.cli("seq","--input-fps",10,"--loop-xfade",0.3,"--formats","sprite,webp")
        self.assertEqual(res["duration_ms"],700)
        self.assertIsNotNone(res["recommended"])
        sprite_row = next(c for c in res["candidates"] if c["format"]=="sprite" and c["frames"]==7 and c["width"]==20)
        with Image.open(self.d/"packed"/sprite_row["file"]) as sheet:
            p0 = sheet.getpixel((10,10))[0]
            self.assertTrue(20 < p0 < 235, f"expected blended frame 0, got {p0}")

class Shot(Fixture):
    def test_html_report(self):
        import base64
        a = np.zeros((100,120,3),np.uint8)
        b = a.copy()
        b[4:12,6:10] = b[32:55,40:45] = 255
        path = self.d/"delta/report.html"
        self.compare(a,b,code=1)
        self.assertFalse(path.exists())
        result = self.compare(a,b,"--html-report","--per-image",1,code=1)
        html = path.read_text()
        self.assertEqual(html.count('src="data:image/png;base64,'),3)
        for name in ["marked.png",*result["pages"]]:
            self.assertIn(base64.b64encode((path.parent/name).read_bytes()).decode(),html)
        self.compare(a,a,"--html-report")
        self.assertIn("変更なし",path.read_text())

    def test_config(self):
        a = np.zeros((5,6),np.uint8)
        b = np.repeat([[8,15,25]],2,axis=1).repeat(5,axis=0).astype(np.uint8)
        def read(*extra):
            return self.compare(a,b,*extra,code=1)["changed_pixels"]
        self.check_config("threshold = 20",read,"--threshold",12,10,20,5,30)

    def test_batch(self):
        for folder in ("old","new"):
            (self.d/folder).mkdir()
            Image.new("L",(5,5)).save(self.d/folder/"z.png")
        def run(code):
            r = subprocess.run([ROOT/self.tool,"--batch","old","new","--force"],
                               cwd=self.d,capture_output=True,text=True)
            self.assertEqual(r.returncode,code,r.stderr)
            data = validated(self.tool,r.stdout)
            self.assertEqual(set(data),{"total","failed","changed","unchanged","items"})
            self.assertIn(f"変更あり {data['changed']}件",r.stderr)
            self.assertIn(f"失敗 {data['failed']}件",r.stderr)
            expected = "算出不可" if data["failed"]==data["total"] else ("100.00000%" if code else "0.00000%")
            self.assertIn("最大変更率 "+expected,r.stderr)
            return data
        self.assertEqual(run(0)["unchanged"],1)
        Image.new("L",(5,5),255).save(self.d/"new/z.png")
        self.assertEqual(run(1)["changed"],1)
        (self.d/"new/a.png").touch()
        result = run(2)
        self.assertEqual(result["failed"],1)
        self.assertEqual(result["items"][1]["changed_pixels"],25)
        (self.d/"new/z.png").write_bytes(b"")
        self.assertEqual(run(2)["failed"],2)

    def test_statusbar(self):
        for w,h in [(414,794),(207,397)]:
            a = np.zeros((h,w),np.uint8)
            b = np.zeros((2*h,2*w),np.uint8)
            edge = round(h*44/794)
            b[:2*edge] = 255
            args = ["--allow-resize","--threshold",0,"--ignore-preset","statusbar"]
            result = self.compare(a,b,*args)
            self.assertEqual(result["ignore_rects"],[[0,0,w,edge]])
            self.assertEqual(result["changed_pixels"],0)
            b[2*edge:2*edge+2] = 255
            self.assertEqual(self.compare(a,b,*args,code=1)["changed_pixels"],w)

    def test_fractional_boundary(self):
        a = np.zeros((794,414),np.uint8)
        args = ["--allow-resize","--ignore-preset","statusbar"]
        for h in (853,896,1000,1334):
            b = np.zeros((h,round(414*h/794)),np.uint8)
            edge = round(h*44/794)
            b[:edge] = 255
            self.assertEqual(self.compare(a,b,*args)["changed_pixels"],0)
            b[edge] = 255
            result = self.compare(a,b,*args,code=1)
            self.assertEqual(result["changed_pixels"],414)
            self.assertEqual(result["regions"][0]["y"],44)

    def test_ignore_rect(self):
        a = np.zeros((20,30),np.uint8)
        b = a.copy()
        b[:4,:5] = b[:4,25:] = 255
        args = ["--ignore-rect","0,0,5,4","--ignore-rect","25,0,8,4"]
        r = self.compare(a,b,*args)
        self.assertEqual((r["status"],r["changed_pixels"]),("変更なし",0))
        self.assertEqual(r["ignore_rects"],[[0,0,5,4],[25,0,8,4]])
        b[4:6,:5] = 255
        self.assertEqual(self.compare(a,b,*args,code=1)["changed_pixels"],10)
        self.compare(a,b,"--ignore-rect","0,0,0,2",code=2)

    def test_antialias(self):
        from PIL import ImageDraw
        def label(x,ink):
            im = Image.new("L",(160,40),255)
            ImageDraw.Draw(im).text((x,3),"Screen 123",fill=ink)
            return np.asarray(im)
        white = label(2,255)
        self.assertEqual(self.compare(white,label(2,243))["changed_pixels"],0)
        dark = label(2,50)
        shifted = self.compare(dark,label(3,50),code=1)
        faint = self.compare(white,label(2,235),code=1)
        self.assertGreater(shifted["changed_pixels"],faint["changed_pixels"])

    def test_dense(self):
        a = np.zeros((794,414),np.uint8)
        b = a.copy()
        b[::2,::2] = 255
        r = self.compare(a,b,"--merge-gap",512,code=1)
        self.assertEqual(r["regions"],[dict(x=0,y=0,width=413,height=793,pixels=82179)])
        b[100:700] = 0
        self.assertEqual(self.compare(a,b,"--merge-gap",512,code=1)["region_count"],2)

    tool = "shot-delta"

    def compare(self, a, b, *extra, code=0):
        for name,data in zip(["a.png","b.png"],[a,b]):
            Image.fromarray(data).save(self.d/name)
        return self.cli("a.png","b.png","--force",*extra,code=code)

    def test_resize_guard(self):
        a = np.full((20,30,3),80,np.uint8)
        b = np.full((40,15,3),80,np.uint8)
        self.compare(a,b,code=2)
        r = self.compare(a,b,"--allow-resize")
        self.assertEqual(r["comparison_size"],[15,20])
        b[:] = 255
        self.assertEqual(self.compare(a,b,"--allow-resize",code=1)["changed_pixels"],300)
        (self.d/"bad.png").write_bytes(b"broken")
        self.cli("bad.png","b.png",code=2)
        Image.new("1",(4001,4000)).save(self.d/"large.png")
        self.cli("a.png","large.png","--allow-resize",code=2)

    def test_jpeg_preset(self):
        from PIL import ImageDraw
        image = Image.new("RGB",(240,160),"white")
        draw = ImageDraw.Draw(image)
        for i in range(6):
            draw.rectangle((13,9+22*i,196,24+22*i),fill=(32+30*i,50+30*i,64+30*i))
        image.save(self.d/"a.png")
        args = ("a.png","b.jpg","--dry-run","--min-area",1)
        preset = ("--threshold-preset","jpeg")
        for quality in (80,85,90,95):
            image.save(self.d/"b.jpg",quality=quality)
            self.assertGreater(self.cli(*args,code=1)["changed_pixels"],0)
            self.assertEqual(self.cli(*args,*preset)["changed_pixels"],0)
        draw.rectangle((208,32,223,47),fill=(128,128,128))
        image.save(self.d/"b.jpg",quality=85)
        self.assertEqual(self.cli(*args,*preset,code=1)["changed_pixels"],256)
        self.cli(*args,*preset,"--threshold",1,code=2)

    def test_threshold_rgba(self):
        a = np.zeros((10,40,4),np.uint8)
        a[:,:,3] = 255
        b = a.copy()
        for i in range(4):
            b[:,10*i:10*i+2,i] = 242 if i==3 else 13
        default = self.compare(a,b,code=1)
        flag = "--threshold-rgba"
        self.assertEqual(default,self.compare(a,b,flag,"12,12,12,12",code=1))
        for i in range(4):
            values = ["13"]*4
            values[i] = "12"
            r = self.compare(a,b,flag,",".join(values),"--threshold",255,code=1)
            self.assertEqual(r["regions"],[dict(x=i*10,y=0,width=2,height=10,pixels=20)])
        for bad in ("0,1,2","0,0,0,256","0,0,-1,0"):
            self.compare(a,b,flag,bad,code=2)

    def test_alpha_only(self):
        a = np.zeros((20,20,4),np.uint8)
        b = a.copy()
        b[1:4,2:6,3] = 13
        b[8:12,:,3] = 12
        b[15:,:,:3] = 255
        r = self.compare(a,b,code=1)
        self.assertEqual(r["regions"],[dict(x=2,y=1,width=4,height=3,pixels=12)])

    def test_many(self):
        a = np.zeros((410,400),np.uint8)
        b = a.copy()
        b[:400:4,::4] = 255
        b[405:408,:5] = 255
        r = self.compare(a,b,"--merge-gap",0,"--min-area",1,"--max-regions",7,"--per-image",3,code=1)
        self.assertEqual((r["region_count"],r["changed_pixels"]),(10001,10015))
        self.assertEqual([x["pixels"] for x in r["regions"]],[15]+[1]*6)
        self.assertEqual(r["pages"],["changes.png","changes-002.png","changes-003.png"])
        for page in r["pages"]:
            with Image.open(self.d/"delta"/page) as im:
                im.verify()
        self.compare(a,b,"--per-image",0,code=2)

    def test_merge_distances(self):
        # Pairs of 4px squares, with horizontal, vertical and diagonal gaps.
        original = np.zeros((32,32,3),np.uint8)
        for dx,dy in [(1,0),(0,1),(1,1)]:
            for gap in (1,2,3,4,6,12):
                changed = original.copy()
                changed[:4,:4] = 255
                x,y = dx*(4+gap),dy*(4+gap)
                changed[y:y+4,x:x+4] = 255
                result = self.compare(original,changed,code=1)
                self.assertEqual(result["changed_pixels"],32)
                self.assertEqual(result["region_count"],1 if gap<=3 else 2)
                override = 0 if gap<=3 else gap
                self.assertEqual(self.compare(original,changed,"--merge-gap",override,
                                              code=1)["region_count"],2 if gap<=3 else 1)
        self.compare(original,changed,"--merge-gap",-1,code=2)

    def test_fill_ignored(self):
        a = np.full((50,60,4),120,np.uint8)
        b = a.copy()
        b[3:12,12:23] = 255
        args = ("--export-regions","--padding",5,"--ignore-preset","statusbar",
                "--ignore-rect","20,8,60,4","--ignore-rect","45,30,1,1")
        for fill in (False,True):
            r = self.compare(a,b,*args,*(["--fill-ignored"] if fill else []),code=1)
            self.assertEqual(r["changed_pixels"],87)
            crop = r["regions"][0]["crop"]
            for key,src in (("before",a),("after",b)):
                expected = src[:17,7:28].copy()
                if fill:
                    expected[:3] = (0,0,0,255)
                    expected[8:12,13:] = (0,0,0,255)
                with Image.open(self.d/"delta"/crop[key]) as im:
                    np.testing.assert_array_equal(np.asarray(im),expected)
        self.compare(a,b,"--fill-ignored",code=2)

    def test_fill_ignored_all(self):
        import base64
        a = np.full((50,60,4),120,np.uint8)
        b = a.copy()
        b[3:12,12:23] = 255
        folder = self.d/"delta"
        for flags in [[],["--export-regions","--fill-ignored"],
                      ["--fill-ignored-all"],["--export-regions","--fill-ignored-all"]]:
            r = self.compare(a,b,"--ignore-rect","20,8,60,4","--html-report",*flags,code=1)
            self.assertEqual(r["changed_pixels"],87)
            hidden = "--fill-ignored-all" in flags
            for name,coords in [("marked.png",[(22,10)]),("changes.png",[(23,40),(167,40)])]:
                with Image.open(folder/name) as im:
                    for xy in coords:
                        self.assertEqual(im.getpixel(xy)[:3]==(0,0,0),hidden)
                self.assertIn(base64.b64encode((folder/name).read_bytes()).decode(),
                              (folder/"report.html").read_text())
            if "--export-regions" in flags:
                with Image.open(folder/r["regions"][0]["crop"]["after"]) as im:
                    self.assertEqual(im.getpixel((10,7)),(0,0,0,255))

    def test_region_crops(self):
        a = np.zeros((50,60,3),np.uint8)
        b = a.copy()
        b[:10,:10] = 200
        b[-5:,-6:] = 140
        for pad in (0,3):
            r = self.compare(a,b,"--export-regions","--padding",pad,"--per-image",1,code=1)
            self.assertEqual(len(r["regions"]),2)
            for i,row in enumerate(r["regions"],1):
                crop = row["crop"]
                self.assertEqual(row["number"],i)
                x,y,w,h = [crop[k] for k in ("x","y","width","height")]
                self.assertEqual((x,y,w,h), (0,0,10+pad,10+pad) if i==1 else
                                 (54-pad,45-pad,6+pad,5+pad))
                for key,src in (("before",a),("after",b)):
                    self.assertEqual(crop[key],f"region-{i:03}-{key}.png")
                    with Image.open(self.d/"delta"/crop[key]) as im:
                        np.testing.assert_array_equal(np.asarray(im)[:,:,:3],src[y:y+h,x:x+w])
        self.compare(a,b,"--export-regions","--padding",-1,code=2)
        self.compare(a,b,"--padding",1,code=2)

    def test_min_area_synthetic(self):
        # Isolated speckles and small edits overlap in size. Vary orientation.
        a = np.zeros((160,150,3),np.uint8)
        b = a.copy()
        for i in range(8):
            for j,n in enumerate([1,2,3,4,5,7] if i<4 else [4,5,6,7,8,10]):
                y,x = 20*i,20*j
                h,w = (n,1) if i%2 else (1,n)
                b[y:y+h,x:x+w] = 64 if i<4 else 255
        baseline = self.compare(a,b,"--dry-run",code=1)
        for minimum,hits,false in [(1,24,24),(5,20,8),(6,16,4),(8,8,0)]:
            r = self.compare(a,b,"--dry-run","--min-area",minimum,code=1)
            self.assertEqual(sum(c["y"]>=80 for c in r["regions"]),hits)
            self.assertEqual(r["region_count"],hits+false)
            if minimum==6:
                self.assertEqual(r,baseline)
        b[:] = 0
        b[0,:3] = b[0,6:9] = 255
        self.assertEqual(self.compare(a,b,"--dry-run",code=1)["changed_pixels"],6)
        self.assertEqual(self.compare(a,b,"--dry-run","--min-area",7)["changed_pixels"],0)
        for value in (0,-1,"1.5"):
            self.compare(a,b,"--min-area",value,code=2)

    def test_region(self):
        a = np.zeros((100,120,3),np.uint8)
        b = a.copy()
        b[10:20,15:35] = 240
        b[0,0] = 255
        r = self.compare(a,b,code=1)
        self.assertEqual(r["regions"],[dict(x=15,y=10,width=20,height=10,pixels=200)])
        self.assertEqual(r["changed_ratio"],200/12000)
        for f in ("marked.png","changes.png"):
            with Image.open(self.d/"delta"/f) as im:
                im.verify()
        b[10:20,38:40] = 120
        self.assertEqual(self.compare(a,b,code=1)["region_count"],1)
        self.assertEqual(self.compare(a,b,"--merge-gap",2,code=1)["region_count"],2)

    def test_same_noise(self):
        a = np.full((100,120,3),120,np.uint8)
        self.assertEqual(self.compare(a,a)["status"],"変更なし")
        noise = np.random.default_rng(1).integers(-6,7,a.shape)
        self.assertEqual(self.compare(a,(a+noise).astype("uint8"))["changed_pixels"],0)
        self.compare(a,a[1:],code=2)

class Loop(Fixture):
    def test_batch_safety(self):
        for name in ("old","new","outside"):
            (self.d/name).mkdir()
        for folder in ("old","new"):
            Image.new("RGB",(16,16)).save(self.d/folder/"..test.png")
        Image.new("RGB",(16,16),"red").save(self.d/"old/z.png")
        self.audio(np.tile(self.phrase(),8)[:,None])
        (self.d/"link").symlink_to("outside")
        for tool,args,folder,leaf in [
            ("anim-pack",["old","--formats","apng","--poster"],"0001","poster.png"),
            ("shot-delta",["new","new"],"..test.png","marked.png"),
            ("loop-finder",["in.wav"],"0001","loop.wav")]:
            def blocked(out,*flags):
                r = subprocess.run([ROOT/tool,"--batch",*args,"--out",out,*flags],
                                   cwd=self.d,capture_output=True,text=True)
                self.assertEqual(r.returncode,2,r.stderr)
                self.assertGreater(json.loads(r.stdout)["failed"],0)
            blocked("link/nested","--force")
            blocked(args[0],"--force")
            root = self.d/tool
            root.mkdir()
            (root/folder).symlink_to(self.d/"outside")
            blocked(root,"--force")
            target = self.d/(tool+"-files")/folder/leaf
            target.parent.mkdir(parents=True)
            target.write_bytes(b"keep")
            blocked(target.parent.parent)
            self.assertEqual(target.read_bytes(),b"keep")
            target.rename(target.with_suffix(".saved"))
            target.symlink_to(self.d/"outside"/leaf)
            blocked(target.parent.parent,"--force")
            self.assertTrue(target.is_symlink())
        self.assertEqual(list((self.d/"outside").iterdir()),[])
        for folder in ("old","new"):
            Image.new("RGB",(16,16)).save(self.d/folder/"..\\escape.png")
        args = ["new","new"]
        r = subprocess.run([ROOT/"shot-delta","--batch",*args,"--out","tricky"],
                           cwd=self.d,capture_output=True,text=True)
        self.assertEqual(json.loads(r.stdout)["failed"],1)
        self.assertTrue((self.d/"tricky/..test.png/marked.png").is_file())

    def test_batch(self):
        self.audio(np.tile(self.phrase(),8)[:,None])
        args = [ROOT/self.tool,"--batch","--out","mix"]
        for inputs,code in [(["missing","in.wav","in.wav"],2),(["in.wav"],0)]:
            r = subprocess.run(args+inputs,cwd=self.d,capture_output=True,text=True)
            self.assertEqual(r.returncode,code,r.stderr)
            data = validated(self.tool,r.stdout)
            self.assertEqual(data["failed"],int(code==2))
            for i,row in enumerate(data["items"],1):
                if row["input"]=="in.wav":
                    self.assertEqual(row["status"],"ok")
                    self.assertTrue((self.d/"mix"/f"{i:04d}"/"loop.wav").is_file())
        self.cli("in.wav","in.wav",code=2)


    def test_config(self):
        self.audio(np.tile(self.phrase(),8)[:,None])
        def read(*extra):
            return len(self.cli("in.wav","--force",*extra)["candidates"])
        self.check_config("top = 1",read,"--top",5,1,5,3,3)

    def test_formats(self):
        block = np.random.default_rng(72).choice([-16384,16384],(8000,1))
        self.audio(np.tile(block,(8,1)))
        args = ["in.wav","--min-sec",.45,"--max-sec",.55]
        r = self.cli(*args)
        self.assertEqual((r["output"]["peak"],r["output"]["rms"]),(.5,.5))
        self.assertFalse(r["warnings"])
        for fmt in ("ogg","mp3"):
            row = self.cli(*args,"--format",fmt,"--export-top",1)["outputs"][0]
            self.assertTrue(row["file"].endswith("."+fmt))
            self.assertGreater(row["rms"],.1)
            self.assertGreaterEqual(row["peak"],row["rms"])
        self.audio(np.tile(np.where(block>0,32767,-32768),(8,1)))
        r = self.cli(*args,"--force")
        self.assertTrue(r["warnings"])
        self.assertTrue(r["output"]["clipping"])
        self.cli(*args,"--format","ogg","--out","bad.wav",code=2)

    def test_song(self):
        t = np.arange(24000)/16000
        intro = 7000*np.sin(2*np.pi*(120*t+42*t*t))*t/1.5
        outro = 6500*np.sin(2*np.pi*(330*t-33*t*t))*(1-t/1.5)
        self.audio(np.concatenate([intro,np.tile(self.phrase(),6),outro])[:,None])
        best = self.cli("in.wav")["recommended"]
        self.assertEqual(best["length"],1.2)
        self.assertGreaterEqual(best["start"],1.5)
        self.assertLessEqual(best["end"]+.25,8.7)

    def phrase(self,offset=0):
        t = np.arange(4800)/16000
        signal = np.concatenate([9000*np.sin(2*np.pi*f*t)*np.exp(-5*t)
                               for f in [196,247,294,220]])

        return np.interp(np.linspace(0,len(signal)-1,len(signal)+offset),
                         np.arange(len(signal)),signal)

    def test_wobble(self):
        rng = np.random.default_rng(55)
        blocks = [self.phrase(d) for d in (0,7,-4,5,-8,3,-6,2)]
        for i,b in enumerate(blocks):
            b[:4000] += rng.uniform(.1,.4)*blocks[i-1][-4000:]*np.exp(-np.arange(4000)/1800)
        signal = np.concatenate(blocks)
        self.audio((signal+rng.normal(0,900,len(signal)))[:,None])
        rows = self.cli("in.wav")["candidates"]
        self.assertAlmostEqual(rows[0]["length"],1.2,delta=.002)

    tool = "loop-finder"

    def audio(self,data,rate=16000):
        with wave.open(str(self.d/"in.wav"),"wb") as f:
            f.setparams((data.shape[1],2,rate,0,"NONE",""))
            f.writeframes(data.astype("<i2").tobytes())

    def test_adversarial(self):
        block = np.random.default_rng(27).integers(-6000,6000,8000)
        x = np.tile(block,8)
        cases = [np.column_stack((x,np.roll(x,173))),np.column_stack((x,-x)),
                 (x*np.linspace(0,1,len(x)))[:,None],(x+18000)[:,None]]
        for data in cases:
            self.audio(data)
            r = self.cli("in.wav","--min-sec",.45,"--max-sec",.55,"--force")
            best = r["recommended"]
            self.assertEqual(best["length"],.5)
            self.assertTrue(.9<=best["score"]<=1)
        self.audio(np.full((40000,1),18000))
        self.assertIsNone(self.cli("in.wav","--force")["recommended"])

    def test_bpm(self):
        self.audio(np.tile(np.random.default_rng(7).integers(-6000,6000,(16000,1)),(6,1)))
        args = ["in.wav","--top",1,"--force"]
        self.assertEqual(self.cli(*args)["recommended"]["bpm"],240)
        self.assertEqual(self.cli(*args,"--bpm-range","120-120.0")["recommended"]["length"],2)
        self.assertIsNone(self.cli(*args,"--bpm-range","300-400")["recommended"])
        for bad in ("0-120","120-90","nan-200"):
            self.cli(*args,"--bpm-range",bad,code=2)

    def test_ranked(self):
        self.audio(np.tile(np.random.default_rng(7).integers(-6000,6000,(8000,2)),(8,1)))
        args = ["in.wav","--out","音 楽.wav","--top",1,"--min-sec",.4,"--export-top",3]
        r = self.cli(*args)
        self.assertEqual(len(r["outputs"]),3)
        for i,item in enumerate(r["outputs"],1):
            c = r["candidates"][i-1]
            self.assertEqual(item["file"],f"音 楽-{i:02d}-{c['score']:.6f}.wav")
            with wave.open(str(self.d/item["file"])) as f:
                self.assertEqual(f.getnframes(),c["end_sample"]-c["start_sample"])
        self.assertFalse((self.d/"音 楽.wav").exists())
        self.cli(*args,code=2)
        self.cli("in.wav","--export-top",0,code=2)

    def test_bounds(self):
        rng = np.random.default_rng(2)
        intro = rng.integers(-8000,8000,(16000,1))
        block = rng.integers(-8000,8000,(8000,1))
        self.audio(np.vstack([intro,np.tile(block,(6,1)),intro]))
        args = ["in.wav","--min-sec",.4,"--force","--search-start"]
        r = self.cli(*args,1.00001,"--search-end",3.99999)
        self.assertTrue(r["candidates"])
        for row in r["candidates"]:
            self.assertGreaterEqual(row["start_sample"],16001)
            self.assertLessEqual(row["end_sample"]+320,63999)
        self.assertIsNone(self.cli(*args,0,"--search-end",1)["recommended"])
        self.cli(*args,2,"--search-end",1,code=2)
        self.cli(*args,6,code=2)

    def test_diversity(self):
        self.audio(np.tile(self.phrase(),8)[:,None])
        args = ["in.wav","--force"]
        old = self.cli(*args)["candidates"]
        self.assertGreater(len(old),1)
        rows = self.cli(*args,"--non-overlap")["candidates"]
        self.assertEqual(rows[0],old[0])
        self.assertGreater(len(rows),1)
        ordered = sorted(rows,key=lambda row:row["start_sample"])
        for a,b in zip(ordered,ordered[1:]):
            self.assertLessEqual(a["end_sample"],b["start_sample"])
        self.assertEqual(self.cli(*args,"--min-gap-sec","20")["candidates"],old[:1])
        self.cli(*args,"--min-gap-sec","-1",code=2)

    def test_waveform(self):
        self.audio(np.tile(np.random.default_rng(4).integers(-8000,8000,(8000,2)),(6,1)))
        args = ["in.wav","--min-sec",0.31,"--max-sec",1.1,"--top",2,"--waveform"]
        rows = self.cli(*args)["candidates"]
        self.assertEqual(len(rows),2)
        for i,row in enumerate(rows,1):
            self.assertEqual(row["waveform"],f"loop-{i:02d}-wave.png")
            with Image.open(self.d/row["waveform"]) as im:
                self.assertEqual(im.size,(1200,320))
                self.assertTrue(im.getbbox())
        (self.d/"loop.wav").rename(self.d/"saved.wav")
        self.cli(*args,code=2)
        self.assertFalse((self.d/"loop.wav").exists())

    def test_trim_silence(self):
        import runpy
        trim = runpy.run_path(str(ROOT/self.tool))["trim_bounds"]
        x = np.zeros((160000,2),dtype="<f4")
        x[8000:32000,1] = x[112000:136000,0] = .5
        self.assertEqual(trim(x,16000),(8000,136000))
        self.audio(np.pad(np.tile(self.phrase(),6),(32000,16000))[:,None])
        row = self.cli("in.wav","--trim-silence","--search-start",1)["recommended"]
        self.assertGreaterEqual(row["start_sample"],32000)
        self.assertLessEqual(row["end_sample"],147200)
        self.assertAlmostEqual(row["length"],1.2,delta=.002)
        self.audio(np.zeros((48000,1)))
        self.assertFalse(self.cli("in.wav","--trim-silence","--force")["candidates"])

    def test_candidate_csv(self):
        self.audio(np.tile(self.phrase(),8)[:,None])
        args = ["in.wav","--out","候補,1.wav","--csv","--top",7,"--waveform"]
        path = self.d/"候補,1.csv"
        self.cli(*args,"--dry-run")
        self.assertFalse(path.exists())
        result = self.cli(*args)
        with path.open(encoding="utf-8",newline="") as stream:
            rows = list(csv.DictReader(stream))
        self.assertGreater(len(rows),1)
        self.assertEqual(rows,[dict(rank=str(i),**{k:"" if v is None else str(v)
                              for k,v in c.items()}) for i,c in enumerate(result["candidates"],1)])
        (self.d/"loop.csv").write_text("keep")
        self.cli("in.wav","--csv",code=2)
        self.assertFalse((self.d/"loop.wav").exists())
        self.assertEqual((self.d/"loop.csv").read_text(),"keep")
        self.audio(np.zeros((64000,1)))
        self.assertEqual(self.cli("in.wav","--csv","--force")["candidates"],[])
        self.assertEqual(len((self.d/"loop.csv").read_text().splitlines()),1)

    def test_period(self):
        block = np.random.default_rng(4).integers(-8000,8000,(8000,2))
        self.audio(np.tile(block,(6,1)))
        args = ["in.wav","--min-sec",0.31,"--max-sec",1.1,"--crossfade-ms",50,"--top",2]
        r = self.cli(*args)
        self.assertEqual(r["recommended"]["length"],0.5)
        self.assertEqual([c["confidence"] for c in r["candidates"]],[77/80,2/282])
        plain = subprocess.check_output([ROOT/self.tool,*map(str,args),"--force"],cwd=self.d,text=True)
        self.assertIn("96.25%",plain)
        self.assertIn("0.71%",plain)
        with wave.open(str(self.d/"loop.wav")) as f:
            self.assertEqual((f.getnframes(),f.getframerate(),f.getnchannels()),(8000,16000,2))
            self.assertEqual(f.readframes(8000),block.astype("<i2").tobytes())
        self.cli(*args,code=2)
        self.assertEqual(r,self.cli(*args,"--force"))
        self.cli(*args,"--out","in.wav","--force",code=2)

    def test_reject(self):
        for x in [np.zeros((48000,1)),np.ones((600,1)),np.random.default_rng(3).integers(-5000,5000,(64000,2))]:
            self.audio(x)
            self.assertIsNone(self.cli("in.wav")["recommended"])
            self.assertFalse((self.d/"loop.wav").exists())

    def test_stereo_delay(self):
        for rate in (44100,48000):
            t = np.arange(rate*4)/rate
            signal = 1500*np.column_stack([np.sin(2*np.pi*220*t)+np.sin(2*np.pi*314*t),
                                           np.sin(2*np.pi*326*t)+np.sin(2*np.pi*440*t)])
            with wave.open(str(self.d/"stereo.wav"),"wb") as f:
                f.setparams((2,2,rate,0,"NONE",""))
                f.writeframes(signal.astype("<i2").tobytes())
            args = ("--min-sec",.48,"--max-sec",.52,"--force")
            plain = self.cli("stereo.wav",*args)
            for xing in (None,1,0):
                src = "stereo.wav"
                if xing is not None:
                    src = "stereo.mp3"
                    subprocess.run(["ffmpeg","-v","error","-y","-i","stereo.wav","-c:a","libmp3lame",
                                    "-write_xing",str(xing),src],cwd=self.d,check=True)
                    pcm = subprocess.check_output(["ffmpeg","-v","error","-i",src,"-f","s16le","-"],cwd=self.d)
                    self.assertEqual(len(pcm)//4==len(t),bool(xing))
                r = self.cli(src,*args,"--loudnorm")
                if xing is None:
                    self.assertEqual(plain["recommended"],r["recommended"])
                    self.assertGreater(r["output"]["rms"],plain["output"]["rms"])
                best = r["recommended"]
                self.assertAlmostEqual(best["length"],.5,delta=.001)
                with wave.open(str(self.d/"loop.wav")) as f:
                    self.assertEqual((f.getframerate(),f.getnchannels(),f.getnframes()),
                                     (rate,2,best["end_sample"]-best["start_sample"]))

    def test_compressed(self):
        t = np.arange(64000)/16000
        x = np.sin(2*np.pi*220*t)+np.sin(2*np.pi*314*t)
        self.audio((x*5000)[:,None])
        for ext in ("mp3","ogg"):
            subprocess.run(["ffmpeg","-v","error","-i","in.wav","a."+ext],cwd=self.d,check=True)
            r = self.cli("a."+ext,"--min-sec",.48,"--max-sec",.52,"--force")
            self.assertAlmostEqual(r["recommended"]["length"],.5,delta=.001)

    def test_dry_all(self):
        self.audio(np.tile(self.phrase(),8)[:,None])
        for folder in ("old","new"):
            (self.d/folder).mkdir()
            for i in range(2):
                Image.new("L",(20,20),80*i+100*(folder=="new")).save(self.d/folder/f"{i}.png")
        def snapshot():
            return {f.relative_to(self.d):f.read_bytes() if f.is_file() else None
                    for f in self.d.rglob("*")}
        before = snapshot()
        for batch in (False,True):
            for tool,args in [
                ("anim-pack",["old","--poster","--embed-html","--reverse"]),
                ("loop-finder",["in.wav","--repeat","3","--waveform","--export-top","2"]),
                ("shot-delta",(["old","new"] if batch else ["old/0.png","new/0.png"])
                 +["--export-regions","--html-report"])]:
                cmd = [ROOT/tool,*args,"--dry-run","--json"]+(["--batch"] if batch else [])
                r = subprocess.run(cmd,cwd=self.d,capture_output=True,text=True)
                self.assertEqual(r.returncode,int(tool=="shot-delta"),r.stderr)
                result = validated(tool,r.stdout)
                self.assertTrue(result["dry_run"])
                if batch:
                    self.assertFalse(result["failed"])
                    r = subprocess.run(cmd+["--save-failed","bad.json"],cwd=self.d,capture_output=True)
                    self.assertEqual(r.returncode,2)
                elif tool=="loop-finder":
                    self.assertGreater(result["recommended"]["requested_samples"],0)
                    self.assertFalse(result["outputs"])
                self.assertEqual(snapshot(),before)

    def test_repeat_formats(self):
        self.audio(np.tile(self.phrase(),8)[:,None])
        for fmt in ("wav","mp3","ogg"):
            out = self.cli("in.wav","--repeat",4,"--format",fmt)["output"]
            pcm = subprocess.check_output(["ffmpeg","-v","error","-i","loop."+fmt,
                                           "-f","f32le","-"],cwd=self.d)
            x = np.frombuffer(pcm,"<f4").astype(float)
            self.assertEqual(len(x),out["samples"])
            self.assertEqual(out["rate"],16000)
            if fmt=="wav":
                n = len(x)//4
                self.assertEqual(len(x),4*n)
            self.assertEqual(out["requested_samples"],4*n)
            self.assertLess(abs(len(x)-4*n),1024)
            def rms(segment):
                return np.sqrt(np.mean(segment**2))
            # 20 ms windows at internal boundaries and at end-to-start.
            delta = [20*np.log10(rms(x[i:i+320])/rms(x[i-320:i]))
                     for i in (n,2*n,3*n)]
            delta.append(20*np.log10(rms(x[:320])/rms(x[-320:])))
            if fmt=="wav":
                reference = delta
            np.testing.assert_allclose(delta,reference,atol=2)
            if __name__ == "__main__":
                print(fmt,n,len(x),np.round(delta,4))

    def test_repeat_stereo(self):
        for rate in (44100,48000):
            t = np.arange(rate*3//10)/rate
            left = np.concatenate([9000*np.sin(2*np.pi*f*t)*np.exp(-5*t)
                                   for f in (196,247,294,220)])
            self.audio(np.tile(np.column_stack((left,np.roll(left,rate//100))),(8,1)),rate)
            n = len(left)
            w = rate//50
            for fmt in ("wav","mp3","ogg"):
                out = self.cli("in.wav","--repeat",4,"--format",fmt,"--force",
                               "--min-sec",1.19,"--max-sec",1.21)["output"]
                pcm = subprocess.check_output(["ffmpeg","-v","error","-i","loop."+fmt,
                                               "-f","f32le","-"],cwd=self.d)
                x = np.frombuffer(pcm,"<f4").reshape(-1,2).astype(float)
                self.assertEqual((out["rate"],out["channels"],out["samples"]),(rate,2,len(x)))
                self.assertEqual(out["requested_samples"],4*n)
                self.assertLess(abs(len(x)-4*n),1024)
                def rms(block):
                    return np.sqrt(np.mean(block**2,axis=0))
                metrics = []
                for i in (n,2*n,3*n,0):
                    before = x[i-w:i or None]
                    after = x[i:i+w]
                    delta = 20*np.log10(rms(after)/rms(before))
                    jump = abs(after[0]-before[-1])
                    metrics.append((max(abs(delta)),max(jump)))
                if __name__=="__main__":
                    print(rate,fmt,len(x),*(f"{d:.3f}/{j:.6f}" for d,j in metrics))
                self.assertTrue(np.isfinite(metrics).all())
                if fmt=="wav":
                    reference = np.array(metrics)
                    self.assertEqual(len(x),4*n)
                    np.testing.assert_allclose(reference,[metrics[0]]*4)
                np.testing.assert_allclose(np.array(metrics)[:,0],reference[:,0],atol=2)
                self.assertLess(max(j for d,j in metrics),.1)

    def test_repeat(self):
        self.audio(np.tile(self.phrase(),8)[:,None])
        for flag in ("--seam-ms","--crossfade-ms"):
            args = ("in.wav",flag,20,"--force")
            r = self.cli(*args)
            n = r["recommended"]["end_sample"]-r["recommended"]["start_sample"]
            with wave.open(str(self.d/"loop.wav")) as f:
                block = f.readframes(n)
            result = self.cli(*args,"--repeat",3)["output"]
            self.assertEqual(result["samples"],3*n)
            with wave.open(str(self.d/"loop.wav")) as f:
                self.assertEqual(f.getnframes(),3*n)
                self.assertEqual(f.readframes(3*n),block*3)
        for count in (0,-1,1000000):
            self.cli("in.wav","--repeat",count,code=2)
        mp3 = self.cli("in.wav","--format","mp3","--repeat",3)["output"]
        self.assertEqual(mp3["requested_samples"],mp3["samples"])

    def test_acrossfade(self):
        t = np.arange(64000)/16000
        self.audio(np.rint(9000*np.sin(2*np.pi*2*t)+2000*t)[:,None])
        args = ("in.wav","--min-sec",.48,"--max-sec",.52,"--force")
        plain = self.cli(*args,"--crossfade-ms",0)
        mixed = self.cli(*args,"--seam-ms",20)
        self.assertEqual(plain["recommended"],mixed["recommended"])
        self.assertEqual(plain["output"]["samples"],mixed["output"]["samples"])
        self.assertLess(mixed["output"]["seam_jump_after"],plain["output"]["seam_jump_after"])
        self.cli(*args,"--seam-ms",10,"--crossfade-ms",0,code=2)

    def test_fade_curves(self):
        t = np.arange(64000)/16000
        self.audio(np.rint(9000*np.sin(2*np.pi*2*t)+2000*t)[:,None])
        args = ("in.wav","--min-sec",.48,"--max-sec",.52,"--force")
        blocks = set()
        for curve in ("tri","qsin","hsin","qua","exp"):
            result = self.cli(*args,"--fade-curve",curve)["output"]
            with wave.open(str(self.d/"loop.wav")) as f:
                samples = np.frombuffer(f.readframes(f.getnframes()),"<i2")
            self.assertEqual(len(samples),result["requested_samples"])
            self.assertEqual(abs(int(samples[0])-int(samples[-1]))/32768,result["seam_jump_after"])
            blocks.add(samples[:320].tobytes())
        self.assertEqual(len(blocks),5)
        self.cli(*args,"--fade-curve","bad",code=2)

    def test_fade(self):
        t = np.arange(64000)/16000
        x = np.rint(6000*np.sin(2*np.pi*2*t)*(1+t/8))[:,None]
        self.audio(x)
        r = self.cli("in.wav","--min-sec",.42,"--max-sec",.58,"--crossfade-ms",25)
        best = r["recommended"]
        self.assertAlmostEqual(best["length"],.5,delta=.002)
        with wave.open(str(self.d/"loop.wav")) as f:
            data = np.frombuffer(f.readframes(500),dtype="<i2")
        self.assertEqual(data[0],x[best["end_sample"],0])
        self.assertEqual(data[400],x[best["start_sample"]+400,0])

    def test_dry_run_candidates(self):
        self.audio(np.tile(self.phrase(),8)[:,None])
        dry = self.cli("in.wav","--dry-run","--out","dry.wav")
        self.assertTrue(dry["dry_run"])
        self.assertGreater(len(dry["candidates"]),0)
        self.assertIsNotNone(dry["recommended"])
        self.assertEqual(dry["outputs"],[])
        self.assertFalse((self.d/"dry.wav").exists())

    def test_mp3_warning(self):
        self.audio(np.tile(self.phrase(),8)[:,None])
        r = subprocess.run([ROOT/self.tool,"in.wav","--format","mp3","--json"],
                           cwd=self.d,capture_output=True,text=True)
        self.assertEqual(r.returncode,0,r.stderr)
        self.assertIn("WebAudio",r.stderr)
        self.assertIn("<audio loop>",r.stderr)
        data = json.loads(r.stdout)
        self.assertTrue(any("WebAudio" in w and "<audio loop>" in w for w in data["warnings"]))
        r_wav = subprocess.run([ROOT/self.tool,"in.wav","--format","wav","--out","out.wav","--json"],
                               cwd=self.d,capture_output=True,text=True)
        self.assertEqual(r_wav.returncode,0,r_wav.stderr)
        self.assertNotIn("<audio loop>",r_wav.stderr)

if __name__ == "__main__":
    unittest.main()

