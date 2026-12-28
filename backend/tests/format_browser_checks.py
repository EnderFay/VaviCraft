"""Exercise the real edit preview and formatting controls via local Chrome CDP."""
import json
import time
from urllib.parse import quote


def check_format(driver,result,quick=False,inheritance=False,responsive=False):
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

    def check_inheritance():
        def wait(test,label):
            for _ in range(50):
                if test():return
                time.sleep(.05)
            raise RuntimeError(label)

        def open_styles():
            frame("document.querySelector('#format-one').click()")
            wait(lambda: driver.evaluate("visualEditor.selection?.tag==='h1'"),'select styled headline')
            driver.evaluate("""visualEditor.showSelection(visualEditor.selection,true);
                $('element-style-sources').open=true;""")

        def sizes():
            return frame("""['#format-one','#format-one span','#format-two'].map(selector=>
                getComputedStyle(document.querySelector(selector)).fontSize)""")

        def global_size(size):
            driver.evaluate(f"""(async()=>{{
                const project=await api('/api/projects/'+currentProject.id+'/project-styles',{{method:'POST',
                    body:JSON.stringify({{base_version_id:currentProject.version.id,heading_sizes:{{h1:{size}}}}})}});
                renderProject(project);
            }})()""")

        driver.evaluate("""(async()=>{
            const project=await api('/api/projects/'+currentProject.id+'/source',{method:'POST',
                body:JSON.stringify({base_version_id:currentProject.version.id,files:{'index.html':
                    '<!doctype html><main><h1 id="format-one"><span>Первый</span></h1><h1 id="format-two">Второй</h1></main>'}})});
            renderProject(project);
            visualEditor.setMode('edit');
        })()""")
        global_size(36)
        open_styles()
        check(sizes()==['36px','36px','36px'] and driver.evaluate("$('element-style-source-list').textContent.includes('Общий стиль')"),
              'headline inherits the project size and reports its source')
        driver.evaluate("""$('element-size').value=42;
            $('element-size').dispatchEvent(new Event('input'));
            """)
        wait(lambda: driver.evaluate("!!$('element-style-source-list').querySelector('[data-reset-style=font_size]')"),
             'local control appears after editing')
        check(sizes()==['42px','42px','36px'],'local typography is visible only in the selected heading')
        driver.evaluate('visualEditor.save()')
        global_size(48)
        open_styles()
        check(sizes()==['42px','42px','48px'],'updating project styles preserves the local override')
        driver.evaluate("$('element-style-source-list').querySelector('[data-reset-style=font_size]').click()")
        check(sizes()==['48px','48px','48px'],'returning to the project value clears the heading and descendant override')
        driver.evaluate("$('undo-visual').click()")
        check(sizes()==['42px','42px','48px'],'undo restores the local style')
        driver.evaluate("$('redo-visual').click()")
        check(sizes()==['48px','48px','48px'],'redo restores inheritance')
        driver.evaluate('visualEditor.save()')
        check(sizes()==['48px','48px','48px'],'the saved version preserves the inherited preview')

    def check_context_tools():
        def wait(test,label):
            for _ in range(45):
                if test():return
                time.sleep(.05)
            raise RuntimeError(label)

        def select(selector):
            node=frame(f"""(() => {{
                const element=document.querySelector({json.dumps(selector)});
                element.click();
                return Number(element.dataset.vavicraftNode);
            }})()""")
            wait(lambda: driver.evaluate(f"visualEditor.selection?.node_id==={node} && !$('element-quick-tools').hidden"),
                 'quick tools appear after selection')

        def set_field(field,value):
            driver.evaluate(f"""(() => {{
                const input=document.querySelector('#element-quick-tools [data-field={field}]');
                input.value={json.dumps(value)};
                input.dispatchEvent(new Event('input',{{bubbles:true}}));
            }})()""")

        def key(letter,shift=False):
            for kind in ('keyDown','keyUp'):
                driver.call('Input.dispatchKeyEvent',{'type':kind,'key':letter,
                            'code':'Key'+letter.upper(),'modifiers':2|(8 if shift else 0)})

        old_source='data:image/svg+xml,'+quote('<svg xmlns="http://www.w3.org/2000/svg" width="180" height="90">'
                                               '<rect width="180" height="90" fill="#498a73"/></svg>')
        source=f'''<!doctype html><meta name="viewport" content="width=device-width, initial-scale=1">
        <style>body{{margin:0;padding:24px;font:16px Arial}}main{{max-width:280px}}
        img{{display:block;width:180px;height:90px}} a{{display:inline-block;margin-bottom:32px}}</style>
        <main><a id="format-one" href="#old">Выбранная ссылка</a><p id="quick-heading">Текст</p>
        <picture><source srcset="{old_source}"><img id="quick-photo" src="old.png" srcset="small.png 1x" alt="Фото"></picture></main>'''
        path=driver.evaluate("""(async()=>{
            const base='/api/projects/'+currentProject.id;
            const upload=await api(base+'/images',{method:'POST',body:JSON.stringify({
                base_version_id:currentProject.version.id,name:'replacement.png',
                content:'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jRZkAAAAASUVORK5CYII='})});
            const project=await api(base+'/source',{method:'POST',body:JSON.stringify({
                base_version_id:upload.project.version.id,files:{'index.html':SOURCE}})});
            renderProject(project);visualEditor.setMode('edit');
            return upload.path;
        })()""".replace('SOURCE',json.dumps(source)))
        select('#format-one')
        driver.evaluate('new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)))')
        check(driver.evaluate("""(() => {
            const tools=$('element-quick-tools'), r=tools.getBoundingClientRect();
            const frame=$('site-frame').getBoundingClientRect(), selected=elementQuickTools.bounds;
            if(innerWidth<600)return !tools.classList.contains('floating')&&r.bottom<=frame.top&&r.left>=0&&r.right<=innerWidth;
            return tools.classList.contains('floating')&&r.top>frame.top+selected.top+selected.height&&r.top<frame.top+selected.top+selected.height+24;
        })()"""),'desktop anchors quick tools nearby and mobile docks them outside the preview')
        driver.evaluate("""$('quick-text-tools').querySelector('[data-toggle=element-weight]').click();
            $('quick-text-tools').querySelector('[data-toggle=element-italic]').click();$('quick-link').click()""")
        set_field('element-size','28')
        set_field('element-color','#245678')
        set_field('element-link','#new')
        wait(lambda: driver.evaluate('visualEditor.previewRequest===visualEditor.renderedPreviewRequest'),
             'quick text draft snapshot arrives')
        check(frame("""(() => {const a=document.querySelector('#format-one'), s=getComputedStyle(a);
            return [s.fontWeight,s.fontStyle,s.fontSize,s.color,a.getAttribute('href')];})()""")
            == ['700','italic','28px','rgb(36, 86, 120)','#new'],'text actions update the preview')
        check(driver.evaluate("['bold','italic','28','#245678','#new'].every((value,i)=>value===$(['element-weight','element-italic','element-size','element-color','element-link'][i]).value)"),
              'quick text actions use the sidebar fields')
        select('#quick-heading')
        check(driver.evaluate("$('quick-link').hidden && !$('quick-text-tools').hidden"),'plain text uses supported actions')
        select('#quick-photo')
        check(driver.evaluate("$('quick-text-tools').hidden && !$('quick-photo-tools').hidden"),'image selection switches the available actions')
        check(frame("document.querySelector('#quick-photo').naturalWidth")==180,'fixture provides a landscape image')
        set_field('element-crop','1 / 1')
        image_style="""(() => {const img=document.querySelector('#quick-photo'),s=getComputedStyle(img);
            return [img.offsetWidth,img.offsetHeight,s.objectFit,s.borderRadius];})()"""
        check(frame(image_style)==[180,180,'cover','0px'],'crop changes the frame without a resize action')
        set_field('element-width','50')
        set_field('element-radius','18')
        check(frame(image_style)==[140,140,'cover','18px'],'image size, crop and radius are applied in the preview')
        driver.evaluate("$('quick-replace').click()")
        wait(lambda: driver.evaluate("!!$('image-list').querySelector('.image-change-action')"),'replacement picker loads')
        driver.evaluate("""[...$('image-list').querySelectorAll('button')].find(button=>button.textContent==='Использовать').click()""")
        wait(lambda: driver.evaluate("!$('images-dialog').open"),'replacement is staged')
        attributes="""(() => {const img=document.querySelector('#quick-photo');
            return [img.getAttribute('src'),img.getAttribute('srcset'),img.previousElementSibling.getAttribute('srcset')];})()"""
        check(frame(attributes)==[path,None,None],'replacement preview uses the new image and clears picture sources')
        driver.evaluate("$('quick-replace').focus()")
        key('z')
        check(frame(attributes)==['old.png','small.png 1x',old_source] and frame(image_style)==[140,140,'cover','18px'],
              'undo restores responsive image sources and preserves earlier formatting')
        key('z',shift=True)
        check(frame(attributes)==[path,None,None],'redo restores the replacement preview')
        version=driver.evaluate('currentProject.version.id')
        key('s')
        wait(lambda: driver.evaluate(f'!busy && currentProject.version.id!=={version} && siteTools.ready'),'quick edits save a new version')
        check(frame(attributes)==[path,None,None] and frame(image_style)==[140,140,'cover','18px'],
              'saved image matches the preview')
        check(frame("document.querySelector('#format-one').getAttribute('href')")== '#new', 'saved page keeps the quick link change')

    def check_responsive():
        source = '''<!doctype html><html><head><meta name="viewport" content="width=device-width">
<style>@media(max-width:450px){#format-one{min-width:500px;position:relative;left:-20px}}</style></head><body>
<main id="format-one" style="font-size:20px!important;padding:4px!important;display:grid;grid-template-columns:repeat(4,1fr)!important">
<div>A</div><div>B</div><div>C</div><div>D</div></main>
<nav style="display:flex!important;flex-flow:row-reverse nowrap!important"><a href="#format-one">Home</a><a href="#format-one">About</a></nav>
</body></html>'''
        driver.evaluate("""(async()=>{
            const project=await api('/api/projects/'+currentProject.id+'/source',{method:'POST',
                body:JSON.stringify({base_version_id:currentProject.version.id,files:{'index.html':SOURCE}})});
            renderProject(project);visualEditor.setMode('edit');
            await visualEditor.refresh(visualEditor.context,true);
        })()""".replace('SOURCE',json.dumps(source)))

        def select(selector):
            node_id = int(frame(f"""(()=>{{
                const element=document.querySelector({json.dumps(selector)});
                element.click();
                return element.dataset.vavicraftNode;
            }})()"""))
            for _ in range(50):
                if driver.evaluate(f'visualEditor.selection?.node_id==={node_id}'):
                    break
                time.sleep(.05)
            else:
                raise RuntimeError(f'Responsive settings did not select {selector}')
            driver.evaluate("""(async()=>{
                visualEditor.showSelection(visualEditor.selection,true);
                $('element-responsive').open=true;
                await workspaceTools.loadElement(visualEditor.selection);
            })()""")

        def edit(device, fields):
            driver.evaluate(f"""(()=>{{
                const device=$('responsive-device');device.value={json.dumps(device)};
                device.dispatchEvent(new Event('change'));
                $('responsive-preview').click();
                for(const [suffix,value] of Object.entries({json.dumps(fields)})){{
                    const input=$(device.value+'-'+suffix);input.value=value;
                    input.dispatchEvent(new Event('input'));
                }}
            }})()""")

        def styles(width):
            driver.evaluate(f'previewSize.set({width})')
            return frame("""(()=>{
                const grid=getComputedStyle(document.querySelector('#format-one'));
                const nav=getComputedStyle(document.querySelector('nav'));
                return [innerWidth,grid.fontSize,grid.paddingLeft,grid.gridTemplateColumns.split(' ').length,nav.flexDirection,nav.flexWrap];
            })()""")

        def contains_text(element_id, text):
            expression = f'$({json.dumps(element_id)}).textContent.includes({json.dumps(text)})'
            for _ in range(50):
                if driver.evaluate(expression):
                    return True
                time.sleep(.05)
            return False

        select('#format-one')
        driver.evaluate("$('responsive-preview').click()")
        check(contains_text('desktop-size-source','Из стилей страницы · 20px'),'desktop displays the base text size')
        edit('desktop',{'size':32,'x':24,'columns':3})
        check(driver.evaluate('previewSize.width') == 1280,'desktop settings open the 1280px preview')
        edit('tablet',{'size':24,'x':16,'columns':2})
        edit('mobile',{'size':16,'x':8,'columns':1})
        check(contains_text('mobile-size-source','Переопределено · 16px'),'phone displays the draft text override')
        check(contains_text('responsive-overflow','Элемент за краем слева') and
              contains_text('responsive-overflow','справа'),'selected element overflow reports both edges')
        driver.evaluate('previewSize.set(600)')
        check(contains_text('responsive-measurement','600 px · телефон') and
              contains_text('responsive-overflow','Горизонтального переполнения нет'),
              'custom preview width within the same range clears overflow')
        driver.evaluate('previewSize.set(601)')
        check(contains_text('responsive-measurement','601 px · планшет · другой диапазон') and
              contains_text('mobile-size-source','Переопределено') and
              not driver.evaluate("$('mobile-size-source').textContent.includes('16px')"),
              'preview measurements are withheld for a different range')
        select('nav')
        edit('desktop',{'navigation':'row'})
        edit('mobile',{'navigation':'column'})
        check(styles(390)==[390,'16px','8px',1,'column','nowrap'],'phone draft applies all responsive settings')
        check(contains_text('responsive-overflow','Страница шире области просмотра') and
              not driver.evaluate("$('responsive-overflow').textContent.includes('Элемент за краем')"),
              'page overflow is reported even when the selected navigation fits')
        driver.evaluate('visualEditor.stepDraft(false)')
        check(styles(390)[4:] == ['row-reverse','nowrap'],'undo restores original navigation')
        driver.evaluate('visualEditor.stepDraft(true)')
        check(styles(390)[4:] == ['column','nowrap'],'redo restores phone navigation')
        version = driver.evaluate('currentProject.version.id')
        driver.evaluate('visualEditor.save()')
        check(driver.evaluate('currentProject.version.id') != version,'responsive edits save one new version')
        for width, expected in {
            390: ['16px','8px',1,'column','nowrap'],
            600: ['16px','8px',1,'column','nowrap'],
            601: ['24px','16px',2,'row-reverse','nowrap'],
            768: ['24px','16px',2,'row-reverse','nowrap'],
            1023: ['24px','16px',2,'row-reverse','nowrap'],
            1024: ['32px','24px',3,'row','wrap'],
            1280: ['32px','24px',3,'row','wrap'],
        }.items():
            check(styles(width) == [width,*expected],f'saved responsive styles at {width}px')
        select('#format-one')
        edit('tablet',{'size':'','x':'','columns':''})
        check(styles(768)==[768,'20px','4px',4,'row-reverse','nowrap'],'clearing tablet overrides restores the page styles')
        check(contains_text('tablet-size-source','Из стилей страницы · 20px'),'cleared override displays its restored base value')
        check(styles(390)==[390,'16px','8px',1,'column','nowrap'],'clearing tablet overrides preserves phone styles')
        check(driver.evaluate('document.documentElement.scrollWidth <= innerWidth+1'),'responsive panel fits the studio')

    try:
        if responsive:
            check_responsive()
            return
        if inheritance:
            check_inheritance()
            return
        if quick:
            check_context_tools()
            return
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
