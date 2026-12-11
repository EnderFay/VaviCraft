"""Exercise the real edit preview and formatting controls via local Chrome CDP."""
import json
import time


def check_format(driver,result):
    sessions={}
    def check(value,label):
        result['checks'][label]=bool(value)
        if not value:result['errors'].append(label)

    def wait_preview():
        driver.evaluate('new Promise(resolve=>setTimeout(resolve,250))')
        for _ in range(40):
            tree=driver.call('Page.getFrameTree')['frameTree'].get('childFrames',[])
            if tree:
                try:
                    context=driver.call('Page.createIsolatedWorld',{'frameId':tree[0]['frame']['id'],'worldName':'vavicraft-format-qa'})['executionContextId']
                    value=driver.call('Runtime.evaluate',{'expression':'!!document.querySelector("#format-one")','contextId':context,'returnByValue':True})
                    if value.get('result',{}).get('value'):return context,None
                except RuntimeError:pass
            # Chrome isolates sandboxed srcdoc frames into their own CDP target.
            targets=driver.call('Target.getTargets')['targetInfos']
            for target in targets:
                if target['type']!='iframe':continue
                try:
                    session=sessions.get(target['targetId'])
                    if not session:
                        session=driver.call('Target.attachToTarget',{'targetId':target['targetId'],'flatten':True})['sessionId'];sessions[target['targetId']]=session
                    value=driver.call('Runtime.evaluate',{'expression':'!!document.querySelector("#format-one")','returnByValue':True},session_id=session)
                    if value.get('result',{}).get('value'):return None,session
                except RuntimeError:pass
            time.sleep(.1)
        raise RuntimeError('Formatting preview did not load')

    def frame(expression):
        context,session=wait_preview()
        params={'expression':expression,'returnByValue':True}
        if context:params['contextId']=context
        value=driver.call('Runtime.evaluate',params,session_id=session)
        if 'exceptionDetails' in value:raise RuntimeError(str(value['exceptionDetails']))
        return value.get('result',{}).get('value')

    def select_button():
        frame('document.querySelector("#format-one").click()')
        driver.evaluate('new Promise(resolve=>setTimeout(resolve,100))')
        driver.evaluate('visualEditor.showSelection(visualEditor.selection,true)')

    try:
        source='''<!doctype html><html><head><title>Formatting QA</title><style>body{font:16px/1.4 Arial;padding:32px}button{padding:10px 14px}.sample{display:block;margin:30px 0}</style></head><body><h1>Настройки текста и кнопок</h1><form><button class="sample" id="format-one" onclick="document.body.dataset.original='yes';event.preventDefault()"><span>Перейти на страницу</span></button><button id="format-two" type="button">Другая кнопка</button></form><p>Соседний текст сохраняется без изменений.</p></body></html>'''
        driver.evaluate('''(async()=>{const project=await api(`/api/projects/${currentProject.id}/source`,{method:'POST',body:JSON.stringify({base_version_id:currentProject.version.id,files:{'index.html':SOURCE}})});renderProject(project);visualEditor.page='index.html';visualEditor.setMode('edit');await visualEditor.refresh(visualEditor.context,true);})()'''.replace('SOURCE',json.dumps(source)))
        select_button()
        check(driver.evaluate("visualEditor.selection.tag==='button'&&!$('element-button-settings').hidden"),'real preview selection opens button settings')
        driver.evaluate('''(async()=>{const fields={'element-weight':'bold','element-italic':'italic','element-underline':'underline','element-align':'center','element-line-height':'1.6','element-padding-x':'24','element-padding-y':'12','element-border-width':'2','element-border-style':'dashed','element-border-color':'#123456','element-link':'second.html'};for(const [id,value] of Object.entries(fields)){$(id).value=value;$(id).dispatchEvent(new Event('input'));}await visualEditor.save({preventDefault(){}});})()''')
        computed=frame('''(()=>{const button=document.querySelector('#format-one'),style=getComputedStyle(button),span=getComputedStyle(button.firstElementChild);return {weight:span.fontWeight,italic:span.fontStyle,decoration:style.textDecorationLine,align:style.textAlign,line:style.lineHeight,size:style.fontSize,padding:style.paddingLeft,border:style.borderTopStyle,color:style.borderTopColor,link:button.getAttribute('data-vavicraft-href'),tag:button.tagName,neighbor:document.querySelector('#format-two').getAttribute('style')};})()''')
        check(computed['weight']=='700' and computed['italic']=='italic' and 'underline' in computed['decoration'],'bold italic and underline render on nested button text')
        check(computed['align']=='center' and abs(float(computed['line'][:-2])/float(computed['size'][:-2])-1.6)<.02,'alignment and line spacing render correctly')
        check(computed['padding']=='24px' and computed['border']=='dashed' and computed['color']=='rgb(18, 52, 86)','button padding and border render correctly')
        check(computed['tag']=='BUTTON' and computed['link']=='second.html' and computed['neighbor'] is None,'link preserves button tag and neighboring styles')
        driver.evaluate("visualEditor.setMode('test')")
        frame('document.querySelector("#format-one").click()')
        for _ in range(30):
            if driver.evaluate("visualEditor.page==='second.html'"):break
            time.sleep(.1)
        check(driver.evaluate("visualEditor.page==='second.html'"),'test mode follows configured button link to saved page')
        driver.evaluate("visualEditor.go('index.html');visualEditor.setMode('edit')")
        select_button()
        driver.evaluate("(async()=>{$('element-link').value='';$('element-link').dispatchEvent(new Event('input'));await visualEditor.save({preventDefault(){}});visualEditor.setMode('test');})()")
        restored=frame('document.querySelector("#format-one").click();document.body.dataset.original')
        check(restored=='yes','clearing link restores the original button action')
        driver.evaluate("visualEditor.setMode('edit')");select_button()
        driver.evaluate("$('site-frame').scrollIntoView({block:'center'});$('element-button-settings').open=true;$('element-link').scrollIntoView({block:'center'})")
        check(driver.evaluate("document.documentElement.scrollWidth<=innerWidth+1"),'expanded settings have no horizontal overflow')
        check(driver.evaluate("$('save-element').getBoundingClientRect().width>0"),'save control remains available in the scrollable menu')
        check(driver.evaluate("(()=>{const panel=$('element-panel').getBoundingClientRect(),preview=document.querySelector('.preview-panel').getBoundingClientRect(),close=$('close-element').getBoundingClientRect();return panel.left>=preview.left&&panel.right<=preview.right&&close.top>=panel.top&&close.bottom<=panel.bottom;})()"),'settings stay inside preview and close control remains visible after scrolling')
        if result.get('case','').startswith('advanced'):
            driver.evaluate("workspaceTools.loadElement(visualEditor.selection)")
            driver.evaluate("$('element-link-page').value='second.html';$('element-link-page').dispatchEvent(new Event('change'))")
            check(driver.evaluate("$('element-link').value==='second.html'"),'page selector fills a relative link')
            driver.evaluate("""(async()=>{for(const [id,value] of Object.entries({'mobile-size':'14','mobile-x':'6','mobile-y':'4','hover-color':'#ffffff','hover-background':'#224466','focus-border_color':'#ff0000'})){$(id).value=value;$(id).dispatchEvent(new Event('input'));}for(const id of ['hover-color-on','hover-background-on','focus-border_color-on']){$(id).checked=true;$(id).dispatchEvent(new Event('input'));}await visualEditor.save({preventDefault(){}});})()""")
            computed=frame("(()=>{const s=getComputedStyle(document.querySelector('#format-one'));return {size:s.fontSize,padding:s.paddingLeft};})()")
            mobile=driver.evaluate('innerWidth<=600')
            check(computed['size']=='14px' and computed['padding']=='6px' if mobile else computed['size']!='14px' and computed['padding']=='24px','mobile CSS applies only at mobile width')
            context,session=wait_preview();params={}
            driver.call('DOM.enable',{},session_id=session)
            document=driver.call('DOM.getDocument',params,session_id=session)
            domnode=driver.call('DOM.querySelector',{'nodeId':document['root']['nodeId'],'selector':'#format-one'},session_id=session)['nodeId']
            driver.call('CSS.enable',{},session_id=session)
            driver.call('CSS.forcePseudoState',{'nodeId':domnode,'forcedPseudoClasses':['hover']},session_id=session)
            check(frame("getComputedStyle(document.querySelector('#format-one')).backgroundColor")=='rgb(34, 68, 102)','hover background overrides the normal style')
            driver.call('CSS.forcePseudoState',{'nodeId':domnode,'forcedPseudoClasses':['focus']},session_id=session)
            check(frame("getComputedStyle(document.querySelector('#format-one')).borderTopColor")=='rgb(255, 0, 0)','focus border overrides inline normal style')
            driver.call('CSS.forcePseudoState',{'nodeId':domnode,'forcedPseudoClasses':[]},session_id=session)
            select_button();driver.evaluate('workspaceTools.loadElement(visualEditor.selection)')
            driver.evaluate("(async()=>{$('mobile-hidden').checked=true;$('mobile-hidden').dispatchEvent(new Event('input'));await visualEditor.save({preventDefault(){}});})()")
            check(frame("getComputedStyle(document.querySelector('#format-one')).display")=='none' if mobile else frame("getComputedStyle(document.querySelector('#format-one')).display")!='none','mobile visibility setting preserves desktop visibility')
            select_button();driver.evaluate('workspaceTools.loadElement(visualEditor.selection)')
            driver.evaluate("(async()=>{$('mobile-hidden').checked=false;$('mobile-hidden').dispatchEvent(new Event('input'));await visualEditor.save({preventDefault(){}});})()")
            select_button();driver.evaluate('workspaceTools.loadElement(visualEditor.selection)')
            driver.evaluate("workspaceTools.structure('duplicate')")
            check(frame("!!document.querySelector('[id^=\"format-one-copy-\"]')"),'duplicate button gets a unique id')
            frame("document.querySelector('[id^=\"format-one-copy-\"]').click()")
            driver.evaluate('new Promise(resolve=>setTimeout(resolve,150))');driver.evaluate("workspaceTools.structure('down')")
            check(frame("document.querySelector('#format-two').compareDocumentPosition(document.querySelector('[id^=\"format-one-copy-\"]'))&Node.DOCUMENT_POSITION_FOLLOWING"),'block moves below its sibling')
            frame("document.querySelector('[id^=\"format-one-copy-\"]').click()")
            driver.evaluate('new Promise(resolve=>setTimeout(resolve,150))')
            driver.evaluate("$('insert-kind').value='section';workspaceTools.structure('insert')")
            check(frame("document.body.textContent.includes('Новый раздел')"),'new section is inserted through the element menu')
            uploaded=driver.evaluate("""(async()=>{const data=await api(`/api/projects/${currentProject.id}/images`,{method:'POST',body:JSON.stringify({base_version_id:currentProject.version.id,name:'icon.png',content:'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jRZkAAAAASUVORK5CYII='})});renderProject(data.project);return data.path;})()""")
            select_button();driver.evaluate('workspaceTools.loadElement(visualEditor.selection)')
            driver.evaluate("$('insert-kind').value='image';$('insert-image').value="+json.dumps(uploaded)+";workspaceTools.structure('insert')")
            check(frame("!!document.querySelector('img[src=\""+uploaded+"\"]')"),'uploaded image can be inserted into the page')
            driver.evaluate('workspaceTools.openMetadata()')
            driver.evaluate("""(async()=>{$('metadata-title').value='Новый заголовок';$('metadata-description').value='Описание страницы';for(const id of ['metadata-title','metadata-description'])$(id).dispatchEvent(new Event('input'));$('metadata-icon').value=ICON;$('metadata-icon').dispatchEvent(new Event('input'));await workspaceTools.saveMetadata({preventDefault(){}});})()""".replace('ICON',json.dumps(uploaded)))
            info=driver.evaluate("(async()=>{const data=await api(`/api/projects/${currentProject.id}/editor`);return data.metadata;})()")
            check(info['title']=='Новый заголовок' and info['description']=='Описание страницы' and info['favicon']==uploaded,'page title description and favicon save together')
            driver.evaluate("(async()=>{await codeEditor.open();$('code-content').value+='\\n<!-- local draft -->';$('code-content').dispatchEvent(new Event('input'));codeEditor.persistDraft();codeEditor.clear();await codeEditor.open();})()")
            check(driver.evaluate("!$('code-local-note').hidden&&!!codeEditor.localDraft"),'local draft is offered after reopening source editor')
            driver.evaluate('codeEditor.restoreDraft()')
            check(driver.evaluate("$('code-content').value.includes('<!-- local draft -->')&&codeEditor.changed().length>0"),'restoring local draft recovers its exact source')
            driver.evaluate("codeEditor.removeDraft();codeEditor.drafts={...codeEditor.original};codeEditor.clear();workspaceTools.openMetadata()")
    except Exception as error:
        result['errors'].append(str(error))
