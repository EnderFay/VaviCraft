"""Verify inline input, staged preview and the related editor controls in Chrome."""
import json
import time


def check_editor_upgrades(driver, result):
    sessions = {}

    def check(label, value):
        result['checks'][label] = bool(value)
        if not value:
            result['errors'].append(label)

    def wait(test):
        for _ in range(55):
            if test():
                return
            time.sleep(.085)
        raise RuntimeError('Browser did not reach the expected state.')

    def frame_context():
        def find():
            for target in driver.call('Target.getTargets')['targetInfos']:
                if target['type'] != 'iframe':
                    continue
                try:
                    session = sessions.get(target['targetId'])
                    if not session:
                        session = driver.call('Target.attachToTarget', {
                            'targetId':target['targetId'],'flatten':True,
                        })['sessionId']
                        sessions[target['targetId']] = session
                    found = driver.call('Runtime.evaluate', {
                        'expression':'!!document.querySelector("#draft-heading")','returnByValue':True,
                    }, session_id=session)
                    if found['result'].get('value'):
                        return {'session_id':session}, {}
                except RuntimeError:
                    continue
            for item in driver.call('Page.getFrameTree')['frameTree'].get('childFrames', []):
                try:
                    context = driver.call('Page.createIsolatedWorld', {
                        'frameId':item['frame']['id'],'worldName':'vavi-draft-qa',
                    })['executionContextId']
                    found = driver.call('Runtime.evaluate', {
                        'expression':'!!document.querySelector("#draft-heading")','contextId':context,'returnByValue':True,
                    })
                    if found['result'].get('value'):
                        return {}, {'contextId':context}
                except RuntimeError:
                    continue
            return None

        for _ in range(40):
            frame = find()
            if frame:
                return frame
            time.sleep(.1)
        raise RuntimeError('Could not attach to the preview iframe.')

    def inside(expression, by_value=True):
        arguments, context = frame_context()
        evaluated = driver.call('Runtime.evaluate', {
            **context,'expression':expression,'returnByValue':by_value,
        }, **arguments)
        if 'exceptionDetails' in evaluated:
            raise RuntimeError(str(evaluated['exceptionDetails']))
        return evaluated['result'].get('value' if by_value else 'objectId')

    def double_click_button():
        # Dispatch a real double click so Chrome grants the sandbox focus for inline editing.
        driver.evaluate("$('site-frame').scrollIntoView({block:'center',behavior:'instant'})")
        point = inside("""(() => {
            const button = document.querySelector('#draft-button');
            button.scrollIntoView({block:'center',behavior:'instant'});
            const rect = button.getBoundingClientRect();
            return [rect.left + rect.width / 2, rect.top + rect.height / 2];
        })()""")
        left, top = driver.evaluate("""(() => {
            const rect = $('site-frame').getBoundingClientRect();
            return [rect.left, rect.top];
        })()""")
        for count in (1, 2):
            for event in ('mousePressed', 'mouseReleased'):
                driver.call('Input.dispatchMouseEvent', {
                    'type': event, 'x': left + point[0], 'y': top + point[1],
                    'button': 'left', 'buttons': int(event == 'mousePressed'), 'clickCount': count,
                })

    def set_inline_text(text, key):
        arguments, context = frame_context()
        host = inside('document.activeElement', False)
        described = driver.call('DOM.describeNode', {'objectId':host,'depth':3,'pierce':True}, **arguments)
        textarea = next((
            child for root in described['node'].get('shadowRoots',[])
            for child in root.get('children',[]) if child['nodeName']=='TEXTAREA'
        ), None)
        if not textarea:
            raise AssertionError('Inline editor did not get focus. Active node: ' + described['node']['nodeName'])
        resolve = {'backendNodeId': textarea['backendNodeId']}
        if context:
            resolve['executionContextId'] = context['contextId']
        object_id = driver.call('DOM.resolveNode', resolve, **arguments)['object']['objectId']
        driver.call('Runtime.callFunctionOn',{
            'objectId':object_id,
            'functionDeclaration':"""function(text,key){
              this.value=text;
              this.dispatchEvent(new InputEvent('input',{bubbles:true,composed:true}));
              this.dispatchEvent(new KeyboardEvent('keydown',{key,bubbles:true,composed:true}));
            }""",
            'arguments':[{'value':text},{'value':key}],
        }, **arguments)

    try:
        source = '''<!doctype html><html><head><title>QA</title><style>body{font:16px Arial;padding:20px}</style></head>
        <body><header><a href="index.html">Главная</a></header>
        <main><h1 id="draft-heading">Исходный заголовок</h1><button id="draft-button">Исходная кнопка</button>
        <img src="missing-picture.png"><p style="color:#ddd;background:#fff">Проверка оттенка</p><button></button></main>
        <footer>Контакты</footer></body></html>'''
        driver.evaluate("""(async()=>{
          window.qaInitial=await api('/api/projects/'+currentProject.id+'/source',{method:'POST',body:JSON.stringify({
            base_version_id:currentProject.version.id,files:{'index.html':SOURCE,'styles.css':'body { color: green }'}
          })});
          renderProject(qaInitial);
          visualEditor.page='index.html';visualEditor.mode='edit';
          await visualEditor.refresh(visualEditor.context,true);
        })()""".replace('SOURCE', json.dumps(source)))
        inside('document.querySelector("#draft-heading").click()')
        wait(lambda:driver.evaluate("visualEditor.selection?.tag==='h1'"))
        driver.evaluate("""$('element-size').value='31';$('element-size').dispatchEvent(new Event('input'));
            $('element-color').value='#234567';$('element-color').dispatchEvent(new Event('input'));""")
        wait(lambda:inside('getComputedStyle(document.querySelector("#draft-heading")).fontSize')=='31px')
        check('typography appears before creating a version',driver.evaluate('currentProject.version.id===qaInitial.version.id'))
        double_click_button()
        wait(lambda:driver.evaluate("visualEditor.selection?.tag==='button'"))
        set_inline_text('Новая подпись', 'Enter')
        wait(lambda:inside('document.querySelector("#draft-button").textContent')=='Новая подпись')
        check('inline text and previous element style share one draft',driver.evaluate("visualEditor.drafts.size===2"))
        double_click_button()
        set_inline_text('Отменённый ввод','Escape')
        wait(lambda:inside('document.querySelector("#draft-button").textContent')=='Новая подпись')
        check('Escape restores previous inline value',driver.evaluate("$('element-text').value==='Новая подпись'"))
        driver.evaluate("$('apply-visual-drafts').click()")
        wait(lambda:driver.evaluate('!busy&&currentProject.version.id!==qaInitial.version.id'))
        check('batch stores both elements', driver.evaluate("""(async()=>{
          const {files}=await api('/api/projects/'+currentProject.id+'/files');
          return files['index.html'].includes('Новая подпись')&&files['index.html'].includes('31px');
        })()"""))
        inside('document.querySelector("#draft-heading").click()')
        wait(lambda:driver.evaluate("visualEditor.selection?.tag==='h1'"))
        driver.evaluate("$('element-size').value='45';$('element-size').dispatchEvent(new Event('input'))")
        wait(lambda:inside('getComputedStyle(document.querySelector("#draft-heading")).fontSize')=='45px')
        driver.evaluate("$('discard-visual-drafts').click()")
        wait(lambda:inside('getComputedStyle(document.querySelector("#draft-heading")).fontSize')=='31px')
        check('discard resets the preview',driver.evaluate("!visualEditor.hasDrafts()"))

        driver.evaluate("$('check-site').click()")
        wait(lambda:driver.evaluate("$('site-check-list').textContent.includes('низкий контраст')"))
        check('export audit includes alt and button hints',driver.evaluate(
            "$('site-check-list').textContent.includes('alt=')&&$('site-check-list').textContent.includes('доступной подписи')"))
        driver.evaluate("$('site-check-cancel').click()")

        driver.evaluate("""(async()=>{
          const project=await api('/api/projects/'+currentProject.id+'/source',{method:'POST',body:JSON.stringify({
            base_version_id:currentProject.version.id,files:{'styles.css':'body { color: red }'}
          })});
          renderProject(project);$('history-project').click();
          await versionTools.compare({id:qaInitial.version.id,number:1});
          [...$('compare-files').children].find(item=>item.textContent.includes('styles.css')).click();
          $('compare-restore-file').click();$('compare-restore-confirm').click();
        })()""")
        wait(lambda:driver.evaluate("!busy&&!$('versions-dialog').open"))
        check('file restore keeps saved edits to other files',driver.evaluate("""(async()=>{
          const {files}=await api('/api/projects/'+currentProject.id+'/files');
          return files['styles.css']==='body { color: green }'&&files['index.html'].includes('Новая подпись');
        })()"""))

        driver.evaluate("$('manage-pages').click()")
        wait(lambda:driver.evaluate("!$('pages-form').hidden"))
        driver.evaluate("""window.qaNewPage='pages/contacts-'+Date.now()+'.html';
          $('manage-page-new').value=qaNewPage;
          $('page-template').value='contacts';$('page-template').dispatchEvent(new Event('change'));
          $('pages-form').requestSubmit();""")
        wait(lambda:driver.evaluate('!busy&&visualEditor.page===qaNewPage'))
        check('template page includes content and the shared header',driver.evaluate("""(async()=>{
          const {files}=await api('/api/projects/'+currentProject.id+'/files');
          return files[qaNewPage].includes('<h1>Контакты</h1>')&&files[qaNewPage].includes('href="../index.html"');
        })()"""))
    except Exception as error:
        result['errors'].append(str(error))
