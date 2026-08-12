import os

with open('web/index.html', 'r', encoding='utf-8') as f:
    html = f.read()

# Fix colors
html = html.replace('#678b', '#64748b')
html = html.replace('#028c7', '#0284c7')
html = html.replace('#33155', '#334155')
html = html.replace('#75569', '#475569')
html = html.replace('#07857', '#047857')
html = html.replace('#ef)', '#ef4444)')
html = html.replace('#ef;', '#ef4444;')

# Fix missing 4s
html = html.replace('padding: 8px 1px;', 'padding: 0 14px;')
html = html.replace('padding: px', 'padding: 4px')
html = html.replace('height: 30px', 'height: 340px')
html = html.replace('0 km Trunk Line', '440 km Trunk Line')
html = html.replace('0 km Curved', '440 km Curved')
html = html.replace('0-0km', '0-440km')
html = html.replace('SCOR Officer #082', 'SCOR Officer #4082')
html = html.replace('width: 80px; background: #ffffff; border-left', 'width: 480px; background: #ffffff; border-left')
html = html.replace('rgba(15, 23, 2, 0.)', 'rgba(15, 23, 42, 0.4)')
html = html.replace('padding: 2px; width: 90%;', 'padding: 24px; width: 90%;')
html = html.replace('12. km', '12.4 km')
html = html.replace('font-size: 1.rem', 'font-size: 1.4rem')
html = html.replace('1.2 mins', '14.2 mins')
html = html.replace('Train #2236', 'Train #22436')
html = html.replace('line-height: 1.5;', 'line-height: 1.45;')

# Layout tweaks for playback-controls buttons
html = html.replace('align-items: center;"', 'align-items: stretch; display: flex;"')

# Update all primary buttons in that section to flex to fill
for btn_id in ['btn-play', 'btn-pause', 'btn-reset']:
    old = f'<button id="{btn_id}" class="'
    # We want to add "flex: 1; display: flex; align-items: center; justify-content: center;" to style
    html = html.replace(f'{btn_id}" class="btn btn-primary" style="', f'{btn_id}" class="btn btn-primary" style="flex: 1; display: flex; align-items: center; justify-content: center; ')
    html = html.replace(f'{btn_id}" class="btn btn-secondary" style="', f'{btn_id}" class="btn btn-secondary" style="flex: 1; display: flex; align-items: center; justify-content: center; ')
    html = html.replace(f'{btn_id}" class="btn btn-danger" style="', f'{btn_id}" class="btn btn-danger" style="flex: 1; display: flex; align-items: center; justify-content: center; ')

# speed control
html = html.replace('class="speed-control" style="display: flex;', 'class="speed-control" style="flex: 1; display: flex;')
# open logs
html = html.replace('id="btn-open-logs" class="btn btn-secondary" style="', 'id="btn-open-logs" class="btn btn-secondary" style="flex: 1; justify-content: center; ')

with open('web/index.html', 'w', encoding='utf-8') as f:
    f.write(html)
