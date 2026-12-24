#!/usr/bin/env python3
"""Assemble the client preview (winter edition only) for Vercel.

Copies winter/ plus the root icons and the "Graphig assets" files it references into
<out>/jazz-festival-winter, with a vercel.json (/ -> winter, noindex).
The folder name matters: Vercel links it to the project "jazz-festival-winter".

  python3 _tools/build_vercel_preview.py <empty output folder>
  cd <output folder>/jazz-festival-winter && npx -y vercel@latest deploy --prod --yes
"""
import glob, json, os, re, shutil, sys, urllib.parse as u

if len(sys.argv) != 2:
    sys.exit(__doc__)
D = os.path.join(os.path.abspath(sys.argv[1]), "jazz-festival-winter")
if os.path.exists(D):
    sys.exit(f"{D} already exists - give an empty folder")
os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
shutil.copytree("winter", D + "/winter", ignore=shutil.ignore_patterns(".DS_Store"))
refs = set()
for f in glob.glob("winter/*.*"):
    t = open(f, errors="ignore").read()
    for m in re.finditer(r'''(["'`])(\.\./[^"'`]+?)\1|url\(\s*(\.\./[^)"']+)\)''', t):
        refs.add(m[2] or m[3])
missing = []
for r in refs:
    src = os.path.normpath("winter/" + u.unquote(r.split("?")[0].split("#")[0]).strip())
    if os.path.isfile(src):
        os.makedirs(os.path.dirname(f"{D}/{src}"), exist_ok=True)
        shutil.copy2(src, f"{D}/{src}")
    else:
        missing.append(r)
json.dump({"redirects": [{"source": "/", "destination": "/winter/index.html", "permanent": False}],
           "headers": [{"source": "/(.*)", "headers": [{"key": "X-Robots-Tag", "value": "noindex"}]}]},
          open(D + "/vercel.json", "w"))
print("built", D, "| unresolved references:", missing or "none")
