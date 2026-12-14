import html, pathlib
from playwright.sync_api import sync_playwright
a=pathlib.Path('cli_out.txt').read_text(encoding='utf-8').split('\n')
b=pathlib.Path('cli_fix.txt').read_text(encoding='utf-8').split('\n')
def block(lines,start,end):
    i=next(k for k,x in enumerate(lines) if x.startswith(start)); j=next((k for k in range(i+1,len(lines)) if lines[k].startswith(end)), len(lines))
    return '\n'.join(lines[i:j]).strip()
draft=block(a,'Черновик заказа','🚚 Доставка, заказ')
fixed=block(b,'Черновик заказа','🚚 Доставка, заказ')
courier=block(b,'🚚 Доставка, заказ','✅')
def card(title,body):
    return f'<div class="c"><div class="h">{html.escape(title)}</div><pre>{html.escape(body)}</pre></div>'
page=f'''<html><head><meta charset="utf-8"><style>
body{{margin:0;background:#F3EFE7;font-family:"Segoe UI",Arial,sans-serif}}
.w{{display:flex;gap:28px;padding:32px;align-items:flex-start;width:1700px}}
.c{{flex:1;background:#fff;border:1px solid #D9D3C7;border-radius:18px;padding:22px 24px;box-shadow:0 6px 24px rgba(0,0,0,.06)}}
.h{{font-weight:700;color:#2F7A57;font-size:20px;margin-bottom:12px}}
pre{{white-space:pre-wrap;font-family:"Segoe UI","Segoe UI Emoji",Arial,sans-serif;font-size:19px;line-height:1.45;margin:0;color:#131815}}
</style></head><body><div class="w" id="w">{card("1. Черновик после голосового заказа",draft)}{card("2. После правки «не пятнадцать, а семнадцать роз»",fixed)}{card("3. Карточка курьера",courier)}</div></body></html>'''
pathlib.Path('botmsg.html').write_text(page,encoding='utf-8')
with sync_playwright() as p:
    br=p.chromium.launch(channel='msedge'); pg=br.new_page(viewport={'width':1764,'height':900},device_scale_factor=1.5)
    pg.goto('file:///'+str(pathlib.Path('botmsg.html').resolve()).replace('\\','/')); pg.wait_for_timeout(500)
    pg.locator('#w').screenshot(path='fig/bot_messages.png'); br.close()
print('ok')
