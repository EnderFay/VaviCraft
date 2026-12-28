"""Render local fixture with installed Chrome or Yandex; never launch Edge."""
import base64
import json
import os
import socket
import struct
import subprocess
import sys
import time
from pathlib import Path
from urllib.request import urlopen,Request
from urllib.parse import urlsplit
from format_browser_checks import check_format
from site_tools_browser_checks import check_project_styles, check_site_tools
from page_management_browser_checks import check_page_management
from editor_upgrades_browser_checks import check_editor_upgrades
from workspace_enhancements_browser_checks import check_workspace_enhancements
from studio_browser_checks import check_studio
from block_move_browser_checks import check_block_move
from submissions_browser_checks import check_submissions

ROOT=Path(__file__).resolve().parents[1]/'data'/'redesign-qa'
ARTIFACTS=ROOT/'artifacts'
ARTIFACTS.mkdir(parents=True,exist_ok=True)
BROWSER_CANDIDATES=[
    Path(os.environ.get('VAVICRAFT_QA_BROWSER','__unset__')),
    Path('C:/Program Files/Google/Chrome/Application/chrome.exe'),
    Path('C:/Program Files (x86)/Google/Chrome/Application/chrome.exe'),
    Path(os.environ.get('LOCALAPPDATA','C:/__unset__'))/'Google/Chrome/Application/chrome.exe',
    Path('C:/Program Files/Yandex/YandexBrowser/Application/browser.exe'),
    Path(os.environ.get('LOCALAPPDATA','C:/__unset__'))/'Yandex/YandexBrowser/Application/browser.exe',
]
BROWSER=next((path for path in BROWSER_CANDIDATES if path.name.lower() in ('chrome.exe','browser.exe') and path.is_file()),None)
CASES=[
    ('references',1366,900,'discussion=1&references=1'),
    ('references-mobile',360,850,'discussion=1&references=1'),
    ('discussion',1366,900,'discussion=1'),
    ('discussion-mobile',360,850,'discussion=1'),
    ('project-memory',1366,900,'project_memory=1'),
    ('project-memory-mobile',360,850,'project_memory=1'),
    ('section-ai',1366,900,'section_ai=1'),
    ('section-ai-mobile',360,850,'section_ai=1'),
    ('element-ai',1366,900,'element_ai=1'),
    ('element-ai-mobile',360,850,'element_ai=1'),
    ('draft-recovery',1366,900,'draft_recovery=1&snapshot_screen=1'),
    ('draft-recovery-mobile',360,850,'draft_recovery=1&snapshot_screen=1'),
    ('studio-menu',1280,800,'inspect=menu&theme=dark'),
    ('studio-insert',320,840,'inspect=insert&theme=dark'),
    ('studio-properties',1366,800,'inspect=element&theme=dark'),
    ('studio-model',390,850,'inspect=model&theme=light'),
    ('pulse-home',1440,1060,'pulse=home&theme=dark'),
    ('pulse-home-reduced',1440,1060,'pulse=home&theme=dark&wave_reduced=1'),
    ('pulse-guest',390,850,'pulse=guest&theme=dark'),
    ('pulse-code',1440,960,'pulse=code&theme=dark'),
    ('pulse-code-mobile',320,840,'pulse=code&theme=light'),
    ('pulse-phone',360,850,'pulse=phone&theme=dark'),
    ('pulse-design',1440,960,'empty=1&template=edit&theme=dark'),
    ('home-light',1440,960,'empty=1&theme=light'),
    ('home-dark',1366,768,'empty=1&theme=dark'),
    ('home-mobile',360,850,'empty=1&theme=light'),
    ('guest-template',1280,850,'empty=1&template=guest&theme=light'),
    ('template-preview',1280,850,'empty=1&template=preview&theme=light'),
    ('template-mobile',320,840,'empty=1&template=preview&theme=dark'),
    ('start-editor',1440,960,'empty=1&template=edit&theme=light'),
    ('start-narrow',320,900,'empty=1&template=edit&theme=dark'),
    ('command-palette',1280,860,'commands=1&theme=dark'),
    ('block-move-desktop',1440,1000,'block_move=1'),
    ('block-move-mobile',360,900,'block_move=1'),
    ('group-alignment-desktop',1440,1000,'block_move=1&position=align'),
    ('group-alignment-mobile',360,900,'block_move=1&position=align'),
    ('group-distribution-desktop',1440,1000,'block_move=1&position=distribute'),
    ('group-distribution-mobile',360,900,'block_move=1&position=distribute'),
    ('preview-toolbar-desktop',1440,1000,'toolbar=1&theme=dark'),
    ('preview-toolbar-code',1600,1000,'toolbar=1&code=1&theme=light'),
    ('preview-toolbar-mobile',320,900,'toolbar=1&theme=dark'),
    ('studio-desktop',1440,1000,'studio=1&theme=dark'),
    ('studio-mobile',360,900,'studio=1&theme=light'),
    ('workspace-enhancements-desktop',1440,1000,'workspace_enhancements=1&theme=dark'),
    ('workspace-enhancements-mobile',360,900,'workspace_enhancements=1&theme=light'),
    ('editor-upgrades-desktop',1440,1000,'editor_upgrades=1&theme=dark'),
    ('editor-upgrades-mobile',360,900,'editor_upgrades=1&theme=light'),
    ('page-management-desktop',1440,1000,'page_management=1&theme=dark'),
    ('page-management-mobile',360,900,'page_management=1&theme=light'),
    ('site-tools-desktop',1440,1000,'site_tools=1&theme=dark'),
    ('site-tools-mobile',360,900,'site_tools=1&theme=light'),
    ('forms-desktop',1440,1000,'forms=1&theme=dark'),
    ('forms-mobile',390,900,'forms=1&theme=light'),
    ('project-styles-desktop',1440,1000,'project_styles=1&theme=dark'),
    ('project-styles-mobile',360,900,'project_styles=1&theme=light'),
    ('advanced-desktop',1440,1000,'format=1&theme=dark'),
    ('advanced-mobile',360,900,'format=1&theme=light'),
    ('responsive-desktop',1440,1000,'format=1&responsive=1&theme=dark'),
    ('responsive-mobile',360,900,'format=1&responsive=1&theme=light'),
    ('format-desktop',1440,1000,'format=1&theme=dark'),
    ('format-mobile',360,900,'format=1&theme=light'),
    ('context-tools-desktop',1440,1000,'format=1&quick_context=1&theme=dark'),
    ('context-tools-mobile',360,900,'format=1&quick_context=1&theme=light'),
    ('style-inheritance-desktop',1440,1000,'format=1&inheritance=1&theme=dark'),
    ('style-inheritance-mobile',360,900,'format=1&inheritance=1&theme=light'),
    ('tools-desktop',1600,1000,'code=1&images=1&tools=1&theme=dark'),
    ('tools-mobile',360,900,'code=1&images=1&tools=1'),
    ('panels-images',1600,1000,'code=1&panels=1&images=1&theme=dark'),
    ('panels-medium',1024,900,'code=1&panels=1'),
    ('panels-mobile',320,900,'code=1&panels=1&images=1'),
    ('desktop',1440,1000,''),
    ('desktop-code',1600,1000,'code=1&save=1'),
    ('medium-code',1024,900,'code=1'),
    ('mobile-code',320,900,'code=1'),
    ('narrow-desktop-code',720,1000,'code=1'),
    ('rtl-code',1600,1000,'code=1&rtl=1'),
    ('long-labels',320,900,'code=1&long=1'),
    ('loading-recovery',1440,1000,'code=1&error=1'),
    ('empty-mobile',320,900,'empty=1'),
    ('dark-desktop',1600,1000,'code=1&theme=dark&theme_test=1'),
    ('dark-mobile',320,900,'code=1&theme=dark'),
    ('theme-persist',1440,1000,'theme_expected=dark'),
    ('dark-dialog',1440,1000,'theme=dark&dialog=1'),
    ('theme-light-back',1440,1000,'theme=light&theme_test=1'),
    ('dialog-dismiss',1440,1000,'theme=dark&backdrop=1'),
    ('code-wrap',1600,1000,'code=1&wrap_test=1&theme=dark'),
    ('code-wrap-mobile',320,900,'code=1&wrap_test=1'),
]

def check_backdrops(driver,result):
    def check(value,label):
        result['checks'][label]=bool(value)
        if not value:result['errors'].append(label)
    def pointer(kind,x,y,buttons=0):
        driver.call('Input.dispatchMouseEvent',{'type':kind,'x':x,'y':y,'button':'left' if kind!='mouseMoved' else 'none','buttons':buttons,'clickCount':1})
    def click(x,y):
        pointer('mousePressed',x,y,1);pointer('mouseReleased',x,y)
    for name in ['project-drawer','auth-dialog','rename-dialog','delete-dialog','versions-dialog','design-dialog','usage-dialog']:
        driver.evaluate(f'document.getElementById({json.dumps(name)}).showModal()')
        rect=driver.evaluate(f'document.getElementById({json.dumps(name)}).getBoundingClientRect().toJSON()')
        inside=(rect['left']+5,rect['top']+5)
        outside=(rect['right']+12,40) if name=='project-drawer' else (max(0,rect['left']-10),rect['top']+5)
        opened=lambda:driver.evaluate(f'document.getElementById({json.dumps(name)}).open')
        click(*inside);check(opened(),name+' stays open for an inside click')
        if name=='project-drawer':
            pointer('mousePressed',*inside,1);pointer('mouseMoved',*outside,1);pointer('mouseReleased',*outside)
            check(opened(),'drag from inside to backdrop does not dismiss')
            driver.evaluate('busy=true');click(*outside);check(opened(),'busy operation prevents backdrop dismissal');driver.evaluate('busy=false')
        click(*outside);check(not opened(),name+' closes on real backdrop click')
        if opened():driver.evaluate(f'document.getElementById({json.dumps(name)}).close()')

class DevTools:
    """Minimal localhost-only websocket client; no third-party test dependencies."""
    def __init__(self,url):
        parsed=urlsplit(url)
        if parsed.hostname not in ('127.0.0.1','localhost'):
            raise ValueError('Only isolated localhost browser targets are allowed')
        self.socket=socket.create_connection((parsed.hostname,parsed.port),timeout=15)
        key=base64.b64encode(os.urandom(16)).decode()
        self.socket.sendall((f'GET {parsed.path} HTTP/1.1\r\nHost: {parsed.netloc}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n').encode())
        self.buffer=b'';self.counter=0
        while b'\r\n\r\n' not in self.buffer:
            self.buffer+=self.socket.recv(8192)
        header,self.buffer=self.buffer.split(b'\r\n\r\n',1)
        if header.splitlines()[0].split()[1]!=b'101':
            raise RuntimeError('DevTools handshake failed: '+header.splitlines()[0].decode())

    def read(self,count):
        while len(self.buffer)<count:
            chunk=self.socket.recv(65536)
            if not chunk:raise RuntimeError('Browser connection closed')
            self.buffer+=chunk
        result,self.buffer=self.buffer[:count],self.buffer[count:]
        return result

    def send(self,payload,opcode=1):
        mask=os.urandom(4);length=len(payload)
        head=bytes([0x80|opcode,0x80|(length if length<126 else 126 if length<65536 else 127)])
        if length>=126:head+=struct.pack('!H' if length<65536 else '!Q',length)
        self.socket.sendall(head+mask+bytes(value^mask[index%4] for index,value in enumerate(payload)))

    def message(self):
        combined=b''
        while True:
            first,second=self.read(2);length=second&127
            if length==126:length=struct.unpack('!H',self.read(2))[0]
            elif length==127:length=struct.unpack('!Q',self.read(8))[0]
            mask=self.read(4) if second&128 else None
            payload=self.read(length)
            if mask:payload=bytes(value^mask[index%4] for index,value in enumerate(payload))
            if first&15==8:raise RuntimeError('Browser closed websocket')
            if first&15==9:self.send(payload,10);continue
            combined+=payload
            if first&128:return json.loads(combined)

    def call(self,method,params=None,session_id=None):
        self.counter+=1;request_id=self.counter
        request={'id':request_id,'method':method,'params':params or {}}
        if session_id:request['sessionId']=session_id
        self.send(json.dumps(request).encode())
        while True:
            message=self.message()
            if message.get('id')==request_id:
                if 'error' in message:raise RuntimeError(str(message['error']))
                return message.get('result',{})

    def evaluate(self,expression):
        result=self.call('Runtime.evaluate',{'expression':expression,'returnByValue':True,'awaitPromise':True})
        if 'exceptionDetails' in result:raise RuntimeError(str(result['exceptionDetails']))
        return result.get('result',{}).get('value')

def render_covers(driver):
    # Rebuild the static previews with --covers after changing the bundled templates.
    base = Path(__file__).resolve().parents[1]
    out = base.parent / 'frontend' / 'covers'
    out.mkdir(exist_ok=True)
    for source in sorted((base / 'app' / 'templates').glob('*.html')):
        for width in (320, 390, 768, 1000):
            driver.call('Emulation.setDeviceMetricsOverride', {
                'width': width, 'height': 520, 'deviceScaleFactor': 1, 'mobile': False,
            })
            if width == 320:
                driver.call('Page.navigate', {'url': source.as_uri()})
            for _ in range(50):
                if driver.evaluate('document.readyState === "complete" && location.href === ' + json.dumps(source.as_uri())):
                    break
                time.sleep(.1)
            else:
                raise RuntimeError(f'Cannot load {source.name}')
            if driver.evaluate('document.documentElement.scrollWidth > innerWidth + 1'):
                raise AssertionError(f'Overflow in {source.name} at {width}px')
        screenshot = driver.call('Page.captureScreenshot', {'format':'webp', 'quality':94})
        (out / (source.stem + '.webp')).write_bytes(base64.b64decode(screenshot['data']))
        print('Cover: '+source.name, flush=True)


def main():
    if BROWSER is None:raise RuntimeError('Не найден Chrome или Яндекс Браузер. Укажите VAVICRAFT_QA_BROWSER. Edge не используется.')
    print('QA browser: '+str(BROWSER),flush=True)
    cases=[case for case in CASES if len(sys.argv)==1 or case[0] in sys.argv[1:]]
    results={};driver=None
    browser=subprocess.Popen([str(BROWSER),'--headless=new','--no-first-run','--no-default-browser-check','--disable-background-networking','--disable-extensions','--disable-sync','--hide-scrollbars','--remote-debugging-port=9223','--remote-debugging-address=127.0.0.1',f'--user-data-dir={ROOT/"profiles"/("cdp-"+str(os.getpid()))}','about:blank'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,creationflags=subprocess.CREATE_NO_WINDOW)
    try:
        for attempt in range(100):
            try:
                targets=json.load(urlopen('http://127.0.0.1:9223/json/list',timeout=1));break
            except OSError:time.sleep(.1)
        else:raise RuntimeError('Isolated Chromium did not start')
        target=next(item for item in targets if item['type']=='page')
        driver=DevTools(target['webSocketDebuggerUrl']);driver.call('Page.enable');driver.call('Page.bringToFront')
        if sys.argv[1:] == ['--covers']:
            render_covers(driver)
            return
        for name,width,height,query in cases:
            driver.call('Emulation.setDeviceMetricsOverride',{'width':width,'height':height,'deviceScaleFactor':1,'mobile':width<600})
            driver.call('Emulation.setTouchEmulationEnabled',{'enabled':width<600 and 'block_move=1' in query})
            if 'wave_reduced=1' in query:
                driver.call('Emulation.setEmulatedMedia',{'features':[{'name':'prefers-reduced-motion','value':'reduce'}]})
            driver.call('Page.navigate',{'url':f'http://localhost:8001/qa?{query}&case={name}'})
            result=None
            for attempt in range(150):
                raw=driver.evaluate('document.getElementById("qa-result")?.textContent')
                if raw and json.loads(raw).get('case')==name:result=json.loads(raw);break
                time.sleep(.1)
            if result is None:result={'errors':['QA result missing']}
            if 'backdrop=1' in query:check_backdrops(driver,result)
            if 'format=1' in query:check_format(driver,result,quick='quick_context=1' in query,inheritance='inheritance=1' in query,responsive='responsive=1' in query)
            if 'site_tools=1' in query:check_site_tools(driver,result)
            if 'forms=1' in query:check_submissions(driver,result)
            if 'project_styles=1' in query:check_project_styles(driver,result)
            if 'page_management=1' in query:check_page_management(driver,result)
            if 'editor_upgrades=1' in query:check_editor_upgrades(driver,result)
            if 'workspace_enhancements=1' in query:check_workspace_enhancements(driver,result)
            if 'studio=1' in query:check_studio(driver,result)
            if 'block_move=1' in query:
                positioning=dict(item.split('=',1) for item in query.split('&')).get('position')
                check_block_move(driver,result,width<600,positioning)
            driver.evaluate('new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)))')
            metrics=driver.call('Page.getLayoutMetrics')
            size=metrics.get('cssContentSize',metrics['contentSize'])
            screenshot=driver.call('Page.captureScreenshot',{'format':'png','captureBeyondViewport':True,'clip':{'x':0,'y':0,'width':width,'height':size['height'] if width<=1180 else height,'scale':1}})
            (ARTIFACTS/(name+'.png')).write_bytes(base64.b64decode(screenshot['data']))
            results[name]=result
            (ARTIFACTS/(name+'.json')).write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
            print(name+': '+('PASS' if not result['errors'] else json.dumps(result['errors'],ensure_ascii=True)),flush=True)
            if 'wave_reduced=1' in query:
                driver.call('Emulation.setEmulatedMedia',{'features':[]})
    finally:
        if driver:
            try:driver.call('Browser.close')
            except (OSError,RuntimeError):pass
            driver.socket.close()
        try:browser.wait(timeout=5)
        except subprocess.TimeoutExpired:browser.terminate()
    (ARTIFACTS/'results.json').write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding='utf-8')
    if any(result['errors'] for result in results.values()):
        raise SystemExit(1)

if __name__=='__main__':
    main()
