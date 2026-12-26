import os
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT=os.environ.get('OUT','/tmp')
import asyncio,base64,subprocess,sys
from playwright.async_api import async_playwright
out=sys.argv[1]; url=sys.argv[2] if len(sys.argv)>2 else 'file://'+ROOT+'/web/index.html'
async def main():
    async with async_playwright() as p:
        b=await p.chromium.launch(args=['--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader','--ignore-gpu-blocklist'])
        pg=await b.new_page(viewport={'width':1280,'height':720}); await pg.route('**/fonts.g*/**',lambda r:r.abort()); await pg.goto(url); await pg.wait_for_timeout(1200)
        await pg.evaluate("()=>{for(const q of document.querySelectorAll('header,aside,#time,#shapes,#views,#hint'))q.style.display='none';document.getElementById('app').style.cssText='display:block;height:100%';document.getElementById('view').style.cssText='height:100%'}")
        n=int(30*await pg.evaluate("skit.state.length"))
        f=subprocess.Popen(['ffmpeg','-y','-loglevel','error','-f','image2pipe','-framerate','30','-i','-','-c:v','libx264','-pix_fmt','yuv420p','-crf','19','-movflags','+faststart',out],stdin=subprocess.PIPE)
        for i in range(n):
            d=await pg.evaluate("i=>{t=i/30;draw();return document.getElementById('gl').toDataURL('image/jpeg',.93)}",i); f.stdin.write(base64.b64decode(d.split(',')[1]))
        f.stdin.close(); f.wait(); await b.close()
asyncio.run(main())
