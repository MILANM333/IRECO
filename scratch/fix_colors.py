import re

def process_file(filename):
    with open(filename, 'r', encoding='utf-8') as f:
        content = f.read()

    # 1. Replace gray backgrounds with white + shadow
    # For inline styles:
    content = content.replace('background: #f8fafc;', 'background: #ffffff; box-shadow: 0 2px 5px rgba(0,0,0,0.1);')
    content = content.replace('background: #f1f5f9;', 'background: #ffffff; box-shadow: 0 2px 5px rgba(0,0,0,0.1);')
    content = content.replace('background: #eff6ff;', 'background: #ffffff; box-shadow: 0 2px 5px rgba(0,0,0,0.1);')
    content = content.replace('background: #f0f9ff;', 'background: #ffffff; box-shadow: 0 2px 5px rgba(0,0,0,0.1);')

    # 2. Replace text colors that are shades of slate/gray/blue with pure black
    # Only in standard text, not in borders.
    content = content.replace('color: #64748b', 'color: #000000')
    content = content.replace('color: #475569', 'color: #000000')
    content = content.replace('color: #334155', 'color: #000000')
    content = content.replace('color: #1e3a8a', 'color: #000000')
    content = content.replace('color: #0f172a', 'color: #000000')
    content = content.replace('color: #1e40af', 'color: #000000')
    
    with open(filename, 'w', encoding='utf-8') as f:
        f.write(content)

process_file('web/index.html')
process_file('web/style.css')
process_file('web/app.js')
print("Done processing files.")
