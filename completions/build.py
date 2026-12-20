"""Generate static completion scripts with shtab 1.14.2."""
from pathlib import Path
import runpy
from unittest.mock import patch
import subprocess
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent/"deps"))
import shtab

HERE = Path(__file__).resolve().parent


class Captured(Exception):
    pass


def capture(parser):
    # Stop once the common and command-specific arguments have been added.
    raise Captured(parser)


for name in ("anim-pack","loop-finder","shot-delta"):
    module = runpy.run_path(str(HERE.parent/name))
    with patch.object(module["Parser"],"parse_args",capture):
        try:
            module["main"]()
        except Captured as result:
            parser = result.args[0]
    parser.prog = name
    for shell,file in [("bash",name+".bash"),("zsh","_"+name),("fish",name+".fish")]:
        (HERE/file).write_text(shtab.complete(parser,shell=shell))

    man = HERE.parent/"man"
    man.mkdir(exist_ok=True)
    doc = f"% {name.upper()}(1)\n\n# NAME\n\n{name} - {parser.description}\n\n# OPTIONS\n\n~~~\n{parser.format_help()}~~~\n"
    subprocess.run(["pandoc","-s","-f","markdown","-t","man","-o",man/(name+".1")],
                   input=doc,text=True,check=True)
