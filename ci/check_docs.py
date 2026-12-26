from pathlib import Path
import re

root=Path(__file__).resolve().parents[1]
for file in [root/'README.md',root/'RELEASE.md',*(root/'docs').glob('*.md')]:
    text=file.read_text(encoding='utf-8')
    if not text.strip() or any(line.startswith(('<<<<<<< ','>>>>>>> ')) for line in text.splitlines()):
        raise ValueError(file)
    for link in re.findall(r'\]\(([^) ]+)\)',text):
        if link.startswith(('https://','#','mailto:')):continue
        dest=(file.parent/link.split('#')[0]).resolve()
        if root not in dest.parents or not dest.is_file():raise FileNotFoundError(link)
print('Documentation and local links verified')
